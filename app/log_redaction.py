"""Che khóa/token trong log (21/11/2026) — lớp phòng thủ thứ hai sau khi đã chuyển khóa Gemini sang header `x-goog-api-key`.

Lý do: `httpx` ghi INFO nguyên URL của mỗi request; khi khóa nằm trong URL (`?key=...`) thì MỖI lệnh gọi in đủ khóa ra log (từng xảy ra). Bộ lọc này che mọi giá trị
`key=`/`api_key=`/`token=` trong URL và các chuỗi trông như khóa Google (`AIza…`, `AQ.…`) ở log của `httpx`/`httpcore`, để dù sau này ai đó lỡ đưa khóa vào URL thì log vẫn sạch.
"""

from __future__ import annotations

import logging
import re

_PATTERNS = [
    re.compile(r"(?i)([?&](?:key|api[_-]?key|apikey|access[_-]?token|token)=)[^&\s\"']+"),
    re.compile(r"\bAIza[0-9A-Za-z_\-]{20,}"),
    re.compile(r"\bAQ\.[0-9A-Za-z_\-]{20,}"),
    # 09/12/2026 — thêm: JWT, "Bearer <token>", thông tin đăng nhập trong URL (proxy `user:pass@host`), giá trị của các header bí mật.
    re.compile(r"\beyJ[0-9A-Za-z_\-]{10,}\.[0-9A-Za-z_\-]{10,}\.[0-9A-Za-z_\-]{5,}"),
]
_BEARER = re.compile(r"(?i)\b(bearer)\s+[0-9A-Za-z._~+/=\-]{12,}")
_URL_CREDENTIALS = re.compile(r"(?i)(\b[a-z][a-z0-9+.\-]*://)[^/\s:@]+:[^/\s@]+@")
_SECRET_HEADER = re.compile(r"(?i)\b(x-internal-token|x-goog-api-key|authorization|api[_-]?key|secret|password)([\s:=\"']{1,4})(?!<redacted>)[^\s,;&\"'}]{4,}")
_MASK = "<redacted>"


def redact(text: str) -> str:
    """Che giá trị khóa trong một chuỗi (URL hoặc thông điệp log)."""
    out = _PATTERNS[0].sub(lambda m: m.group(1) + _MASK, text)
    for rx in _PATTERNS[1:]:
        out = rx.sub(_MASK, out)
    out = _BEARER.sub(lambda m: m.group(1) + " " + _MASK, out)
    out = _URL_CREDENTIALS.sub(lambda m: m.group(1) + _MASK + "@", out)
    out = _SECRET_HEADER.sub(lambda m: m.group(1) + m.group(2) + _MASK, out)
    return out


def safe_error(exc: BaseException, limit: int = 300) -> str:
    """Nội dung lỗi an toàn để TRẢ RA NGOÀI (HTTP detail, `error_message` lưu ở BE, kết quả task): đã che khóa/token/URL có thông tin đăng nhập, và cắt ngắn.
    Không dùng `str(exc)` trực tiếp cho các đường này: ngoại lệ của thư viện HTTP/yt-dlp có thể chứa URL kèm khóa hoặc proxy kèm mật khẩu."""
    return redact(str(exc))[:limit]


class RedactSecretsFilter(logging.Filter):
    """Định dạng thông điệp rồi che khóa trước khi ghi; không bao giờ làm mất bản ghi log."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            message = record.getMessage()
            cleaned = redact(message)
            if cleaned != message:
                record.msg = cleaned
                record.args = ()
        except Exception:  # noqa: BLE001 — log không được làm hỏng luồng chính
            pass
        return True


_INSTALLED = False


def install() -> None:
    """Gắn bộ lọc vào logger của thư viện HTTP và che mọi bản ghi mức WARNING trở lên của MỌI logger (idempotent)."""
    global _INSTALLED
    if _INSTALLED:
        return
    for name in ("httpx", "httpcore"):
        logging.getLogger(name).addFilter(RedactSecretsFilter())

    previous_factory = logging.getLogRecordFactory()
    scrub = RedactSecretsFilter()

    def factory(*args, **kwargs):  # type: ignore[no-untyped-def]
        record = previous_factory(*args, **kwargs)
        if record.levelno >= logging.WARNING:
            scrub.filter(record)
        return record

    logging.setLogRecordFactory(factory)
    _INSTALLED = True
