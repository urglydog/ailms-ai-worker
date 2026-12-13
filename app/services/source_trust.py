"""Nguồn chính thống cho câu trả lời của Gia sư AI (13/12/2026). So tên miền bằng code vì lời dặn trong prompt không ép được Google Search chọn trang nào."""

import re

#: Đuôi tên miền chỉ cấp cho cơ quan nhà nước, trường học, tổ chức quốc tế: gov.vn, nhs.gov.uk, mit.edu, ox.ac.uk, who.int...
_OFFICIAL_RE = re.compile(r"(?:^|\.)(?:gov|edu|ac|mil)(?:\.[a-z]{2})?$|(?:^|\.)(?:gouv\.fr|gc\.ca|admin\.ch|europa\.eu|int)$")

#: Bệnh viện, tạp chí khoa học, tổ chức chuyên ngành không dùng các đuôi trên. Khớp cả tên miền con.
_TRUSTED = frozenset("""
nhs.uk nice.org.uk mayoclinic.org clevelandclinic.org hopkinsmedicine.org medicines.org.uk cochrane.org cochranelibrary.com
vinmec.com tamanhhospital.vn umcclinics.com.vn bvdaihoc.com.vn choray.vn
bvnguyentriphuong.com.vn bvbnd.vn benhvien108.vn benhvienthucuc.vn medlatec.vn bacninhcdc.vn bhf.org.uk heart.org heartresearch.org.uk
nature.com science.org thelancet.com nejm.org bmj.com jamanetwork.com plos.org sciencedirect.com springer.com wiley.com oup.com frontiersin.org
chinhphu.vn vbpl.vn thuvienphapluat.vn un.org worldbank.org imf.org oecd.org bis.org
""".split())


def domain_of(title: str, uri: str) -> str:
    """Link nguồn của Gemini là link chuyển hướng của Google, tên miền thật nằm ở tiêu đề; tiêu đề không phải tên miền thì lấy từ link."""
    text = (title or "").strip().lower()
    if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", text):
        found = re.match(r"https?://([^/:?#]+)", (uri or "").strip().lower())
        text = found.group(1) if found else ""
    return text.removeprefix("www.")


def is_trusted(title: str, uri: str) -> bool:
    domain = domain_of(title, uri)
    return bool(_OFFICIAL_RE.search(domain)) or any(domain == d or domain.endswith("." + d) for d in _TRUSTED)


def trusted_first(sources: tuple[tuple[str, str], ...]) -> tuple[tuple[str, str], ...]:
    """Đưa nguồn chính thống lên đầu, giữ nguyên thứ tự trong từng nhóm."""
    return tuple(sorted(sources, key=lambda s: not is_trusted(*s)))
