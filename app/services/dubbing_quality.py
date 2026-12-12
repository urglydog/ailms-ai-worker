"""Kiểm tra tự động từng câu lồng tiếng bằng CODE (12/12/2026) — không gọi AI, không tốn phí.

Mục đích: AI dịch/đọc sai mà không ai biết là lỗi nguy hiểm nhất. Trước đây câu thiếu bản dịch bị đọc nguyên tiếng gốc, câu trống
thành khoảng lặng, đoạn cuối bị cắt, tất cả chỉ nằm trong log. Giờ mỗi câu mang danh sách cờ, lưu cùng transcript (`quality_flags`).

Các cờ về NỘI DUNG (số, phủ định) là phép so thô nên có thể báo nhầm; chúng chỉ dùng để yêu cầu dịch lại 1 lần và để người xem lại,
KHÔNG tự xoá hay chặn câu nào.
"""

from __future__ import annotations

import re

#: Whisper không chắc mình nghe đúng câu gốc.
ASR_UNCERTAIN = "ASR_UNCERTAIN"
#: Câu đích vẫn là nguyên văn ngôn ngữ gốc.
UNTRANSLATED = "UNTRANSLATED"
#: Câu gốc có lời nhưng bản lồng tiếng im lặng.
SILENT = "SILENT"
#: Có số trong câu gốc không thấy trong bản dịch.
NUMBER_MISMATCH = "NUMBER_MISMATCH"
#: Câu gốc phủ định nhưng bản dịch không có từ phủ định.
NEGATION_LOST = "NEGATION_LOST"
#: Đọc ở mức tăng tốc tối đa (×1.3).
MAX_SPEED = "MAX_SPEED"
#: Dài hơn khung thời gian của câu gốc dù đã tăng tốc.
OVERRUN = "OVERRUN"
#: Bị cắt vì vượt quá cuối phân đoạn.
CUT_OFF = "CUT_OFF"

# Ngưỡng mặc định của chính Whisper (decode: logprob_threshold, compression_ratio_threshold, no_speech_threshold).
_MIN_AVG_LOGPROB = -1.0
_MAX_COMPRESSION_RATIO = 2.4
_MAX_NO_SPEECH_PROB = 0.6

_NUMBER_RE = re.compile(r"\d+(?:[.,]\d+)*")
_WORD_RE = re.compile(r"[^\W_]+")

_NUMBER_WORDS: dict[str, dict[str, tuple[str, ...]]] = {
    "en": {
        "0": ("zero",), "1": ("one", "first", "a", "an"), "2": ("two", "second", "twice", "both"), "3": ("three", "third"),
        "4": ("four", "fourth"), "5": ("five", "fifth"), "6": ("six", "sixth"), "7": ("seven", "seventh"), "8": ("eight", "eighth"),
        "9": ("nine", "ninth"), "10": ("ten", "tenth"), "11": ("eleven",), "12": ("twelve", "dozen"), "13": ("thirteen",), "14": ("fourteen",), "15": ("fifteen",), "16": ("sixteen",),
        "17": ("seventeen",), "18": ("eighteen",), "19": ("nineteen",),
        "20": ("twenty",), "30": ("thirty",), "40": ("forty",), "50": ("fifty", "half"), "60": ("sixty",), "70": ("seventy",),
        "80": ("eighty",), "90": ("ninety",), "100": ("hundred",), "1000": ("thousand",), "1000000": ("million",),
    },
    "vi": {
        "0": ("không",), "1": ("một", "nhất", "mốt"), "2": ("hai", "nhì", "đôi"), "3": ("ba",), "4": ("bốn", "tư"), "5": ("năm", "lăm"),
        "6": ("sáu",), "7": ("bảy", "bẩy"), "8": ("tám",), "9": ("chín",), "10": ("mười", "chục"), "11": ("mười một",),
        "12": ("mười hai", "tá"), "13": ("mười ba",), "14": ("mười bốn",), "15": ("mười lăm",), "16": ("mười sáu",), "17": ("mười bảy",),
        "18": ("mười tám",), "19": ("mười chín",), "20": ("hai mươi",), "30": ("ba mươi",), "40": ("bốn mươi",),
        "50": ("năm mươi", "nửa"), "60": ("sáu mươi",), "70": ("bảy mươi",), "80": ("tám mươi",), "90": ("chín mươi",),
        "100": ("trăm",), "1000": ("nghìn", "ngàn"), "1000000": ("triệu",),
    },
}

#: Từ phủ định MẠNH ở câu gốc (bỏ các từ hay dùng trong câu hỏi/thành ngữ để đỡ báo nhầm).
_STRONG_NEGATION = {
    "en": re.compile(r"\b(?:not|never|cannot|without|\w+n['’]t)\b(?!\s+only\b)", re.IGNORECASE),
    "vi": re.compile(r"\b(?:đừng|chưa|chẳng|không (?:bao giờ|nên|thể|được|phải|cần|có))\b", re.IGNORECASE),
}
#: Mọi dấu hiệu phủ định chấp nhận được ở bản dịch.
_ANY_NEGATION = {
    "en": re.compile(r"\b(?:not|no|never|cannot|without|none|neither|nor|nothing|nobody|avoid|unable|lack\w*|fail\w*|\w+n['’]t|un\w+|im\w+|in\w+)\b", re.IGNORECASE),
    "vi": re.compile(r"\b(?:không|chưa|chẳng|chả|đừng|tránh|thiếu|khỏi|cấm|hết|mất|vô|phi|khó|ngoại trừ|trừ khi)\b", re.IGNORECASE),
}


def _base(lang: str | None) -> str:
    """"vi-VN", "vi", "Vietnamese" -> "vi" (Groq trả tên tiếng Anh viết thường, BE gửi mã locale)."""
    return (lang or "").strip().lower()[:2]


def _numbers(text: str) -> set[str]:
    """Bỏ dấu phân cách: "1,000" (Anh) và "1.000" (Việt) là cùng một số; "3.5" và "3,5" cũng vậy."""
    return {re.sub(r"[.,]", "", n) for n in _NUMBER_RE.findall(text)}


def _has_number(number: str, text: str, lang: str) -> bool:
    if number in _numbers(text):
        return True
    padded = f" {' '.join(_WORD_RE.findall(text.lower()))} "
    return any(f" {word} " in padded for word in _NUMBER_WORDS[lang].get(number, ()))


def is_untranslated(source: str, target: str, source_lang: str | None, target_lang: str | None) -> bool:
    if _base(source_lang) == _base(target_lang):
        return False
    src, tgt = _WORD_RE.findall(source.lower()), _WORD_RE.findall(target.lower())
    if len(src) < 4 or not tgt:
        return False                      # câu ngắn thường chỉ là tên riêng/thuật ngữ, giữ nguyên là đúng
    overlap = len(set(src) & set(tgt)) / len(set(src))
    return overlap >= 0.8


def content_issues(source: str, target: str, source_lang: str | None, target_lang: str | None) -> list[str]:
    """So câu gốc với câu đích. Phần số/phủ định chỉ chạy khi cả hai ngôn ngữ nằm trong bộ từ đã khai (Anh, Việt)."""
    if not target.strip():
        return []
    if is_untranslated(source, target, source_lang, target_lang):
        return [UNTRANSLATED]
    src, tgt = _base(source_lang), _base(target_lang)
    issues: list[str] = []
    if tgt in _NUMBER_WORDS and any(not _has_number(n, target, tgt) for n in _numbers(source)):
        issues.append(NUMBER_MISMATCH)
    if src in _STRONG_NEGATION and tgt in _ANY_NEGATION and _STRONG_NEGATION[src].search(source) and not _ANY_NEGATION[tgt].search(target):
        issues.append(NEGATION_LOST)
    return issues


def shortening_loses_meaning(before: str, after: str, lang: str | None) -> bool:
    """Bản rút gọn làm rơi số hoặc từ phủ định so với bản trước khi rút gọn -> không dùng."""
    base = _base(lang)
    if base not in _NUMBER_WORDS:
        return False
    if any(not _has_number(n, after, base) for n in _numbers(before)):
        return True
    return bool(_STRONG_NEGATION[base].search(before)) and not _ANY_NEGATION[base].search(after)


def is_asr_uncertain(avg_logprob: float | None, no_speech_prob: float | None, compression_ratio: float | None) -> bool:
    return (
        (avg_logprob is not None and avg_logprob < _MIN_AVG_LOGPROB)
        or (no_speech_prob is not None and no_speech_prob > _MAX_NO_SPEECH_PROB)
        or (compression_ratio is not None and compression_ratio > _MAX_COMPRESSION_RATIO)
    )
