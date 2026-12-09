"""Che thông tin cá nhân trước khi văn bản người dùng gõ được gửi cho AI bên ngoài (09/12/2026).

Chỉ che những mẫu gần như chắc chắn là dữ liệu cá nhân/tài chính: email, số điện thoại Việt Nam, số thẻ thanh toán (qua kiểm Luhn), số căn cước 12 chữ số.
Tên riêng và địa chỉ KHÔNG thể nhận ra đáng tin bằng quy tắc nên không che — người dùng được nhắc không nhập các thông tin đó. Không bao giờ ném lỗi; trả kèm SỐ mục
đã che (để ghi log) chứ không bao giờ trả/ghi lại nội dung đã che.
"""

from __future__ import annotations

import re

_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}")
_CARD_RE = re.compile(r"(?<!\d)(?:\d[ \-]?){12,18}\d(?!\d)")
_PHONE_RE = re.compile(r"(?<![\w])(?:\+84|84|0)[ .\-]?(?:\d[ .\-]?){8,9}\d(?!\d)")
_CCCD_RE = re.compile(r"(?<!\d)\d{12}(?!\d)")


def _luhn_ok(digits: str) -> bool:
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 1:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def redact(text: str) -> tuple[str, int]:
    """Trả (văn bản đã che, số mục đã che)."""
    if not text:
        return text, 0
    count = 0

    def card(m: re.Match[str]) -> str:
        nonlocal count
        digits = re.sub(r"\D", "", m.group(0))
        if 13 <= len(digits) <= 19 and _luhn_ok(digits):
            count += 1
            return "[số thẻ]"
        return m.group(0)

    def sub(pattern: re.Pattern[str], label: str, value: str) -> str:
        nonlocal count
        value, n = pattern.subn(label, value)
        count += n
        return value

    out = _CARD_RE.sub(card, text)
    out = sub(_PHONE_RE, "[số điện thoại]", out)
    out = sub(_CCCD_RE, "[số căn cước]", out)
    out = sub(_EMAIL_RE, "[email]", out)
    return out, count
