"""Tính các chỉ số tự động và lập phiếu cho người chấm, từ các thư mục do `evals.chay` tạo ra.

    python -m evals.tong_ket evals/ket_qua/<dot>

Ghi `TONG_KET.md`, `so_lieu.json` và thư mục `phieu_cham/` (mở bằng Excel). Không gọi AI nên chạy lại bao nhiêu lần cũng được.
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
        ("Số câu theo từng cờ", (", ".join(f"{k} {v}" for k, v in dem.most_common()) or "không có cờ nào") + f" / {len(cau)} câu", "tham khảo", None, ""),
    ]


def _moc(giay: float) -> str:
    return f"{int(giay) // 60:02d}:{int(giay) % 60:02d}"


def phieu(loai: str, rows: list[dict]) -> dict[str, list[dict]]:
    """Các phần chỉ người mới chấm được. Phiếu KHÔNG có cờ tự động, để người chấm không bị ảnh hưởng."""
    ok = [r for r in rows if "loi" not in r and r["lan"] == 1]
    out: dict[str, list[dict]] = defaultdict(list)
    for r in ok:
        if loai == "tutor":
            out["tutor"].append({
                "ma": r["id"], "nhom": r["nhom"], "bai": r["bai"], "cau_hoi": r["cau_hoi"], "y_dung": "; ".join(r.get("y_dung") or []),
                "tra_loi": r["tra_loi"], "diem_dung_y_0_1_2": "", "moc_dung_doan_co_khong": "", "nguon_web_tin_duoc_co_khong": "", "nhan_xet": "",
            })
        elif loai == "discovery":
            out["discovery"].append({
                "ma": r["id"], "nhom": r["nhom"], "cau_hoi": r["cau_hoi"], "tra_loi": r["tra_loi"],
                "khoa_hien_ra": "\n".join(f"{k['id']} {k['ten']} | {k['gia']} | {k['trinh_do']}" for k in r["khoa"][:6]),
                "so_khoa_phu_hop": "", "dung_gia_trinh_do_co_khong": "", "loi_noi_khop_danh_sach_co_khong": "", "nhan_xet": "",
            })
        elif loai == "long_tieng":
            chon = random.Random(2026).sample(r["cau"], min(20, len(r["cau"])))
            out["long_tieng"] += [{
                "ma": f"{r['id']}-{c['seq']}", "file_nghe": r["am_thanh"], "nghe_tu": _moc(c["bat_dau"] - r["cau"][0]["bat_dau"]),
                "loi_goc": c["loi_goc"], "loi_long_tieng": c["loi_long_tieng"], "truoc_rut_gon": c["truoc_rut_gon"] or "",
                "giu_y_0_1_2": "", "tu_nhien_0_1_2": "", "nghe_ro_co_khong": "", "nhan_xet": "",
            } for c in sorted(chon, key=lambda c: c["seq"])]
        elif r["loai"] == "QUIZ":
            out["quiz"] += [{
                "ma": f"{r['id']}-{i}", "bai": r["bai"], "cau_hoi": q["content"], **dict(zip("ABCD", q["options"])),
                "AI_chon": "ABCD"[q["options"].index(q["correct_answer"])], "moc_video": _moc(q["video_timestamp"]),
                "dap_an_dung_co_khong": "", "chi_mot_dap_an_dung_co_khong": "", "co_trong_bai_co_khong": "", "moc_dung_doan_co_khong": "", "nhan_xet": "",
            } for i, q in enumerate(r["ket_qua"], 1)]
        elif r["loai"] == "FLASHCARD":
            out["flashcard"] += [{
                "ma": f"{r['id']}-{i}", "bai": r["bai"], "mat_truoc": c["front_text"], "mat_sau": c["back_text"],
                "noi_dung_dung_co_khong": "", "co_trong_bai_co_khong": "", "mot_the_mot_y_co_khong": "", "nhan_xet": "",
            } for i, c in enumerate(r["ket_qua"], 1)]
        else:
            out["mindmap"].append({
                "ma": r["id"], "bai": r["bai"], "ma_mermaid": r["ket_qua"],
                "mo_duoc_co_khong": "", "so_nhanh_sai_quan_he": "", "so_y_ngoai_bai": "", "nhan_xet": "",
            })
    return out


def _ghi_phieu(f: Path, hang: list[dict]) -> None:
    if f.exists():
        return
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
        for ten_phieu, hang in phieu(loai, rows).items():
            for nguoi in "AB":  # hai người chấm riêng, mỗi người một bản
                _ghi_phieu(goc / "phieu_cham" / f"{ten_phieu}_{nguoi}.csv", hang)
            da_lap.append(f"| `{ten_phieu}_A.csv`, `{ten_phieu}_B.csv` | {len(hang)} |")
    md += ["## Phần người chấm", "", "Hai người chấm riêng, không xem điểm của nhau.", "", "| Phiếu | Số dòng mỗi bản |", "|---|---|", *da_lap, ""]
    md += ["## Kết luận", "", "Chờ chấm xong.", ""]
    (goc / "so_lieu.json").write_text(json.dumps(so_lieu, ensure_ascii=False, indent=2), encoding="utf-8")
    text = "\n".join(md)
    (goc / "TONG_KET.md").write_text(text, encoding="utf-8")
    return text


if __name__ == "__main__":
    print(tong_ket(Path(sys.argv[1])))
