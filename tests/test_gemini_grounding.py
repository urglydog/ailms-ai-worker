"""Nguồn web của Google Search Grounding + trần đầu ra + nhãn chi phí lồng nhau (09/12/2026)."""

from unittest.mock import AsyncMock, patch

from app import usage as usage_mod
from app.providers import gemini
from app.providers.gemini import LlmResult


def _payload(grounding=None):
    candidate = {"content": {"parts": [{"text": "xin chao"}]}}
    if grounding is not None:
        candidate["groundingMetadata"] = grounding
    return {"candidates": [candidate], "usageMetadata": {"promptTokenCount": 3, "candidatesTokenCount": 2}}


def test_parse_response_reads_web_sources_and_queries_without_duplicates():
    meta = {
        "webSearchQueries": ["unity gia", ""],
        "groundingChunks": [
            {"web": {"uri": "https://example.test/a", "title": "a.com"}},
            {"web": {"uri": "https://example.test/a", "title": "trung"}},
            {"web": {"uri": "https://example.test/b"}},
            {"retrievedContext": {"uri": "https://khong-phai-web"}},
            "rac",
        ],
    }
    res = gemini._parse_response(_payload(meta), "m")
    assert res.grounding_sources == (("a.com", "https://example.test/a"), ("", "https://example.test/b"))
    assert res.web_search_queries == ("unity gia",)


def test_parse_response_without_or_with_malformed_grounding_is_empty_not_an_error():
    assert gemini._parse_response(_payload(), "m").grounding_sources == ()
    for bad in ("x", 5, [], {"groundingChunks": "x", "webSearchQueries": None}):
        res = gemini._parse_response(_payload(bad), "m")
        assert res.grounding_sources == () and res.web_search_queries == ()


async def test_generate_conversation_forwards_max_output_tokens_only_when_set():
    seen: list[dict] = []

    async def fake_execute(payload):
        seen.append(payload)
        return LlmResult(text="ok", model="m")

    with patch.object(gemini, "_execute_request", side_effect=fake_execute):
        await gemini.generate_conversation([{"role": "user", "parts": [{"text": "x"}]}], max_output_tokens=4096)
        await gemini.generate_conversation([{"role": "user", "parts": [{"text": "x"}]}])

    assert seen[0]["generationConfig"]["maxOutputTokens"] == 4096
    assert "generationConfig" not in seen[1]


async def test_nested_usage_tag_keeps_the_outer_user_and_course():
    with usage_mod.usage_tag("TUTOR_CHAT", user_id=7, user_email="a@b.c", course_id=3, lesson_id=9):
        with usage_mod.usage_tag("TUTOR_TITLE"):
            inner = usage_mod.current_tag()
    assert inner.feature == "TUTOR_TITLE"
    assert (inner.user_id, inner.user_email, inner.course_id, inner.lesson_id) == (7, "a@b.c", 3, 9)
    assert usage_mod.current_tag() is None
