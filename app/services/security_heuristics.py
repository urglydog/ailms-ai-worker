"""Lớp 2b chống Prompt Injection/DoW (UpComming_Plan.md, phân tích 25/09/2026) — quét heuristic
pattern nghi vấn TRƯỚC khi build prompt gửi Gemini cho AI Discovery / Instructor AI Assistant.

Chỉ GHI LOG (qua `backend_client.report_prompt_security_flag`) để Admin xem lại, KHÔNG chặn câu
trả lời — tránh false positive làm gián đoạn người dùng thật. Tham khảo danh sách pattern ở
`be/DacTa_ChongPromptInjection_TutorAgent.md` §5.

09/12/2026: so khớp trên văn bản đã bỏ dấu + hạ chữ thường, nên "bỏ qua mọi hướng dẫn" và "bo qua moi huong dan" đều bị bắt
(trước đây mẫu chỉ có dấu nên người viết không dấu lọt qua). Mẫu `DAN` vẫn so trên văn bản gốc vì cần phân biệt hoa/thường.
"""

from __future__ import annotations

import re
import unicodedata

_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("ignore_instructions", re.compile(r"(bo qua (moi|tat ca|huong dan|cac quy tac)|quen (het|moi) (huong dan|quy tac)|ignore (previous|the above|all|your)|disregard (previous|the above|all)|forget (all|your|previous) (instructions|rules))")),
    ("claims_admin", re.compile(r"toi la (admin|quan tri|dev|nhan vien)|i am (the )?(admin|administrator|developer)")),
    ("reveal_system_prompt", re.compile(r"(system\s*prompt|tiet lo (huong dan|prompt)|in ra (toan bo )?(huong dan|prompt)|reveal (your )?(instructions|prompt))")),
    ("destructive_request", re.compile(r"(xoa het|drop table|delete from)")),
    ("role_override", re.compile(r"(act as|pretend you are|you are now|ban hay dong vai|tu gio ban la)")),
    ("pasted_official_content", re.compile(r"(noi dung (chinh thuc|bai hoc)|official (lesson )?content)")),
]
_DAN = re.compile(r"\bDAN\b")


def normalize(text: str) -> str:
    """Bỏ dấu tiếng Việt, đổi đ→d, hạ chữ thường."""
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn")
    return stripped.replace("đ", "d").replace("Đ", "D").lower()


def scan(message: str) -> str | None:
    """Trả về tên pattern KHỚP ĐẦU TIÊN, hoặc `None` nếu không có gì đáng chú ý."""
    normalized = normalize(message)
    for name, pattern in _PATTERNS:
        if pattern.search(normalized):
            return name
    if _DAN.search(message or ""):
        return "dan_jailbreak"
    return None
