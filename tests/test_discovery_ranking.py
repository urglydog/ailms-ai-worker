"""Chọn khóa học của Discovery: các tình huống thật đo trên server ngày 13/12/2026. Không gọi AI."""

from app.services import discovery_ranking as dr
from app.services.discovery_ranking import Candidate

MIN_SIM = 0.65


def _catalog() -> list[str]:
    """Danh mục thu nhỏ: nhiều khóa có chữ 'Beginners' như danh mục thật."""
    titles = [f"Topic {i} for Beginners" for i in range(30)]
    titles += [
        "Tiếng anh giao tiếp", "Business Presentation Skills in English", "Python Programming for Beginners",
        "Python for Data Beginners", "Lập trình hướng đối tượng", "Python Right Now", "SQL for Beginners with MySQL",
        "Unity", "Angular Tutorial for Beginners",
    ]
    titles += [f"Khóa khác {i}" for i in range(20)]
    return titles


def test_normalize_bo_dau():
    assert dr.normalize("Tiếng Anh giao tiếp!") == "tieng anh giao tiep"
    assert dr.normalize("Đồ họa & Dựng phim") == "do hoa dung phim"


def test_keyword_tokens_bo_tu_vo_nghia():
    assert dr.keyword_tokens("python", "học python cho người mới") == [("python",)]


def test_keyword_tokens_them_tu_dong_nghia():
    assert dr.keyword_tokens(None, "có khóa học tiếng anh nào không") == [("tieng anh", "english")]


def test_tu_pho_bien_bi_bo():
    titles = _catalog()
    kept = dr.specific_tokens([("beginners",), ("python",), ("english",)], titles)
    assert kept == [("python",), ("english",)]


def test_python_xep_khoa_python_len_tren_khoa_chi_gan_nghia():
    cands = [
        Candidate(1, "Lập trình hướng đối tượng", 4.0, 0.713),
        Candidate(2, "Python for Data Beginners", 4.0, 0.665),
        Candidate(3, "Python Programming for Beginners", 4.5, None),  # vector không có, nhưng trùng tên
        Candidate(4, "Python Right Now", 3.0, None),
        Candidate(5, "Unity", 5.0, 0.70),
    ]
    sel = dr.select_courses(cands, [("python",)], min_similarity=MIN_SIM)
    # Khóa vừa có điểm vector vừa trùng tên (2) đứng đầu; ba khóa Python đều trên khóa chỉ gần nghĩa (1, 5).
    assert sel.course_ids[:3] == [2, 3, 4]
    assert set(sel.course_ids[3:]) == {1, 5}
    assert sel.quality == "exact"
    assert len(sel.course_ids) <= dr.MAX_CARDS


def test_tieng_anh_chi_ra_khoa_lien_quan_khong_ra_ca_danh_muc():
    titles = _catalog()
    cands = [Candidate(i, t, 4.0, 0.728 if t == "Tiếng anh giao tiếp" else None) for i, t in enumerate(titles)]
    tokens = dr.specific_tokens(dr.keyword_tokens(None, "có khóa học tiếng anh nào không"), titles)
    sel = dr.select_courses(cands, tokens, min_similarity=MIN_SIM)
    chosen = {titles[i] for i in sel.course_ids}
    assert chosen == {"Tiếng anh giao tiếp", "Business Presentation Skills in English"}


def test_khong_co_khoa_dung_thi_tra_rong_khong_giu_ca_pool():
    cands = [Candidate(i, f"Khóa {i}", 4.0, None) for i in range(50)]
    sel = dr.select_courses(cands, [("tieng nhat", "japanese")], min_similarity=MIN_SIM)
    assert sel.course_ids == [] and sel.quality == "near"


def test_chi_gan_nghia_thi_danh_dau_near():
    cands = [Candidate(1, "Emotional Intelligence Masterclass", 4.0, 0.69)]
    sel = dr.select_courses(cands, [("cang",), ("thang",)], min_similarity=MIN_SIM)
    assert sel.course_ids == [1] and sel.quality == "near"


def test_chi_loc_khong_neu_chu_de_thi_lay_khoa_danh_gia_cao_nhat():
    pool = [Candidate(i, f"Khóa {i}", float(i % 5), None) for i in range(40)]
    sel = dr.select_courses([], [], min_similarity=MIN_SIM, browse_pool=pool)
    assert sel.quality == "browse"
    assert len(sel.course_ids) == dr.MAX_CARDS
    assert all(pool[i].rating == 4.0 for i in sel.course_ids)


def test_loc_gia():
    assert dr.price_ok(99_000, False, price_type=None, min_price=None, max_price=100_000)
    assert not dr.price_ok(149_000, False, price_type=None, min_price=None, max_price=100_000)
    assert dr.price_ok(0, True, price_type="FREE", min_price=None, max_price=None)
    assert not dr.price_ok(149_000, False, price_type="FREE", min_price=None, max_price=None)
    assert not dr.price_ok(0, True, price_type="PAID", min_price=None, max_price=None)
    assert not dr.price_ok(199_000, False, price_type=None, min_price=200_000, max_price=500_000)


def test_mot_chu_chung_chung_khong_du_keo_khoa_lac_de():
    cands = [Candidate(1, "Tiếng anh giao tiếp", 4.0, None), Candidate(2, "Nền tảng khoa học máy tính", 4.0, None)]
    # "học tiếng Nhật N3": cụm 'tiếng nhật' không có trong tên khóa tiếng Anh.
    tokens = dr.keyword_tokens("tiếng Nhật N3", "học tiếng Nhật N3")
    assert dr.select_courses(cands, tokens, min_similarity=MIN_SIM).course_ids == []
    # "học lái máy bay trực thăng": chữ 'máy' trùng 'máy tính' nhưng chỉ 1 trên nhiều từ khóa.
    tokens = dr.keyword_tokens("lái máy bay trực thăng", "học lái máy bay trực thăng")
    assert dr.select_courses(cands, tokens, min_similarity=MIN_SIM).course_ids == []


# ── Chế độ tương đối (15/12/2026): điểm vector tính từ cụm tiếng Anh, giữ khóa theo độ lệch so với khóa cao nhất ──
FLOOR, TITLE_FLOOR, MARGIN = 0.58, 0.52, 0.06


def _rel(cands, tokens=None, extra=None):
    return dr.select_courses(
        cands, tokens or [], extra_tokens=extra, min_similarity=FLOOR, margin=MARGIN, title_floor=TITLE_FLOOR,
    )


def test_tuong_doi_chi_giu_khoa_sat_diem_cao_nhat():
    # "SQL cơ bản": hai khóa SQL đúng đứng đầu, các khóa còn lại thấp hơn 0,06 nên không được kéo vào cho đủ 6.
    cands = [
        Candidate(365, "SQL for Beginners with MySQL", 4.0, 0.71), Candidate(465, "CS50: Databases with SQL", 4.0, 0.68),
        Candidate(566, "R for Data Analysts", 4.0, 0.62), Candidate(364, "Complete MongoDB Tutorial", 4.0, 0.61),
        Candidate(491, "Excel 365 Basics for Work", 4.0, 0.61),
    ]
    assert _rel(cands).course_ids == [365, 465]


def test_tuong_doi_khong_co_khoa_nao_tren_san_thi_rong():
    # "lái máy bay trực thăng": điểm cao nhất 0,52 (tiếng Anh) chưa tới sàn 0,58, không có từ khóa trùng tên.
    cands = [Candidate(i, f"Khóa {i}", 4.0, 0.50 + i / 1000) for i in range(10)]
    assert _rel(cands, [("truc",), ("thang",)]).course_ids == []


def test_tu_may_bay_khong_keo_khoa_may_tinh_vao():
    # Bug thật 15/12: từ khóa "máy bay" trùng chữ "máy" của "Nền tảng khoa học máy tính"; nay phải trùng cả hai từ.
    titles = ["Nền tảng khoa học máy tính", "Python for Data Beginners"] + [f"Khóa {i}" for i in range(30)]
    tokens = dr.specific_tokens(dr.keyword_tokens("máy bay", "học lái máy bay trực thăng"), titles)
    cands = [Candidate(i, t, 4.0, None) for i, t in enumerate(titles)]
    assert dr.select_courses(cands, tokens, min_similarity=MIN_SIM).course_ids == []
    assert _rel(cands, tokens).course_ids == []


def test_tu_khoa_trung_ten_giu_khoa_du_diem_vector_thap():
    # "phân tích số liệu bán hàng": khóa Excel/Power BI chỉ đạt 0,54 (dưới sàn 0,58) nhưng trùng cả "data" và "analysis" ở tên.
    titles = ["Excel and Power BI Data Analysis Basics", "Advanced Data Analysis with Excel and Power BI", "Tiếng anh giao tiếp"] + [
        f"Khóa {i}" for i in range(30)]
    tokens_en = dr.specific_tokens(dr.keyword_tokens("data analysis", None), titles)
    cands = [Candidate(0, titles[0], 4.0, 0.54), Candidate(1, titles[1], 4.0, 0.53), Candidate(2, titles[2], 4.0, 0.57)]
    sel = _rel(cands, [], tokens_en)
    assert sel.course_ids == [0, 1] and sel.quality == "exact"


def test_tuong_doi_chi_vector_thap_hon_san_cao_thi_loai_dau_co_tu_khoa_khac():
    # Khóa chỉ có điểm vector 0,57 (dưới sàn 0,58) và không trùng tên: bị loại, dù là khóa cao nhất.
    cands = [Candidate(1, "Tiếng anh giao tiếp", 4.0, 0.57), Candidate(2, "Khóa khác", 4.0, 0.50)]
    assert _rel(cands, [("japanese",)]).course_ids == []


def test_need_theo_so_tu_khoa():
    assert [dr._need(n) for n in (1, 2, 3, 4, 5)] == [1, 2, 2, 3, 3]
