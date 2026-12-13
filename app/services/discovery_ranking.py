"""Chọn khóa học trả về cho Discovery — thuần Python, KHÔNG gọi AI nên kiểm thử được offline.

Vấn đề cũ (đo trên server 13/12/2026):
- Khi AI chọn một bộ lọc (trình độ, danh mục...), mọi khóa qua bộ lọc đều được giữ lại, chỉ xếp lại thứ tự → hỏi
  "có khóa tiếng Anh nào không" ra hàng chục khóa không liên quan, trong khi chữ trả lời nói "không có".
- Xếp hạng chỉ bằng điểm vector nên "học python cho người mới" xếp "Lập trình hướng đối tượng" trên "Python for Data Beginners".

Cách làm: điểm = điểm vector (nếu có) + thưởng khi từ khóa ĐẶC TRƯNG trùng tên khóa. Từ khóa quá phổ biến trong danh mục
(vd "beginners") bị bỏ để không kéo cả danh mục vào. Chỉ trả tối đa `limit` khóa. Không có khóa nào đạt thì trả rỗng,
trừ khi người dùng chỉ lọc (không nêu chủ đề): khi đó lấy khóa đánh giá cao nhất qua bộ lọc.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

# Số khóa tối đa hiện thành thẻ.
MAX_CARDS = 6
# Từ xuất hiện ở hơn tỉ lệ này số tên khóa thì coi là phổ biến, không dùng để chọn khóa.
GENERIC_TOKEN_RATIO = 0.08
# Thưởng mỗi từ khóa đặc trưng trùng tên khóa, và mức tối đa.
TITLE_BONUS = 0.10
TITLE_BONUS_CAP = 0.20

_STOPWORDS = frozenset(
    "hoc khoa cho nguoi moi co ban nao khong minh toi muon can tim goi y nen la va the a an of and in to for i me my "
    "course courses learn learning want need looking find some any is are do you have has with about khoahoc lop "
    "duoi tren tu den mien phi gia re dat nhat tot hay".split()
)
# Cụm người dùng hay gõ tiếng Việt mà tên khóa ghi bằng tiếng Anh.
_ALIASES = {
    "tieng anh": ("english",),
    "tieng nhat": ("japanese",),
    "tieng trung": ("chinese",),
    "tri tue nhan tao": ("ai",),
    "may hoc": ("machine learning",),
    "lap trinh": ("programming", "coding"),
}


def normalize(text: str) -> str:
    """Chữ thường, bỏ dấu, chỉ còn chữ-số và khoảng trắng. 'Tiếng Anh' -> 'tieng anh'."""
    text = unicodedata.normalize("NFD", (text or "").lower().replace("đ", "d"))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


#: Một "từ khóa" là một nhóm cách viết đồng nghĩa: khóa trùng nếu tên chứa BẤT KỲ cách viết nào trong nhóm.
Token = tuple[str, ...]


def keyword_tokens(keyword: str | None, message: str | None) -> list[Token]:
    """Từ khóa tìm kiếm. Ưu tiên trường `keyword` AI trích ra (ngắn, đúng ý); không có thì dùng cả câu hỏi.
    Cụm như "tiếng anh" là MỘT từ khóa (kèm 'english'), không tách rời, để chữ "tiếng" không kéo cả khóa tiếng Nhật vào."""
    kw, msg = normalize(keyword or ""), normalize(message or "")
    base = f" {kw or msg} "
    everything = f" {kw} {msg} "
    groups: list[Token] = []
    for phrase, extra in _ALIASES.items():
        if f" {phrase} " in everything:
            groups.append((phrase, *extra))
            base = base.replace(f" {phrase} ", " ")
    for w in base.split():
        if w in _STOPWORDS or len(w) < 2 or re.fullmatch(r"\d+k?", w) or (w,) in groups:
            continue
        groups.append((w,))
    return groups


def _title_hits(title: str, tokens: list[Token]) -> int:
    """Số từ khóa trùng tên khóa: đúng cả từ/cụm, hoặc là đầu của một từ (python ~ pythons) khi dài từ 4 ký tự."""
    norm = f" {normalize(title)} "
    return sum(1 for group in tokens if any(f" {v} " in norm or (len(v) >= 4 and f" {v}" in norm) for v in group))


def specific_tokens(tokens: list[Token], titles: list[str]) -> list[Token]:
    """Bỏ các từ xuất hiện ở quá nhiều tên khóa (vd 'beginners', 'tutorial')."""
    if not titles:
        return tokens
    limit = max(3, int(len(titles) * GENERIC_TOKEN_RATIO))
    return [t for t in tokens if sum(1 for title in titles if _title_hits(title, [t])) <= limit]


@dataclass(frozen=True)
class Candidate:
    course_id: int
    title: str
    rating: float
    similarity: float | None = None


@dataclass(frozen=True)
class Selection:
    course_ids: list[int]
    #: "exact" = có khóa trùng từ khóa đặc trưng ở tên; "near" = chỉ gần nghĩa; "browse" = người dùng chỉ lọc, không nêu chủ đề.
    quality: str


def select_courses(
    candidates: list[Candidate], tokens: list[Token], *, min_similarity: float, limit: int = MAX_CARDS,
    browse_pool: list[Candidate] | None = None,
) -> Selection:
    """`candidates`: khóa đã qua bộ lọc cứng (giá, trình độ), kèm điểm vector nếu có (đã đạt ngưỡng).
    `tokens`: kết quả `specific_tokens`. `browse_pool`: dùng khi `tokens` rỗng và người dùng chỉ lọc."""
    scored: list[tuple[float, float, int, bool]] = []
    # Khóa chỉ trùng tên (không có điểm vector) phải trùng ít nhất nửa số từ khóa, để một chữ chung chung
    # ("máy", "tiếng") không đủ kéo khóa lạc đề vào.
    need = max(1, (len(tokens) + 1) // 2)
    for c in candidates:
        hits = _title_hits(c.title, tokens) if tokens else 0
        if c.similarity is None and hits < need:
            continue
        base = c.similarity if c.similarity is not None else min_similarity
        scored.append((base + min(TITLE_BONUS * hits, TITLE_BONUS_CAP), c.rating, c.course_id, hits > 0))
    if scored:
        scored.sort(key=lambda s: (-s[0], -s[1], s[2]))
        top = scored[:limit]
        return Selection([s[2] for s in top], "exact" if any(s[3] for s in top) else "near")
    if not tokens and browse_pool:
        best = sorted(browse_pool, key=lambda c: (-c.rating, c.course_id))[:limit]
        return Selection([c.course_id for c in best], "browse")
    return Selection([], "near")


def price_ok(final_price: float | None, is_free: bool, *, price_type: str | None, min_price: float | None,
             max_price: float | None) -> bool:
    price = 0.0 if is_free else (final_price if final_price is not None else 0.0)
    if price_type == "FREE" and not (is_free or price == 0):
        return False
    if price_type == "PAID" and (is_free or price == 0):
        return False
    if min_price is not None and price < min_price:
        return False
    if max_price is not None and price > max_price:
        return False
    return True
