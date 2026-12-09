"""Lộ trình học: lời gọi Gemini phải được gắn nhãn STUDY_PLAN kèm user/khóa (trước đây ghi UNTAGGED nên không đếm được hạn mức)."""
import json
from unittest.mock import AsyncMock, patch

import pytest

from app import usage as usage_mod
from app.api import study_plan


@pytest.mark.asyncio
async def test_generate_tags_usage_with_user_and_course():
    seen = {}

    async def fake_generate(*_a, **_k):
        tag = usage_mod._tag.get()
        seen["feature"], seen["user_id"], seen["course_id"] = tag.feature, tag.user_id, tag.course_id
        res = type("R", (), {})()
        res.text = json.dumps({"plan_data": [{"date": "2026-12-10", "objective": "Học", "lessons": [
            {"lesson_id": 1, "title": "A", "duration_minutes": 5}]}]})
        return res

    req = study_plan.AiWorkerStudyPlanReq(
        targetDate="2026-12-30", hoursPerWeek=5,
        remainingLessons=[study_plan.LessonInfo(id=1, title="A", durationSec=300, chapterTitle="C")],
        userId=7, courseId=328,
    )
    with patch.object(study_plan.gemini, "generate_conversation", new=AsyncMock(side_effect=fake_generate)):
        out = await study_plan.generate_study_plan(req)

    assert out["plan_data"][0]["lessons"][0]["lesson_id"] == 1
    assert seen == {"feature": "STUDY_PLAN", "user_id": 7, "course_id": 328}


def test_old_backend_without_user_fields_still_parses():
    req = study_plan.AiWorkerStudyPlanReq(targetDate="2026-12-30", hoursPerWeek=5, remainingLessons=[])
    assert req.userId is None and req.courseId is None
