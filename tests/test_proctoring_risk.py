"""Mức rủi ro giám sát thi: AI lỗi hoặc trả mức lạ thì là UNKNOWN, không được hiện như LOW. Không gọi AI thật."""

import asyncio
from types import SimpleNamespace

from app.api import proctoring
from app.providers import gemini


def _assess(monkeypatch, generate):
    monkeypatch.setattr(gemini, "generate", generate)
    req = proctoring.AssessRiskReq(violation_counts={"TAB_SWITCH": 1}, duration_sec=600, question_count=10)
    return asyncio.run(proctoring.assess_risk(req))


def test_ai_loi_thi_la_chua_danh_gia_duoc_khong_phai_low(monkeypatch):
    async def boom(*_a, **_k):
        raise RuntimeError("het credit")

    res = _assess(monkeypatch, boom)
    assert res.risk_level == "UNKNOWN"
    assert "không có nghĩa là bài thi an toàn" in res.explanation


def test_muc_la_hoac_thieu_thi_la_chua_danh_gia_duoc(monkeypatch):
    async def weird(*_a, **_k):
        return SimpleNamespace(text='{"risk_level": "EXTREME", "explanation": "- x"}')

    assert _assess(monkeypatch, weird).risk_level == "UNKNOWN"

    async def missing(*_a, **_k):
        return SimpleNamespace(text='{"explanation": "- x"}')

    assert _assess(monkeypatch, missing).risk_level == "UNKNOWN"


def test_muc_hop_le_van_giu_nguyen(monkeypatch):
    async def ok(*_a, **_k):
        return SimpleNamespace(text='{"risk_level": "medium", "explanation": "- a"}')

    assert _assess(monkeypatch, ok).risk_level == "MEDIUM"
