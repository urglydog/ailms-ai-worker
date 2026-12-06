from decimal import Decimal

from app.providers.azure_tts import _build_ssml, _parse_rate_to_multiplier, compute_rate_flag


def test_compute_rate_flag_examples_from_skill():
    assert compute_rate_flag(Decimal("1.15")) == "+15%"
    assert compute_rate_flag(Decimal("1.0")) == "+0%"
    assert compute_rate_flag(Decimal("1.30")) == "+30%"


def test_parse_rate_to_multiplier_round_trip():
    assert _parse_rate_to_multiplier("+15%") == Decimal("1.15")
    assert _parse_rate_to_multiplier("+30%") == Decimal("1.30")
    assert _parse_rate_to_multiplier(None) == Decimal("1.0")
    assert _parse_rate_to_multiplier("-10%") == Decimal("0.90")


def test_ssml_has_no_billable_prosody_tag_when_rate_unchanged():
    for rate in (None, "+0%"):
        ssml = _build_ssml("Xin <chào>", "vi-VN-HoaiMyNeural", rate)
        assert "prosody" not in ssml
        assert "Xin &lt;chào&gt;" in ssml


def test_ssml_keeps_prosody_when_rate_changes():
    assert '<prosody rate="+15%">a</prosody>' in _build_ssml("a", "vi-VN-HoaiMyNeural", "+15%")
