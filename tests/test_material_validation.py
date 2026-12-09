"""Kiểm tra đầu ra học liệu do AI sinh (09/12/2026)."""

from unittest.mock import AsyncMock, patch

from app.providers.gemini import LlmResult
from app.services import material_validation as mv
from app.tasks import material


def _q(**over):
    base = {"content": "Cau hoi?", "options": ["A", "B", "C", "D"], "correct_answer": "B", "topic_tag": "chu de", "video_timestamp": 12}
    base.update(over)
    return base


def test_quiz_answer_is_rewritten_to_the_exact_option_text():
    kept, dropped = mv.clean_quizzes([_q(options=["Mot", "Hai ", "Ba", "Bon"], correct_answer="  hai")])
    assert dropped == 0
    assert kept[0]["correct_answer"] == "Hai" and kept[0]["options"] == ["Mot", "Hai", "Ba", "Bon"]


def test_quiz_with_answer_matching_no_option_is_dropped_not_saved_without_a_correct_option():
    kept, dropped = mv.clean_quizzes([_q(), _q(correct_answer="Khong co trong lua chon")])
    assert len(kept) == 1 and dropped == 1


def test_quiz_dropped_for_wrong_option_count_duplicates_blank_or_missing_fields():
    bad = [
        _q(options=["A", "B", "C"]), _q(options=["A", "A", "C", "D"]), _q(options=["A", "B", "", "D"]),
        _q(content=""), _q(correct_answer=None), _q(options="A,B,C,D"), "khong phai dict",
    ]
    kept, dropped = mv.clean_quizzes(bad + [_q()])
    assert len(kept) == 1 and dropped == len(bad)


def test_every_element_is_checked_not_only_the_first():
    kept, dropped = mv.clean_quizzes([_q(), _q(), _q(correct_answer="Z")])
    assert len(kept) == 2 and dropped == 1


def test_quiz_optional_fields_get_safe_defaults():
    kept, _ = mv.clean_quizzes([_q(topic_tag=None, video_timestamp="abc")])
    assert kept[0]["topic_tag"] == "" and kept[0]["video_timestamp"] == 0
    kept, _ = mv.clean_quizzes([_q(video_timestamp=-5)])
    assert kept[0]["video_timestamp"] == 0


def test_flashcards_need_both_sides_text():
    kept, dropped = mv.clean_flashcards([
        {"front_text": "a", "back_text": "b"}, {"front_text": "a"}, {"front_text": " ", "back_text": "b"}, 5,
    ])
    assert kept == [{"front_text": "a", "back_text": "b"}] and dropped == 3


def test_non_list_input_is_empty_not_an_error():
    assert mv.clean_quizzes({"x": 1}) == ([], 0)
    assert mv.clean_flashcards(None) == ([], 0)


async def test_generate_quizzes_retries_when_every_question_is_invalid_then_returns_the_clean_ones():
    import json

    bad = json.dumps([_q(correct_answer="khong khop")])
    good = json.dumps([_q(), _q(correct_answer="Z")])
    gen = AsyncMock(side_effect=[LlmResult(text=bad, model="m"), LlmResult(text=good, model="m")])
    with patch.object(material.gemini, "generate", gen):
        result = await material._generate_quizzes("noi dung", "vi-VN")

    assert gen.await_count == 2
    questions, _usage = result
    assert len(questions) == 1 and questions[0]["correct_answer"] == "B"
    assert "KHONG tu bo sung kien thuc ben ngoai" in gen.await_args_list[0].args[0]
