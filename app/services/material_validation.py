"""Kiểm tra đầu ra của AI khi sinh học liệu (09/12/2026).

Trước đây chỉ phần tử ĐẦU TIÊN của mảng JSON được kiểm; câu hỏi có `correct_answer` không trùng lựa chọn nào bị BE lưu thành câu KHÔNG có đáp án đúng
(`optText.equals(correct_answer)` luôn sai) — học viên làm đúng vẫn bị chấm sai. Module này kiểm TỪNG phần tử, sửa những lỗi chỉ khác khoảng trắng/hoa-thường,
loại phần tử không cứu được, và trả về số lượng đã loại để ghi log — không bao giờ ném lỗi.
"""

from __future__ import annotations

import re
from typing import Any


def _norm(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value)).strip().casefold()


def _text(value: Any) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def clean_flashcards(data: Any) -> tuple[list[dict], int]:
    """Giữ thẻ có `front_text` và `back_text` là chuỗi không rỗng. Trả (danh sách thẻ hợp lệ, số thẻ bị loại)."""
    if not isinstance(data, list):
        return [], 0
    kept: list[dict] = []
    for card in data:
        front = _text(card.get("front_text")) if isinstance(card, dict) else None
        back = _text(card.get("back_text")) if isinstance(card, dict) else None
        if front and back:
            kept.append({"front_text": front, "back_text": back})
    return kept, len(data) - len(kept)


def clean_quizzes(data: Any) -> tuple[list[dict], int]:
    """Giữ câu hỏi có đúng 4 lựa chọn khác nhau và `correct_answer` khớp ĐÚNG MỘT lựa chọn (sau khi chuẩn hóa khoảng trắng/hoa-thường).
    `correct_answer` được ghi lại thành đúng chuỗi của lựa chọn đó để BE so sánh chính xác được. Trả (câu hợp lệ, số câu bị loại)."""
    if not isinstance(data, list):
        return [], 0
    kept: list[dict] = []
    for q in data:
        if not isinstance(q, dict):
            continue
        content = _text(q.get("content"))
        options_raw = q.get("options")
        if not content or not isinstance(options_raw, list) or len(options_raw) != 4:
            continue
        options = [_text(o) for o in options_raw]
        if any(o is None for o in options):
            continue
        normalized = [_norm(o) for o in options]
        if len(set(normalized)) != 4:  # hai lựa chọn trùng nhau → câu hỏi mơ hồ
            continue
        answer = q.get("correct_answer")
        if answer is None:
            continue
        matches = [i for i, n in enumerate(normalized) if n == _norm(answer)]
        if len(matches) != 1:  # không có / nhiều hơn một lựa chọn khớp đáp án
            continue
        timestamp = q.get("video_timestamp")
        kept.append({
            "content": content,
            "options": options,
            "correct_answer": options[matches[0]],
            "topic_tag": _text(q.get("topic_tag")) or "",
            "video_timestamp": int(timestamp) if isinstance(timestamp, (int, float)) and not isinstance(timestamp, bool) and timestamp >= 0 else 0,
        })
    return kept, len(data) - len(kept)
