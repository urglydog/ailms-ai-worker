"""Provider STT — Groq Cloud API (`whisper-large-v3-turbo`).

Đây là backend STT **mặc định** của dự án, theo §5.1.1 của KLTN: *"triệt tiêu phụ
thuộc GPU đắt đỏ tại Local"*. Server chỉ cần 4 vCPU / 8-16 GB RAM, không GPU.

⚠️ Điểm cần đo ở đầu Giai đoạn 5: BR-DUB-01 trong KLTN mô tả WhisperX với forced
alignment `wav2vec2`. Groq trả word-level timestamp từ API chứ không qua wav2vec2,
nên độ chính xác mốc thời gian có thể khác. Mốc thời gian ảnh hưởng trực tiếp tới
BR-DUB-03 (tính `T_orig`) và BR-TUTOR-02 (trích dẫn nhấp được), vì vậy phải đo đối
chứng với `whisperx_local` trên một video thật trước khi chốt.
"""

from __future__ import annotations

import asyncio
import logging
import re
import tempfile
import unicodedata
from dataclasses import dataclass, field, replace
from pathlib import Path

import httpx

from app import audio_utils
from app import usage as usage_mod
from app.config import settings
from app.providers.base import ProviderInvalidResponse, ProviderRateLimited, build_client, map_http_error

log = logging.getLogger(__name__)

_BASE_URL = "https://api.groq.com/openai/v1"

# Client RIÊNG cho Groq (bulkhead). read=300s vì bóc băng một chunk 10 phút có thể lâu.
_client: httpx.AsyncClient | None = None


def get_client() -> httpx.AsyncClient:
    global _client
    if _client is None:
        _client = build_client(
            _BASE_URL,
            read=300.0,
            max_connections=10,
            max_keepalive=5,
            headers={"Authorization": f"Bearer {settings.groq_api_key}"},
        )
    return _client


async def aclose() -> None:
    """Gọi trong FastAPI lifespan khi shutdown."""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


@dataclass(frozen=True)
class WordTimestamp:
    """Một từ kèm mốc thời gian, đơn vị giây."""

    word: str
    start: float
    end: float


@dataclass(frozen=True)
class SttSegment:
    """Một câu/đoạn thoại (đơn vị Whisper `segments`) — dùng làm `TranscriptSegment`.

    Đây là đơn vị "câu" cho dịch thuật + TTS, thay cho spacy-based sentence
    splitting của VideoLingo (`core/_3_1_split_nlp.py`) — Groq đã trả sẵn ranh giới
    câu hợp lý qua `segments`, không cần thêm dependency NLP nặng.
    """

    start: float
    end: float
    text: str
    # Điểm tin cậy Whisper trả sẵn cho từng câu (None nếu nhà cung cấp không trả).
    avg_logprob: float | None = None
    no_speech_prob: float | None = None
    compression_ratio: float | None = None


@dataclass(frozen=True)
class TranscriptionResult:
    """Kết quả bóc băng đã chuẩn hoá — độc lập với nhà cung cấp.

    Nhờ dataclass này mà đổi từ Groq sang WhisperX local không phải sửa tầng gọi.
    """

    text: str
    language: str
    duration_sec: float
    words: list[WordTimestamp] = field(default_factory=list)
    segments: list[SttSegment] = field(default_factory=list)

    @property
    def speech_duration_sec(self) -> float:
        """Tổng thời lượng có lời thoại — dùng cho BR-DUB-10.

        Nếu tỉ lệ so với thời lượng video dưới 10%, job phải bị đánh dấu SKIPPED
        và KHÔNG đưa vào retry.
        """
        return sum(s.end - s.start for s in self.segments)


async def transcribe(audio_path: str) -> TranscriptionResult:
    """Bóc băng một file audio; riêng tiếng Việt thì nghe lại những khúc bị rụng chữ (xem `_repair_vietnamese`)."""
    result = await _transcribe_once(audio_path)
    if result.language.lower() not in ("vietnamese", "vi") or result.duration_sec <= _MAX_WINDOW_SEC:
        return result
    return await _repair_vietnamese(audio_path, result)


async def _transcribe_once(audio_path: str, language: str | None = None) -> TranscriptionResult:
    """Bóc băng một file audio, trả về mốc thời gian cấp độ từ VÀ cấp độ câu (BR-DUB-01).

    Gọi Groq Whisper API (`whisper-large-v3-turbo` mặc định, đọc từ
    `settings.groq_asr_model` — không hardcode) ở `response_format=verbose_json`
    với cả 2 mức chi tiết `segment` (câu, dùng cho dịch + TTS) và `word` (dùng cho
    trích dẫn nhấp được của Socratic Tutor — BR-TUTOR-02).

    Raises:
        ProviderError: đã chuẩn hoá, có cờ ``retryable`` cho tầng retry (BR-CHUNK-04).
    """
    path = Path(audio_path)
    try:
        with path.open("rb") as f:
            response = await get_client().post(
                "/audio/transcriptions",
                data={
                    "model": settings.groq_asr_model,
                    "response_format": "verbose_json",
                    "timestamp_granularities[]": ["segment", "word"],
                    **({"language": language} if language else {}),
                },
                files={"file": (path.name, f, "application/octet-stream")},
            )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        raise map_http_error(exc) from exc
    result = _parse_response(response.json())
    try:
        usage_mod.report_groq_audio(model=settings.groq_asr_model, audio_seconds=result.duration_sec)
    except Exception:  # noqa: BLE001 — ghi nhận chi phí không được làm hỏng việc bóc băng
        pass
    return result


#: Groq trả tiếng Việt bị rụng chữ có dấu ("Hãy" -> "H") ở vài khúc khi file dài; cắt khúc tối đa 60 giây thì gần như hết (đo 13/12/2026).
_MAX_WINDOW_SEC = 60.0
_MIN_BROKEN_WORDS = 2
_RATE_LIMIT_RETRIES = 5
_VOWEL_RE = re.compile(r"[aeiouyà-ỹăđĩũơư]", re.IGNORECASE)


def _broken_words(text: str) -> int:
    """Số từ không có nguyên âm nào. Bỏ qua số và từ viết tắt in hoa (HTML, GPT)."""
    words = re.findall(r"[^\W\d_]+", unicodedata.normalize("NFC", text))
    return sum(not _VOWEL_RE.search(w) and not (len(w) > 1 and w.isupper()) for w in words)


def _windows(segments: list[SttSegment]) -> list[list[SttSegment]]:
    """Gom các câu liền nhau thành khúc tối đa 60 giây, luôn cắt ở ranh giới câu."""
    out: list[list[SttSegment]] = []
    for s in segments:
        if out and s.end - out[-1][0].start <= _MAX_WINDOW_SEC:
            out[-1].append(s)
        else:
            out.append([s])
    return out


async def _repair_vietnamese(audio_path: str, result: TranscriptionResult) -> TranscriptionResult:
    """Nghe lại riêng các khúc có từ bị rụng chữ. Khúc nào nghe lại lỗi hoặc không tốt hơn thì giữ bản cũ."""
    segments: list[SttSegment] = []
    words = list(result.words)
    repaired = 0
    for window in _windows(result.segments):
        broken = sum(_broken_words(s.text) for s in window)
        redo = await _retranscribe_window(audio_path, window[0].start, window[-1].end) if broken >= _MIN_BROKEN_WORDS else None
        if redo is None or not redo.segments or sum(_broken_words(s.text) for s in redo.segments) >= broken:
            segments += window
            continue
        start, end = window[0].start, window[-1].end
        segments += redo.segments
        words = [w for w in words if not start <= w.start < end] + redo.words
        repaired += 1
    if not repaired:
        return result
    log.info("Nghe lai %s khuc tieng Viet bi rung chu", repaired)
    return replace(result, text=" ".join(s.text for s in segments), segments=segments, words=sorted(words, key=lambda w: w.start))


async def _retranscribe_window(audio_path: str, start: float, end: float) -> TranscriptionResult | None:
    """Bóc băng lại [start, end), mốc thời gian trả về tính theo file gốc. Lỗi thì trả None."""
    try:
        with tempfile.TemporaryDirectory() as tmp:
            clip = Path(tmp) / "clip.mp3"
            await audio_utils.extract_range(audio_path, start, end, clip)
            for attempt in range(_RATE_LIMIT_RETRIES + 1):
                try:
                    res = await _transcribe_once(str(clip), language="vi")
                    break
                except ProviderRateLimited as exc:
                    if attempt == _RATE_LIMIT_RETRIES:
                        raise
                    await asyncio.sleep(min(exc.retry_after_sec or 15, 60))
    except Exception as exc:  # phần sửa thêm: lỗi thì vẫn giữ bản bóc băng ban đầu
        log.warning("Nghe lai khuc %.0f-%.0fs that bai, giu ban cu: %s", start, end, exc)
        return None
    return replace(
        res,
        segments=[replace(s, start=s.start + start, end=min(s.end + start, end)) for s in res.segments if s.start + start < end],
        words=[replace(w, start=w.start + start, end=w.end + start) for w in res.words],
    )


_WORD_TOLERANCE_SEC = 0.05


def _first_word_start(words: list[WordTimestamp], seg_start: float, seg_end: float) -> float:
    """Mốc bắt đầu câu = lúc TỪ ĐẦU TIÊN của câu được nói (21/11/2026).

    Mốc cấp câu của Whisper hay gộp cả khoảng không lời phía trước vào câu (đo được: bài Crash
    Course có nhạc intro, câu 1 ghi 0,0 s trong khi người nói bắt đầu sau đoạn nhạc) -> bản lồng
    tiếng nói đè lên nhạc intro. Mốc cấp từ chính xác hơn nhiều; không có từ nào thì giữ mốc cũ.
    """
    for w in words:
        if seg_start - _WORD_TOLERANCE_SEC <= w.start < seg_end:
            return max(seg_start, w.start)
    return seg_start


def _optional_float(value: object) -> float | None:
    return float(value) if isinstance(value, (int, float)) else None


def _parse_response(payload: dict) -> TranscriptionResult:
    """Chuyển JSON của Groq thành dataclass. Sai định dạng thì raise, không trả dict."""
    try:
        words = [
            WordTimestamp(word=w["word"], start=float(w["start"]), end=float(w["end"]))
            for w in payload.get("words", [])
        ]
        segments = [
            SttSegment(
                start=_first_word_start(words, float(s["start"]), float(s["end"])),
                end=float(s["end"]), text=s["text"].strip(),
                avg_logprob=_optional_float(s.get("avg_logprob")),
                no_speech_prob=_optional_float(s.get("no_speech_prob")),
                compression_ratio=_optional_float(s.get("compression_ratio")),
            )
            for s in payload.get("segments", [])
            if s.get("text", "").strip()
        ]
        return TranscriptionResult(
            text=payload["text"],
            language=payload.get("language", ""),
            duration_sec=float(payload.get("duration", 0.0)),
            words=words,
            segments=segments,
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise ProviderInvalidResponse(f"Groq tra ve du lieu khong dung dinh dang: {exc}") from exc
