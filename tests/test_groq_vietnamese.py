"""Groq trả tiếng Việt bị rụng chữ có dấu ở file dài: nghe lại đúng khúc hỏng, không đụng phần còn lại."""

from unittest.mock import AsyncMock, patch

import pytest

from app.providers import groq_asr
from app.providers.base import ProviderRateLimited
from app.providers.groq_asr import SttSegment, TranscriptionResult, WordTimestamp


def _result(*segments, language="Vietnamese", duration=120.0, words=()):
    return TranscriptionResult(
        text=" ".join(s.text for s in segments), language=language, duration_sec=duration, words=list(words), segments=list(segments),
    )


GOOD = SttSegment(0.0, 50.0, "Chào mừng các bạn")
BROKEN = SttSegment(60.0, 100.0, "H subscribe cho k Ghi M")


@pytest.fixture
def cut():
    with patch("app.audio_utils.extract_range", AsyncMock()) as mock:
        yield mock


def test_broken_word_count():
    assert groq_asr._broken_words("H subscribe cho k Ghi M") == 3
    assert groq_asr._broken_words("Hãy dùng HTML, CSS và 12 ví dụ ở đây") == 0


async def test_only_broken_window_is_redone_with_shifted_times(cut):
    fixed = _result(SttSegment(1.0, 45.0, "Hãy subscribe cho kênh"), duration=40.0, words=[WordTimestamp("Hãy", 1.0, 1.2)])
    once = AsyncMock(side_effect=[_result(GOOD, BROKEN, words=[WordTimestamp("Chào", 0.0, 0.3), WordTimestamp("H", 60.0, 60.2)]), fixed])
    with patch.object(groq_asr, "_transcribe_once", once):
        res = await groq_asr.transcribe("a.mp3")
    assert cut.await_args.args[1:3] == (60.0, 100.0) and once.await_count == 2
    assert [(s.start, s.end, s.text) for s in res.segments] == [(0.0, 50.0, "Chào mừng các bạn"), (61.0, 100.0, "Hãy subscribe cho kênh")]
    assert [(w.word, w.start) for w in res.words] == [("Chào", 0.0), ("Hãy", 61.0)]
    assert res.text == "Chào mừng các bạn Hãy subscribe cho kênh"


async def test_other_languages_are_untouched(cut):
    original = _result(BROKEN, language="English")
    with patch.object(groq_asr, "_transcribe_once", AsyncMock(return_value=original)) as once:
        assert await groq_asr.transcribe("a.mp3") is original
    assert once.await_count == 1


async def test_rate_limit_waits_then_retries(cut):
    fixed = _result(SttSegment(0.0, 40.0, "Hãy subscribe"), duration=40.0)
    once = AsyncMock(side_effect=[_result(BROKEN), ProviderRateLimited("cham", retry_after_sec=7), fixed])
    with patch.object(groq_asr, "_transcribe_once", once), patch("asyncio.sleep", AsyncMock()) as sleep:
        res = await groq_asr.transcribe("a.mp3")
    sleep.assert_awaited_once_with(7)
    assert res.segments[0].text == "Hãy subscribe"


async def test_failed_redo_keeps_first_result(cut):
    first = _result(GOOD, BROKEN)
    with patch.object(groq_asr, "_transcribe_once", AsyncMock(side_effect=[first, RuntimeError("down")])):
        assert await groq_asr.transcribe("a.mp3") is first
