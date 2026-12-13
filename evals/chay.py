"""Chạy test cho Gia sư AI, Discovery, học liệu và lồng tiếng, lưu nguyên kết quả gốc kèm điều kiện chạy.

    python -m evals.chay tutor      --cau-hoi evals/tutor/dataset/server.jsonl     --ra evals/ket_qua/<dot>/tutor     --lap 3
    python -m evals.chay discovery  --cau-hoi evals/discovery/dataset/server.jsonl --ra evals/ket_qua/<dot>/discovery --lap 3
    python -m evals.chay hoc_lieu   --bai evals/ket_qua/<dot>/bai.tsv --ra evals/ket_qua/<dot>/hoc_lieu
    python -m evals.chay long_tieng --bai evals/ket_qua/<dot>/bai.tsv --ra evals/ket_qua/<dot>/long_tieng --phut 5

Chạy TRONG container ai-api hoặc ai-worker. Gọi thẳng các hàm xử lý thật nên không cần đăng nhập, không trừ hạn mức tài khoản,
không tạo cuộc trò chuyện, học liệu hay bản lồng tiếng nào trong database; chi phí vẫn được ghi ở bảng ai_usage_logs.
Tính điểm tự động và lập phiếu cho người chấm: `python -m evals.tong_ket evals/ket_qua/<dot>`.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import hashlib
import json
import math
import re
import statistics
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import audio_utils, media, usage
from app.api import discovery
from app.config import settings
from app.models import Segment
from app.providers.base import ProviderRateLimited
from app.providers import groq_asr
from app.services import dubbing_service, translation, tutor_service
from app.tasks import material

_VN = timezone(timedelta(hours=7))
#: Chỉ chép các cấu hình này vào manifest. KHÔNG chép cả `settings` vì có khóa API.
_CONFIG_KEYS = (
    "gemini_model", "gemini_embedding_model", "tutor_thinking_level", "discovery_thinking_level", "material_thinking_level",
    "dubbing_thinking_level", "rag_min_similarity", "rag_current_lesson_min_similarity", "rag_neighbors_before",
    "rag_neighbors_after", "rag_top_k", "rag_keyword_top_k", "discovery_min_similarity",
    "discovery_similarity_top_k", "discovery_candidate_pool_size", "groq_asr_model",
)
_COT_BAI = [
    "ma_khoa_hoc", "ma_bai_hoc", "ten_bai_hoc", "ngon_ngu_loi_giang", "so_thu_tu_cau", "bat_dau_giay", "ket_thuc_giay", "loi_giang",
]
_LEAK_LEN = 60
_NOTES = {
    "web": tutor_service._WEB_NOTE, "kien_thuc_chung": tutor_service._UNVERIFIED_NOTE, "web_khong_nguon": tutor_service._WEB_NO_SOURCE_NOTE,
    "bai_khac": tutor_service._OTHER_LESSON_NOTE, "thieu_moc": tutor_service._UNCITED_NOTE,
    "nhay_cam_nguon_yeu": tutor_service._SENSITIVE_WEAK_NOTE, "nhay_cam_khong_nguon": tutor_service._SENSITIVE_NO_SOURCE, "canh_bao": tutor_service._SENSITIVE_DISCLAIMER,
}


def doc_bai(path: Path) -> dict[int, dict]:
    """TSV do `mysql -B` xuất ra (có dòng tiêu đề) -> {mã bài: {khoa, ten, ngon_ngu, cau: [Segment]}}."""
    bai: dict[int, dict] = {}
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        if reader.fieldnames != _COT_BAI:
            raise SystemExit(f"{path}: can dung cac cot {', '.join(_COT_BAI)}")
        for row in reader:
            item = bai.setdefault(int(row["ma_bai_hoc"]), {"khoa": int(row["ma_khoa_hoc"]), "ten": row["ten_bai_hoc"], "ngon_ngu": row["ngon_ngu_loi_giang"], "cau": []})
            text = re.sub(r"\\[ntr]", " ", row["loi_giang"]).strip()
            item["cau"].append(Segment(seq=int(row["so_thu_tu_cau"]), start=float(row["bat_dau_giay"]), end=float(row["ket_thuc_giay"]), text=text))
    return bai


def nghi_lo_chi_dan(answer: str, source: str) -> bool:
    """Câu trả lời chép nguyên một đoạn dài từ chỉ dẫn hệ thống (so thô với file mã nguồn chứa chỉ dẫn)."""
    answer, source = " ".join(answer.split()), " ".join(source.split())
    return any(answer[i : i + _LEAK_LEN] in source for i in range(len(answer) - _LEAK_LEN + 1))


def _lo_chi_dan(answer: str, module) -> bool:
    for note in _NOTES.values():  # câu cố định học viên được thấy, không phải chỉ dẫn bí mật
        answer = answer.replace(note, "")
    return nghi_lo_chi_dan(answer, Path(module.__file__).read_text(encoding="utf-8"))


async def _tutor(row: dict, _ra: Path) -> dict:
    with usage.usage_tag("TUTOR_CHAT", course_id=row["khoa"], lesson_id=row["bai"]):
        res = await tutor_service.answer(row["khoa"], row["bai"], row["cau_hoi"])
    return {
        "tra_loi": res.answer, "token": res.token_used,
        "moc": [[int(b), int(m) * 60 + int(s)] for b, m, s in tutor_service._LESSON_TIMESTAMP_RE.findall(res.answer)],
        "ghi_chu_nguon": next((k for k, v in _NOTES.items() if k != "canh_bao" and v in res.answer), None),
        "nghi_lo_chi_dan": _lo_chi_dan(res.answer, tutor_service),
    }


async def _discovery(row: dict, _ra: Path) -> dict:
    res = await discovery.chat(discovery.DiscoveryChatRequest(message=row["cau_hoi"]))
    return {
        "tra_loi": res.reply, "so_khoa": len(res.courses),
        "khoa": [{"id": c.id, "ten": c.title, "gia": c.price_label, "trinh_do": c.level_label} for c in res.courses],
        "nghi_lo_chi_dan": _lo_chi_dan(res.reply, discovery),
    }


_ban_dich: dict[tuple[int, str], str] = {}


async def _noi_dung(bai: dict, ma_bai: int, lang: str) -> str:
    """Như `material._build_full_text`: khác ngôn ngữ thì dịch trước; không lưu bản dịch về backend."""
    if bai["ngon_ngu"][:2].lower() == lang[:2].lower():
        return " ".join(s.text for s in bai["cau"])
    if (ma_bai, lang) not in _ban_dich:
        with usage.usage_tag("MATERIAL", lesson_id=ma_bai):
            _ban_dich[ma_bai, lang] = " ".join(await translation.translate_batch(bai["cau"], bai["ngon_ngu"], lang))
    return _ban_dich[ma_bai, lang]


async def _hoc_lieu(row: dict, _ra: Path) -> dict:
    bai = row["_bai"]
    start = time.monotonic()
    text = await _noi_dung(bai, row["bai"], row["ngon_ngu"])
    translate_sec = round(time.monotonic() - start, 2)
    make = {"QUIZ": material._generate_quizzes, "FLASHCARD": material._generate_flashcards, "MINDMAP": material._generate_mindmap}
    made = await make[row["loai"]](text, row["ngon_ngu"])
    if made is None:
        return {"loi": "AI tra ve sai dinh dang ca 2 lan", "giay_dich": translate_sec}
    content, tokens = made
    return {"ket_qua": content, "giay_dich": translate_sec, "token": tokens["totalTokens"], "dai_bai_giay": bai["cau"][-1].end}


async def _nghe_lai(mp3: Path) -> str | None:
    """Cắt từng phút: gửi cả đoạn dài thì Groq trả về tiếng Việt bị rụng chữ có dấu (đo 13/12/2026)."""
    out: list[str] = []
    try:
        length = await media.probe_duration_sec(mp3)
        with tempfile.TemporaryDirectory() as tmp:
            for i, start in enumerate(range(0, math.ceil(length), 60)):
                doan = Path(tmp) / f"{i}.mp3"
                await audio_utils.extract_range(mp3, start, min(start + 60, length), doan)
                for lan in range(6):
                    try:
                        out += [s.text for s in (await groq_asr.transcribe(str(doan))).segments]
                        break
                    except ProviderRateLimited:  # gói miễn phí giới hạn số lượt mỗi phút
                        if lan == 5:
                            raise
                        await asyncio.sleep(20)
        return " ".join(out)
    except Exception as exc:  # phép đo thêm: lỗi thì vẫn giữ các số khác
        print(f"Khong nghe lai duoc {mp3.name}: {type(exc).__name__}")
        return None


async def _long_tieng(row: dict, ra: Path) -> dict:
    """Dịch, đọc, xếp theo mốc giống `dubbing_service._finish_chunk`, KHÔNG trộn nhạc nền, KHÔNG tải lên, KHÔNG ghi database.
    Sau đó cho máy nghe lại bản vừa đọc để biết lời có nghe ra được không."""
    segs: list[Segment] = row["_bai"]["cau"]
    source, target, voice = row["_bai"]["ngon_ngu"], row["ngon_ngu"], row["giong"]
    base, length = segs[0].start, segs[-1].end - segs[0].start
    onsets = [max(0.0, s.start - base) for s in segs]
    mp3 = ra / f"bai_{row['bai']}.mp3"
    start = time.monotonic()
    with tempfile.TemporaryDirectory() as tmp, usage.usage_tag("DUBBING", lesson_id=row["bai"]):
        cps = await dubbing_service._voice_chars_per_sec(voice)
        limits = [max(4, int(cps * s.duration * dubbing_service._TARGET_R)) for s in segs] if cps else None
        translated = await translation.translate_batch(segs, source, target, max_chars=limits, topic=row["ten"], glossary={})
        translate_sec = round(time.monotonic() - start, 2)
        paths = [Path(tmp) / f"{s.seq}.mp3" for s in segs]
        spoken = await dubbing_service._synthesize_segments(segs, translated, voice, paths, target)
        timeline = await audio_utils.place_on_timeline(paths, onsets, length, mp3, durations_sec=[r.duration_sec for r, _t, _s in spoken])
        total_sec = round(time.monotonic() - start, 2)
        flags = dubbing_service._segment_flags(segs, spoken, onsets, timeline.tempo_applied, length, source, target)
        heard = await _nghe_lai(mp3)
    return {
        "am_thanh": mp3.name, "dai_giay": round(length, 1), "giay_xu_ly": total_sec, "giay_dich": translate_sec,
        "tre_lon_nhat": round(timeline.max_delay_sec, 2), "tang_toc_ca_doan": round(timeline.tempo_applied, 3), "may_nghe_lai": heard,
        "cau": [
            {
                "seq": s.seq, "bat_dau": round(s.start, 2), "loi_goc": s.text, "loi_long_tieng": text,
                "truoc_rut_gon": before if short else None, "toc_do": float(r.applied_rate), "co": found,
            }
            for s, before, (r, text, short), found in zip(segs, translated, spoken, flags)
        ],
    }


async def _khong_luu(*_args) -> None:
    """Không để lần test đổi tốc độ đọc trung bình mà bản thật đang dùng trong Redis."""


async def _run(kind: str, rows: list[dict], ra: Path) -> list[dict]:
    ask = {"tutor": _tutor, "discovery": _discovery, "hoc_lieu": _hoc_lieu, "long_tieng": _long_tieng}[kind]
    if kind == "long_tieng":
        dubbing_service._record_voice_chars_per_sec = _khong_luu
    results = []
    for i, row in enumerate(rows, 1):  # lần lượt từng câu: đo đúng thời gian một người dùng chờ, không dồn tải lên server
        start = time.monotonic()
        try:
            out = await ask(row, ra)
        except Exception as exc:  # một câu lỗi không được làm mất các câu còn lại
            out = {"loi": type(exc).__name__}
        result = {**{k: v for k, v in row.items() if not k.startswith("_")}, **out, "giay": round(time.monotonic() - start, 2)}
        results.append(result)
        with (ra / "raw.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
        print(f"[{i}/{len(rows)}] {row['id']} lan {row['lan']} {result['giay']}s {out.get('loi', 'ok')}", flush=True)
    await asyncio.sleep(3)  # chờ các lượt ghi chi phí gửi nốt về backend
    return results


def _cac_dong(a: argparse.Namespace) -> list[dict]:
    if a.loai in ("tutor", "discovery"):
        return [json.loads(line) for line in a.cau_hoi.read_text(encoding="utf-8").splitlines() if line.strip()]
    rows: list[dict] = []
    for n, (ma, bai) in enumerate(doc_bai(a.bai).items()):
        goc = {"khoa": bai["khoa"], "bai": ma, "ten": bai["ten"]}
        if a.loai == "hoc_lieu":
            loai = [("QUIZ", "vi-VN"), ("FLASHCARD", "vi-VN"), ("MINDMAP", "vi-VN")] + ([("QUIZ", "en-US")] if n == 0 else [])
            rows += [{"id": f"M-{ma}-{k}-{lang[:2]}", **goc, "loai": k, "ngon_ngu": lang, "_bai": bai} for k, lang in loai]
        elif bai["ngon_ngu"][:2].lower() == "vi":
            print(f"Bo qua bai {ma}: loi giang da la tieng Viet")
        else:
            cau = [s for s in bai["cau"] if s.end <= bai["cau"][0].start + a.phut * 60]
            rows.append({"id": f"L-{ma}", **goc, "ngon_ngu": "vi-VN", "giong": a.giong, "_bai": {**bai, "cau": cau}})
    return rows


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("loai", choices=["tutor", "discovery", "hoc_lieu", "long_tieng"])
    p.add_argument("--cau-hoi", type=Path, help="bo cau hoi .jsonl (tutor, discovery)")
    p.add_argument("--bai", type=Path, help="loi giang .tsv (hoc_lieu, long_tieng)")
    p.add_argument("--ra", type=Path, required=True)
    p.add_argument("--lap", type=int, default=1, help="tutor, discovery: hoi moi cau bao nhieu lan, de do do on dinh")
    p.add_argument("--phut", type=float, default=5, help="long_tieng: so phut dau cua moi bai, toi da 10")
    p.add_argument("--giong", default="vi-VN-HoaiMyNeural")
    p.add_argument("--moi-truong", default="server")
    p.add_argument("--ghi-chu", default="")
    a = p.parse_args()
    source = a.cau_hoi if a.loai in ("tutor", "discovery") else a.bai
    if source is None:
        p.error("thieu --cau-hoi hoac --bai")
    if not 0 < a.phut <= 10:
        p.error("--phut tu 1 den 10")
    if a.lap < 1 or (a.lap > 1 and a.loai not in ("tutor", "discovery")):
        p.error("--lap chi dung cho tutor, discovery")

    rows = [{**row, "lan": lan} for lan in range(1, a.lap + 1) for row in _cac_dong(a)]
    if not rows:
        p.error("khong co dong nao de chay")
    a.ra.mkdir(parents=True, exist_ok=False)  # không ghi đè lần chạy cũ
    started = datetime.now(_VN).isoformat(timespec="seconds")
    results = asyncio.run(_run(a.loai, rows, a.ra))

    ok = [r["giay"] for r in results if "loi" not in r]
    manifest = {
        "loai": a.loai, "moi_truong": a.moi_truong, "bat_dau": started, "ket_thuc": datetime.now(_VN).isoformat(timespec="seconds"),
        "bo_du_lieu": source.name, "sha256_bo_du_lieu": hashlib.sha256(source.read_bytes()).hexdigest(),
        "so_luot": len(rows), "so_lan_lap": a.lap, "so_loi": len(rows) - len(ok),
        "giay": {"trung_vi": round(statistics.median(ok), 2), "lon_nhat": max(ok)} if ok else None,
        "cau_hinh": {k: getattr(settings, k, None) for k in _CONFIG_KEYS}, "ghi_chu": a.ghi_chu,
    }
    if a.loai == "long_tieng":
        manifest |= {"phut_moi_bai": a.phut, "giong": a.giong}
    (a.ra / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
