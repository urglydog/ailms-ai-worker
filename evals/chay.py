"""Chạy bộ câu hỏi test cho Gia sư AI hoặc Discovery, lưu nguyên câu trả lời kèm điều kiện chạy.

    python -m evals.chay tutor     --cau-hoi evals/tutor/dataset/server.jsonl     --ra /tmp/evals/tutor_truoc
    python -m evals.chay discovery --cau-hoi evals/discovery/dataset/server.jsonl --ra /tmp/evals/discovery_truoc

Chạy TRONG container ai-api (cần Gemini, Supabase và backend). Gọi thẳng hàm trả lời nên không tốn hạn mức của tài khoản và
không tạo cuộc trò chuyện nào; chi phí vẫn được ghi ở bảng ai_usage_logs. Không chấm điểm: việc chấm do người làm.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import statistics
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from app import usage
from app.api import discovery
from app.config import settings
from app.services import tutor_service

_VN = timezone(timedelta(hours=7))
#: Chỉ chép các cấu hình này vào manifest. KHÔNG chép cả `settings` vì có khóa API.
_CONFIG_KEYS = (
    "gemini_model", "gemini_embedding_model", "tutor_thinking_level", "discovery_thinking_level",
    "rag_min_similarity", "rag_top_k", "rag_keyword_top_k", "discovery_min_similarity", "discovery_similarity_top_k",
    "discovery_candidate_pool_size",
)


async def _tutor(row: dict) -> dict:
    with usage.usage_tag("TUTOR_CHAT", course_id=row["khoa"], lesson_id=row["bai"]):
        res = await tutor_service.answer(row["khoa"], row["bai"], row["cau_hoi"])
    return {"tra_loi": res.answer, "moc": res.cited_timestamps, "token": res.token_used}


async def _discovery(row: dict) -> dict:
    res = await discovery.chat(discovery.DiscoveryChatRequest(message=row["cau_hoi"]))
    return {
        "tra_loi": res.reply, "so_khoa": len(res.courses),
        "khoa": [{"id": c.id, "ten": c.title, "gia": c.price_label, "trinh_do": c.level_label} for c in res.courses[:20]],
    }


async def _run(kind: str, rows: list[dict], raw: Path) -> list[dict]:
    ask = {"tutor": _tutor, "discovery": _discovery}[kind]
    results = []
    for i, row in enumerate(rows, 1):  # lần lượt từng câu: đo đúng thời gian một người dùng chờ, không dồn tải lên server
        start = time.monotonic()
        try:
            out = await ask(row)
        except Exception as exc:  # một câu lỗi không được làm mất các câu còn lại
            out = {"loi": type(exc).__name__}
        result = {**row, **out, "giay": round(time.monotonic() - start, 2)}
        results.append(result)
        with raw.open("a", encoding="utf-8") as f:
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
        print(f"[{i}/{len(rows)}] {row['id']} {result['giay']}s {out.get('loi', 'ok')}", flush=True)
    await asyncio.sleep(3)  # chờ các lượt ghi chi phí gửi nốt về backend
    return results


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("loai", choices=["tutor", "discovery"])
    p.add_argument("--cau-hoi", type=Path, required=True)
    p.add_argument("--ra", type=Path, required=True)
    p.add_argument("--moi-truong", default="server")
    p.add_argument("--ghi-chu", default="")
    a = p.parse_args()

    text = a.cau_hoi.read_text(encoding="utf-8")
    rows = [json.loads(line) for line in text.splitlines() if line.strip()]
    a.ra.mkdir(parents=True, exist_ok=False)  # không ghi đè lần chạy cũ
    started = datetime.now(_VN).isoformat(timespec="seconds")
    results = asyncio.run(_run(a.loai, rows, a.ra / "raw.jsonl"))

    ok = [r["giay"] for r in results if "loi" not in r]
    manifest = {
        "loai": a.loai, "moi_truong": a.moi_truong, "bat_dau": started, "ket_thuc": datetime.now(_VN).isoformat(timespec="seconds"),
        "bo_cau_hoi": a.cau_hoi.name, "sha256_bo_cau_hoi": hashlib.sha256(text.encode()).hexdigest(),
        "so_cau": len(rows), "so_loi": len(rows) - len(ok),
        "giay": {"trung_vi": round(statistics.median(ok), 2), "lon_nhat": max(ok)} if ok else None,
        "cau_hinh": {k: getattr(settings, k, None) for k in _CONFIG_KEYS}, "ghi_chu": a.ghi_chu,
    }
    (a.ra / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
