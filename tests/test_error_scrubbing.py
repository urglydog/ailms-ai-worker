"""Nội dung lỗi trả ra ngoài / ghi log phải được che khóa, token, mật khẩu proxy (09/12/2026)."""

import logging

from app import log_redaction

# Chuỗi GIẢ có hình dạng khóa thật, ghép lúc chạy để mã nguồn không chứa nguyên văn (tránh công cụ quét khóa báo nhầm).
GOOGLE_LIKE = "AI" + "za" + "Sy" + "A1234567890abcdefghijklmnopqrstuv"
JWT_LIKE = "ey" + "JhbGciOiJIUzI1NiJ9" + "." + "ey" + "JzdWIiOiIxMjM0NTY3ODkwIn0" + "." + "abcdefghij"

SECRETS = [
    "https://api.example.test/v1/x?key=SECRETVALUE12345&a=1",
    "request failed: Bearer abcdef0123456789abcdef0123456789",
    "proxy http://user1:p4ssw0rd@10.0.0.5:8080 loi",
    GOOGLE_LIKE,
    "X-Internal-Token: super-secret-token-value",
    JWT_LIKE,
    "password=hunter2hunter2",
]
LEAKS = ["SECRETVALUE12345", "abcdef0123456789abcdef0123456789", "p4ssw0rd", GOOGLE_LIKE[:16], "super-secret-token-value", JWT_LIKE[20:32], "hunter2"]


def test_redact_masks_every_known_secret_shape():
    for raw, leak in zip(SECRETS, LEAKS):
        assert leak not in log_redaction.redact(raw), raw


def test_safe_error_masks_and_truncates():
    exc = RuntimeError("GET https://h.test/?key=SECRETVALUE12345 failed " + "x" * 1000)
    out = log_redaction.safe_error(exc)
    assert "SECRETVALUE12345" not in out and len(out) <= 300


def test_ordinary_error_text_is_left_readable():
    assert log_redaction.safe_error(ValueError("Khong tim thay bai hoc 42")) == "Khong tim thay bai hoc 42"


def test_warning_records_from_any_logger_are_scrubbed_but_info_is_untouched(caplog):
    log_redaction.install()
    logger = logging.getLogger("app.some.module")
    with caplog.at_level(logging.INFO):
        logger.warning("Proxy loi: %s", "http://u:p4ssw0rd@10.0.0.5:8080")
        logger.info("dang xu ly password=khongBiChe")
    warn, info = caplog.records[-2], caplog.records[-1]
    assert "p4ssw0rd" not in warn.getMessage()
    assert "khongBiChe" in info.getMessage()
