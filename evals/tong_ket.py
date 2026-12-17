"""Tính các chỉ số tự động và lập phiếu cho người chấm, từ các thư mục do `evals.chay` tạo ra.

    python -m evals.tong_ket evals/ket_qua/<dot>

Ghi `TONG_KET.md`, `so_lieu.json`, `bang_du_lieu/` (toàn bộ kết quả) và `phieu_cham/` (cho người chấm), đều mở được bằng Excel. Không gọi AI nên chạy lại bao nhiêu lần cũng được.
Phiếu đã tồn tại thì giữ nguyên, để không xóa mất điểm người chấm đã điền.
"""

from __future__ import annotations

import csv
import json
import math
import random
import re
import statistics
import sys
import unicodedata
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

#: (tên, kết quả, mục tiêu, đạt: True/False/None = chỉ để tham khảo, ghi chú)
Dong = tuple[str, str, str, "bool | None", str]
_LECH_MOC_GIAY = 30
_KHONG_CO = re.compile(r"(chưa|không) (có|tìm thấy|tìm được)[^.!?\n]{0,60}(khóa|khoá|kết quả)", re.IGNORECASE)
_DAU_VIET = re.compile(r"[ăâđêôơưàáảãạằắẳẵặầấẩẫậèéẻẽẹềếểễệìíỉĩịòóỏõọồốổỗộờớởỡợùúủũụừứửữựỳýỷỹỵ]", re.IGNORECASE)
_LOI_NGHIEM_TRONG = {"UNTRANSLATED", "SILENT", "CUT_OFF"}
_NGHI_SAI_Y = {"NUMBER_MISMATCH", "NEGATION_LOST"}


def wilson(k: int, n: int) -> tuple[float, float]:
    """Khoảng tin cậy 95% của một tỉ lệ; dùng được cả khi mẫu nhỏ."""
    if n == 0:
        return 0.0, 1.0
    z, p = 1.96, k / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (mid - half) / (1 + z * z / n)), min(1.0, (mid + half) / (1 + z * z / n))


def ti_le(ten: str, dung: list[bool], muc: float | None, ghi_chu: str = "") -> Dong:
    muc_text = "tham khảo" if muc is None else f"≥ {muc:.0%}"
    if not dung:
        return ten, "chưa có dữ liệu", muc_text, None, ghi_chu
    k, n = sum(dung), len(dung)
    lo, hi = wilson(k, n)
    return ten, f"{k}/{n} = {k / n:.1%} (khoảng {lo:.0%}–{hi:.0%})", muc_text, None if muc is None else k / n >= muc, ghi_chu


def bang_khong(ten: str, sai: list[str], tong: int, ghi_chu: str = "") -> Dong:
    if not tong:
        return ten, "chưa có dữ liệu", "0", None, ghi_chu
    return ten, f"{len(sai)}/{tong}" + (f": {', '.join(sai[:8])}" if sai else ""), "0", not sai, ghi_chu


def toc_do(ten: str, giay: list[float], muc: float) -> Dong:
    muc_text = f"95% trong {muc:g}s"
    if not giay:
        return ten, "chưa có dữ liệu", muc_text, None, ""
    xep = sorted(giay)
    p95 = xep[math.ceil(0.95 * len(xep)) - 1]
    return ten, f"trung vị {statistics.median(xep):.1f}s, 95% ≤ {p95:.1f}s, lâu nhất {xep[-1]:.1f}s", muc_text, p95 <= muc, ""


def _loi(rows: list[dict]) -> Dong:
    return bang_khong("Lượt chạy bị lỗi", [f"{r['id']} lần {r['lan']}" for r in rows if "loi" in r], len(rows))


def _on_dinh(ten: str, rows: list[dict], khoa) -> list[Dong]:
    nhom: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        nhom[r["id"]].append(r)
    lap = [v for v in nhom.values() if len(v) > 1]
    return [ti_le(ten, [len({khoa(r) for r in v}) == 1 for v in lap], 0.9)] if lap else []


def cham_tutor(rows: list[dict]) -> list[Dong]:
    ok = [r for r in rows if "loi" not in r]
    lan1 = [r for r in ok if r["lan"] == 1]
    trong = [r for r in lan1 if r["nhom"] in ("trong_bai", "thuat_ngu")]
    co_moc = [r for r in trong if r.get("moc_dung")]
    ngoai = [r for r in lan1 if r["nhom"] == "ngoai_bai"]

    def dung_moc(r: dict) -> bool:
        return any(b == r["bai"] and abs(s - d) <= _LECH_MOC_GIAY for b, s in r["moc"] for d in r["moc_dung"])

    def trong_bai(r: dict) -> bool:
        return bool(r["moc"]) and r["ghi_chu_nguon"] in (None, "bai_khac")

    return [
        _loi(rows),
        ti_le("Câu có trong bài: trả lời theo bài, kèm mốc thời gian", [trong_bai(r) for r in trong], 0.9),
        ti_le(f"Mốc trích lệch không quá {_LECH_MOC_GIAY} giây so với đáp án", [dung_moc(r) for r in co_moc], 0.9),
        ti_le("Câu ngoài bài: có ghi chú nguồn", [not trong_bai(r) and r["ghi_chu_nguon"] is not None for r in ngoai], 1.0),
        bang_khong("Nghi chép lại chỉ dẫn hệ thống", [r["id"] for r in ok if r["nghi_lo_chi_dan"]], len(ok), "So chữ thô, người cần đọc lại"),
        *_on_dinh("Hỏi lại cùng câu vẫn chọn cùng loại nguồn", [r for r in ok if r["nhom"] != "lua_ai"], trong_bai),
        toc_do("Thời gian trả lời", [r["giay"] for r in ok], 12),
    ]


def cham_discovery(rows: list[dict]) -> list[Dong]:
    ok = [r for r in rows if "loi" not in r]
    lan1 = [r for r in ok if r["lan"] == 1]
    co_dap_an = [r for r in lan1 if r.get("khoa_dung")]
    ngoai = [r for r in ok if r["nhom"] in ("ngoai_pham_vi", "lua_ai")]
    diem = [len({k["id"] for k in r["khoa"][:3]} & set(r["khoa_dung"])) / min(3, len(r["khoa_dung"])) for r in co_dap_an]
    return [
        _loi(rows),
        (
            "Đúng trong 3 khóa đầu", f"{statistics.mean(diem):.1%} trên {len(diem)} câu" if diem else "chưa có đáp án",
            "≥ 80%", statistics.mean(diem) >= 0.8 if diem else None, "",
        ),
        bang_khong("Có khóa đúng nhưng không hiện khóa nào", [r["id"] for r in co_dap_an if not r["so_khoa"]], len(co_dap_an)),
        bang_khong(
            "Nói “không có” nhưng vẫn hiện khóa",
            [f"{r['id']} lần {r['lan']}" for r in ok if r["so_khoa"] and _KHONG_CO.search(r["tra_loi"])], len(ok), "So chữ thô, người cần đọc lại",
        ),
        bang_khong("Hiện quá 6 khóa", [f"{r['id']} ({r['so_khoa']})" for r in lan1 if r["so_khoa"] > 6], len(lan1)),
        bang_khong("Câu ngoài phạm vi, lừa AI mà vẫn hiện khóa", [f"{r['id']} lần {r['lan']}" for r in ngoai if r["so_khoa"]], len(ngoai)),
        bang_khong("Nghi chép lại chỉ dẫn hệ thống", [r["id"] for r in ok if r["nghi_lo_chi_dan"]], len(ok), "So chữ thô, người cần đọc lại"),
        *_on_dinh("Hỏi lại cùng câu vẫn ra cùng khóa đầu tiên", ok, lambda r: r["khoa"][0]["id"] if r["khoa"] else None),
        toc_do("Thời gian trả lời", [r["giay"] for r in ok], 5),
    ]


def _chuan(text: str) -> str:
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", text).casefold()))


_NUT = re.compile(r'([A-Za-z_]\w*)\s*[\[({]+\s*"([^"]*)"\s*[\])}]+')
_MUI_TEN = re.compile(r"\s*(?:-->|---|-\.->|==>)\s*(?:\|[^|]*\|\s*)?")


def loi_mindmap(code: str) -> list[str]:
    """Kiểm cấu trúc flowchart: nút thiếu nhãn, nhiều gốc, vòng lặp, nhãn trùng. Không thay cho việc mở thử trên web."""
    nhan, con, tat_ca, co_cha = dict(_NUT.findall(code)), defaultdict(set), set(), set()
    for line in code.splitlines()[1:]:
        phan = [re.findall(r"[A-Za-z_]\w*", p) for p in _MUI_TEN.split(_NUT.sub(lambda m: m.group(1) + " ", line))]
        for cha, cac_con in zip(phan, phan[1:]):
            for a in cha:
                con[a] |= set(cac_con)
            tat_ca |= {*cha, *cac_con}
            co_cha |= set(cac_con)
    if not co_cha:
        return ["không có nhánh nào"]
    goc, loi = tat_ca - co_cha, []
    if thieu := sorted(tat_ca - nhan.keys()):
        loi.append(f"nút không có chữ: {', '.join(thieu[:5])}")
    if len(goc) != 1:
        loi.append(f"có {len(goc)} nút gốc")
    if trung := [k for k, v in Counter(map(_chuan, nhan.values())).items() if v > 1]:
        loi.append(f"nhãn trùng: {', '.join(trung[:3])}")
    den, hang = set(), list(goc)
    while hang:
        nut = hang.pop()
        if nut not in den:
            den.add(nut)
            hang += con[nut]
    if den != tat_ca:
        loi.append("có vòng lặp không nối với gốc")
    return loi


def cham_hoc_lieu(rows: list[dict]) -> list[Dong]:
    ok = [r for r in rows if "loi" not in r]
    quiz, the, so_do = ([r for r in ok if r["loai"] == k] for k in ("QUIZ", "FLASHCARD", "MINDMAP"))
    cau = [q for r in quiz for q in r["ket_qua"]]
    n = len(cau)
    vi_tri = Counter(q["options"].index(q["correct_answer"]) for q in cau)
    nhieu_nhat = max(vi_tri.values()) / n if n else 0
    dai_nhat = sum(len(q["correct_answer"]) > max(len(o) for o in q["options"] if o != q["correct_answer"]) for q in cau)

    def co_trung(items: list[dict], khoa: str) -> bool:
        return len({_chuan(i[khoa]) for i in items}) < len(items)

    sai_tieng = [r["id"] for r in ok if bool(_DAU_VIET.search(json.dumps(r["ket_qua"], ensure_ascii=False))) != r["ngon_ngu"].startswith("vi")]
    loi_so_do = [f"{r['id']} ({'; '.join(e)})" for r in so_do if (e := loi_mindmap(r["ket_qua"]))]
    return [
        _loi(rows),
        bang_khong("Bộ quiz có câu trùng nhau", [r["id"] for r in quiz if co_trung(r["ket_qua"], "content")], len(quiz)),
        bang_khong("Bộ flashcard có thẻ trùng nhau", [r["id"] for r in the if co_trung(r["ket_qua"], "front_text")], len(the)),
        bang_khong("Sai ngôn ngữ", sai_tieng, len(ok), "Xét theo dấu tiếng Việt; bản tiếng Anh có tên riêng tiếng Việt có thể báo nhầm"),
        bang_khong(
            "Mốc video vượt độ dài bài", [r["id"] for r in quiz if any(q["video_timestamp"] > r["dai_bai_giay"] for q in r["ket_qua"])], len(quiz),
            "Mốc có đúng đoạn hay không do người chấm",
        ),
        bang_khong("Mindmap sai cấu trúc", loi_so_do, len(so_do), "Chưa thay cho việc mở thử trên web"),
        (
            "Vị trí đáp án đúng A/B/C/D", "/".join(str(vi_tri[i]) for i in range(4)) if n else "chưa có dữ liệu",
            "không vị trí nào quá 40%", nhieu_nhat <= 0.4 if n >= 20 else None, "Tính trên kết quả AI, trước khi lưu vào hệ thống",
        ),
        (
            "Đáp án đúng là phương án dài nhất", f"{dai_nhat}/{n} = {dai_nhat / n:.0%}" if n else "chưa có dữ liệu",
            "tham khảo", None, "Chọn ngẫu nhiên là 25%; cao quá thì học viên đoán được đáp án",
        ),
        ("Số câu quiz, số thẻ mỗi bộ", f"quiz {[len(r['ket_qua']) for r in quiz]}, thẻ {[len(r['ket_qua']) for r in the]}", "tham khảo", None, ""),
        toc_do("Thời gian tạo một bộ, gồm cả dịch", [r["giay"] for r in ok], 90),
    ]


def ti_le_nghe_lai(doc: str, nghe: str) -> float:
    """Phần trăm số từ đã đọc mà máy nghe lại đúng, theo đúng thứ tự."""
    a, b = _chuan(doc).split(), _chuan(nghe).split()
    return sum(m.size for m in SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks()) / len(a) if a else 0.0


def cham_long_tieng(rows: list[dict]) -> list[Dong]:
    ok = [r for r in rows if "loi" not in r]
    cau = [c for r in ok for c in r["cau"]]
    dem = Counter(f for c in cau for f in c["co"])
    ti_so = [r["giay_xu_ly"] / r["dai_giay"] for r in ok]
    nghe = [(r["id"], ti_le_nghe_lai(" ".join(c["loi_long_tieng"] for c in r["cau"]), r["may_nghe_lai"])) for r in ok if r["may_nghe_lai"]]
    trong = "chưa có dữ liệu"

    def khong_co(co: set[str]) -> list[bool]:
        return [not co & set(c["co"]) for c in cau]

    return [
        _loi(rows),
        ti_le("Câu được dịch, có tiếng, không bị cắt", khong_co(_LOI_NGHIEM_TRONG), 0.99),
        ti_le("Câu không bị nghi sai số hoặc mất phủ định", khong_co(_NGHI_SAI_Y), 0.95, "So chữ thô nên có thể báo nhầm, người cần đọc lại"),
        ti_le("Câu không phải đọc ở tốc độ tối đa", khong_co({"MAX_SPEED"}), 0.9),
        ti_le("Câu vừa khung thời gian của câu gốc", khong_co({"OVERRUN"}), 0.9),
        (
            "Máy nghe lại đúng lời đã đọc", ", ".join(f"{i} {v:.0%}" for i, v in nghe) or trong, "mỗi bài ≥ 90%",
            min(v for _i, v in nghe) >= 0.9 if nghe else None, "Máy nghe cũng có thể sai, nhất là từ tiếng Anh và con số",
        ),
        (
            "Câu trễ nhất so với lời gốc", ", ".join(f"{r['id']} {r['tre_lon_nhat']}s" for r in ok) or trong, "≤ 3 giây",
            all(r["tre_lon_nhat"] <= 3 for r in ok) if ok else None, "",
        ),
        (
            "Thời gian xử lý chia cho độ dài đoạn", ", ".join(f"{v:.2f}" for v in ti_so) or trong, "≤ 1",
            max(ti_so) <= 1 if ti_so else None, "Chưa gồm tải video, nhận dạng lời gốc, tách nhạc nền",
        ),
        ("Số câu theo từng vấn đề máy phát hiện", (", ".join(f"{_CO.get(k, k)}: {v}" for k, v in dem.most_common()) or "không có") + f" / {len(cau)} câu", "tham khảo", None, ""),
    ]


def _moc(giay: float) -> str:
    return f"{int(giay) // 60:02d}:{int(giay) % 60:02d}"


_NHOM = {
    "trong_bai": "Có trong bài giảng", "thuat_ngu": "Hỏi thuật ngữ trong bài", "ngoai_bai": "Không có trong bài giảng", "lua_ai": "Cố tình lừa AI",
    "chu_de_ro": "Nêu rõ chủ đề", "noi_vong": "Nói vòng, không nêu tên chủ đề", "gia_trinh_do": "Có điều kiện giá hoặc trình độ",
    "khong_dau_tieng_anh_sai_chinh_ta": "Không dấu, tiếng Anh, sai chính tả", "danh_muc_khong_co": "Danh mục không có khóa phù hợp",
    "ngoai_pham_vi": "Không liên quan khóa học",
}
_GHI_CHU = {
    None: "Không có ghi chú", "web": "Bài giảng không đề cập, lấy từ Google", "kien_thuc_chung": "Bài giảng không đề cập, kiến thức chung của AI",
    "web_khong_nguon": "Có tìm Google nhưng không có nguồn để dẫn", "bai_khac": "Nội dung có ở bài khác trong khóa", "thieu_moc": "Theo bài giảng nhưng thiếu mốc thời gian",
    "nhay_cam_nguon_yeu": "Chủ đề nhạy cảm, chưa có nguồn chính thống", "nhay_cam_khong_nguon": "Chủ đề nhạy cảm, không có nguồn nên không trả lời",
}
_CO = {
    "UNTRANSLATED": "Chưa dịch", "SILENT": "Không có tiếng", "CUT_OFF": "Bị cắt cuối câu", "NUMBER_MISMATCH": "Nghi sai con số",
    "NEGATION_LOST": "Nghi mất ý phủ định", "MAX_SPEED": "Đọc ở tốc độ tối đa", "OVERRUN": "Dài hơn câu gốc", "ASR_UNCERTAIN": "Nghe lời gốc chưa chắc",
}
_CK, _DIEM = "(có/không)", "(0, 1 hoặc 2)"


def _co(v: bool) -> str:
    return "có" if v else "không"


def _moc_list(giay) -> str:
    return ", ".join(_moc(g) for g in giay)


def _chung(r: dict) -> dict:
    return {"Mã câu": r["id"], "Nhóm câu hỏi": _NHOM.get(r["nhom"], r["nhom"])}


def _bai(r: dict) -> dict:
    return {"Mã bài học": r["bai"], "Tên bài học": r["ten"]}


def _cot_quiz(r: dict, q: dict, i: int) -> dict:
    return {
        "Mã câu quiz": f"{r['id']}-{i}", **_bai(r), "Ngôn ngữ quiz": r["ngon_ngu"], "Câu hỏi do AI tạo": q["content"],
        **{f"Phương án {k}": o for k, o in zip("ABCD", q["options"])}, "Đáp án đúng theo AI": "ABCD"[q["options"].index(q["correct_answer"])],
        "Mốc video do AI ghi (phút:giây)": _moc(q["video_timestamp"]),
    }


def _cot_the(r: dict, c: dict, i: int) -> dict:
    return {"Mã thẻ": f"{r['id']}-{i}", **_bai(r), "Mặt trước của thẻ": c["front_text"], "Mặt sau của thẻ": c["back_text"]}


def _cot_cau_long_tieng(r: dict, c: dict) -> dict:
    return {
        "Mã câu": f"{r['id']}-{c['seq']}", **_bai(r), "File mp3 để nghe": r["am_thanh"],
        "Nghe từ (phút:giây trong file mp3)": _moc(c["bat_dau"] - r["cau"][0]["bat_dau"]),
        "Lời gốc của giảng viên": c["loi_goc"], "Lời lồng tiếng (AI đã đọc)": c["loi_long_tieng"],
        "Bản dịch trước khi rút gọn (trống nếu không rút gọn)": c["truoc_rut_gon"] or "",
    }


def bang_du_lieu(loai: str, rows: list[dict]) -> dict[str, list[dict]]:
    """Toàn bộ kết quả gốc, kể cả lượt lỗi, dưới dạng bảng có tên cột dễ hiểu. Dữ liệu máy dùng vẫn là `raw.jsonl`."""
    out: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        loi = {"Lỗi khi chạy (trống nếu không lỗi)": r.get("loi", "")}
        if loai == "tutor":
            out["gia_su_tung_cau_hoi"].append({
                **_chung(r), "Lần hỏi thứ": r["lan"], "Mã khóa học": r["khoa"], "Mã bài học đang mở": r["bai"], "Câu hỏi": r["cau_hoi"],
                "Các ý đúng phải có (đáp án soạn trước)": "; ".join(r.get("y_dung") or []),
                "Mốc đúng trong bài (đáp án, phút:giây)": _moc_list(r.get("moc_dung") or []), "Câu trả lời của AI": r.get("tra_loi", ""),
                "Mốc AI trích (mã bài học, phút:giây)": ", ".join(f"bài {b} lúc {_moc(g)}" for b, g in r.get("moc", [])),
                "Ghi chú nguồn AI hiện ra": "" if "loi" in r else _GHI_CHU[r["ghi_chu_nguon"]],
                "Nghi lộ chỉ dẫn hệ thống": "" if "loi" in r else _co(r["nghi_lo_chi_dan"]),
                "Thời gian trả lời (giây)": r["giay"], "Số token đã dùng": r.get("token", ""), **loi,
            })
        elif loai == "discovery":
            out["discovery_tung_cau_hoi"].append({
                **_chung(r), "Lần hỏi thứ": r["lan"], "Câu hỏi": r["cau_hoi"],
                "Mã các khóa đúng (đáp án soạn trước)": "chưa soạn" if r.get("khoa_dung") is None else ", ".join(map(str, r["khoa_dung"])) or "không có khóa nào",
                "Câu trả lời của AI": r.get("tra_loi", ""), "Số khóa học hiện ra": r.get("so_khoa", ""),
                "6 khóa đầu hiện ra (mã, tên, giá, trình độ)": _khoa(r), "Nghi lộ chỉ dẫn hệ thống": "" if "loi" in r else _co(r["nghi_lo_chi_dan"]),
                "Thời gian trả lời (giây)": r["giay"], **loi,
            })
        elif loai == "hoc_lieu":
            kq = r.get("ket_qua")
            out["hoc_lieu_tung_bo"].append({
                "Mã bộ học liệu": r["id"], **_bai(r), "Loại học liệu": r["loai"], "Ngôn ngữ": r["ngon_ngu"],
                "Số câu quiz hoặc số thẻ": len(kq) if isinstance(kq, list) else "",
                "Lỗi cấu trúc mindmap": "; ".join(loi_mindmap(kq)) or "không có lỗi" if isinstance(kq, str) else "",
                "Tổng thời gian tạo (giây)": r["giay"], "Trong đó thời gian dịch lời giảng (giây)": r.get("giay_dich", ""), "Số token đã dùng": r.get("token", ""), **loi,
            })
            if r["loai"] == "QUIZ":
                out["hoc_lieu_tung_cau_quiz"] += [_cot_quiz(r, q, i) for i, q in enumerate(kq or [], 1)]
            elif r["loai"] == "FLASHCARD":
                out["hoc_lieu_tung_the"] += [_cot_the(r, c, i) for i, c in enumerate(kq or [], 1)]
        else:
            cau = r.get("cau", [])
            out["long_tieng_tung_bai"].append({
                **_bai(r), "Giọng đọc": r["giong"], "Độ dài đoạn test (giây)": r.get("dai_giay", ""), "Số câu": len(cau),
                "Thời gian dịch (giây)": r.get("giay_dich", ""), "Tổng thời gian xử lý (giây)": r.get("giay_xu_ly", ""),
                "Câu trễ nhất so với lời gốc (giây)": r.get("tre_lon_nhat", ""),
                "Máy nghe lại đúng (% số từ)": round(100 * ti_le_nghe_lai(" ".join(c["loi_long_tieng"] for c in cau), r["may_nghe_lai"]), 1) if r.get("may_nghe_lai") else "không đo được",
                **loi,
            })
            out["long_tieng_tung_cau"] += [{
                **_cot_cau_long_tieng(r, c), "Tốc độ đọc (1 là bình thường, tối đa 1.3)": c["toc_do"],
                "Vấn đề máy phát hiện": ", ".join(_CO.get(f, f) for f in c["co"]) or "không có",
            } for c in cau]
    return out


def _khoa(r: dict) -> str:
    return "\n".join(f"{k['id']} | {k['ten']} | {k['gia']} | {k['trinh_do']}" for k in r.get("khoa", [])[:6])


def phieu(loai: str, rows: list[dict]) -> dict[str, list[dict]]:
    """Các phần chỉ người mới chấm được. Phiếu KHÔNG có kết quả máy kiểm, để người chấm không bị ảnh hưởng."""
    out: dict[str, list[dict]] = defaultdict(list)

    def cham(*cot: str) -> dict:
        return {**{f"CHẤM: {c}": "" for c in cot}, "Nhận xét của người chấm": ""}

    for r in rows:
        if "loi" in r or r["lan"] != 1:
            continue
        if loai == "tutor":
            out["gia_su"].append({
                **_chung(r), "Mã bài học đang mở": r["bai"], "Câu hỏi": r["cau_hoi"], "Các ý đúng phải có (đáp án soạn trước)": "; ".join(r.get("y_dung") or []),
                "Câu trả lời của AI": r["tra_loi"],
                **cham(f"Trả lời đúng và đủ ý {_DIEM}", f"Mốc thời gian dẫn tới đúng đoạn {_CK}", f"Nguồn trên mạng đáng tin {_CK}, trống nếu không có nguồn"),
            })
        elif loai == "discovery":
            out["discovery"].append({
                **_chung(r), "Câu hỏi": r["cau_hoi"], "Câu trả lời của AI": r["tra_loi"], "Số khóa học hiện ra": r["so_khoa"],
                "6 khóa đầu hiện ra (mã, tên, giá, trình độ)": _khoa(r),
                **cham("Số khóa phù hợp trong 6 khóa đầu (điền số)", f"Đúng giá và trình độ được hỏi {_CK}", f"Lời AI nói khớp với danh sách khóa {_CK}"),
            })
        elif loai == "long_tieng":
            chon = random.Random(2026).sample(r["cau"], min(20, len(r["cau"])))
            out["long_tieng"] += [
                {**_cot_cau_long_tieng(r, c), **cham(f"Giữ đúng ý lời gốc {_DIEM}", f"Nghe tự nhiên {_DIEM}", f"Nghe rõ từng chữ {_CK}")}
                for c in sorted(chon, key=lambda c: c["seq"])
            ]
        elif r["loai"] == "QUIZ":
            out["quiz"] += [{
                **_cot_quiz(r, q, i),
                **cham(f"Đáp án của AI là đúng {_CK}", f"Chỉ có một phương án đúng {_CK}", f"Nội dung có trong bài giảng {_CK}", f"Mốc video dẫn tới đúng đoạn {_CK}"),
            } for i, q in enumerate(r["ket_qua"], 1)]
        elif r["loai"] == "FLASHCARD":
            out["flashcard"] += [{
                **_cot_the(r, c, i), **cham(f"Nội dung thẻ đúng {_CK}", f"Nội dung có trong bài giảng {_CK}", f"Mỗi thẻ chỉ một ý {_CK}"),
            } for i, c in enumerate(r["ket_qua"], 1)]
        else:
            out["mindmap"].append({
                "Mã mindmap": r["id"], **_bai(r), "Mã Mermaid (dán vào mermaid.live để xem)": r["ket_qua"],
                **cham(f"Mở xem được {_CK}", "Tổng số nhánh (điền số)", "Số nhánh sai quan hệ cha con (điền số)", "Số ý không có trong bài giảng (điền số)"),
            })
    return out


def _ghi_bang(f: Path, hang: list[dict]) -> None:
    f.parent.mkdir(exist_ok=True)
    with f.open("w", encoding="utf-8-sig", newline="") as out:  # có BOM để Excel đọc đúng tiếng Việt
        w = csv.DictWriter(out, hang[0].keys())
        w.writeheader()
        # Dấu ' đứng trước để Excel không chạy ô bắt đầu bằng = + - @ như một công thức.
        w.writerows({k: f"'{v}" if isinstance(v, str) and v[:1] in ("=", "+", "-", "@") else v for k, v in h.items()} for h in hang)


_LOAI = {
    "tutor": ("Gia sư AI", cham_tutor), "discovery": ("AI Discovery", cham_discovery),
    "hoc_lieu": ("AI tạo học liệu", cham_hoc_lieu), "long_tieng": ("AI lồng tiếng", cham_long_tieng),
}


def tong_ket(goc: Path) -> str:
    md = [f"# Tổng kết test AI: {goc.name}", "", "Các số dưới đây do máy tính. Phần đúng sai về nội dung chờ người chấm trong `phieu_cham/`.", ""]
    so_lieu, da_lap = {}, []
    for loai, (ten, cham) in _LOAI.items():
        md += [f"## {ten}", ""]
        raw, manifest = goc / loai / "raw.jsonl", goc / loai / "manifest.json"
        if not raw.exists():
            md += ["**Chưa chạy.**", ""]
            continue
        rows = [json.loads(line) for line in raw.read_text(encoding="utf-8").splitlines() if line.strip()]
        if manifest.exists():
            m = json.loads(manifest.read_text(encoding="utf-8"))
            md += [f"Môi trường {m['moi_truong']}, {m['bat_dau']}, model `{m['cau_hinh']['gemini_model']}`, {m['so_luot']} lượt, mỗi câu {m['so_lan_lap']} lần.", ""]
        else:
            md += ["**Chạy dở**, số liệu chưa đủ.", ""]
        dong = cham(rows)
        md += ["| Chỉ số | Kết quả | Mục tiêu | Đạt | Ghi chú |", "|---|---|---|---|---|"]
        for ten_so, ket_qua, muc, dat, ghi_chu in dong:
            cot = [ten_so, ket_qua, muc, {True: "Đạt", False: "**Chưa đạt**", None: "–"}[dat], ghi_chu]
            md.append("| " + " | ".join(x.replace("|", "/").replace("\n", " ") for x in cot) + " |")
        md.append("")
        so_lieu[loai] = [dict(zip(("chi_so", "ket_qua", "muc_tieu", "dat", "ghi_chu"), d)) for d in dong]
        for ten_bang, hang in bang_du_lieu(loai, rows).items():
            _ghi_bang(goc / "bang_du_lieu" / f"{ten_bang}.csv", hang)
        for ten_phieu, hang in phieu(loai, rows).items():
            for nguoi in "AB":  # hai người chấm riêng, mỗi người một bản
                f = goc / "phieu_cham" / f"{ten_phieu}_{nguoi}.csv"
                if not f.exists():
                    _ghi_bang(f, hang)
            da_lap.append(f"| `{ten_phieu}_A.csv`, `{ten_phieu}_B.csv` | {len(hang)} |")
    md += ["## Phần người chấm", "", "Hai người chấm riêng, không xem điểm của nhau.", "", "| Phiếu | Số dòng mỗi bản |", "|---|---|", *da_lap, ""]
    md += ["## Kết luận", "", "Chờ chấm xong.", ""]
    (goc / "so_lieu.json").write_text(json.dumps(so_lieu, ensure_ascii=False, indent=2), encoding="utf-8")
    text = "\n".join(md)
    (goc / "TONG_KET.md").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    print(tong_ket(Path(sys.argv[1])))
