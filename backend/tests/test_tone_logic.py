import pytest
import json
from app.services.tone_service import ToneService

@pytest.fixture
def tone_service():
    return ToneService()

@pytest.fixture
def tone_cases():
    with open("tests/fixtures/tone_cases.json", "r") as f:
        return json.load(f)

@pytest.mark.asyncio
async def test_tone_classification(tone_service, tone_cases):
    """Test tone classification against fixture cases."""
    for case in tone_cases:
        result = await tone_service.classify_tone(case["input"])

        # Check that result has required fields
        assert "label" in result
        assert "confidence" in result
        assert "display_prefix" in result

        # Check label is in allowed set
        assert result["label"] in ["neutral", "urgent", "excited", "uncertain", "sad"]

        # For deterministic fallback, check expected tone
        # Note: In real Gemma mode, this might vary
        if "urgent" in case["input"].lower():
            assert result["label"] == "urgent"
        elif "excited" in case["input"].lower():
            assert result["label"] == "excited"
        elif "not sure" in case["input"].lower():
            assert result["label"] == "uncertain"
        elif "sorry" in case["input"].lower():
            assert result["label"] == "sad"
        else:
            assert result["label"] == "neutral"

def test_should_display_tone(tone_service):
    """Test tone display logic."""
    # Neutral should not display
    neutral_tone = {"label": "neutral", "confidence": 0.9}
    assert not tone_service.should_display_tone(neutral_tone, 0.65, True)

    # Urgent with high confidence should display
    urgent_tone = {"label": "urgent", "confidence": 0.8}
    assert tone_service.should_display_tone(urgent_tone, 0.65, True)

    # Urgent with low confidence should not display
    urgent_low = {"label": "urgent", "confidence": 0.5}
    assert not tone_service.should_display_tone(urgent_low, 0.65, True)

    # Tone disabled should not display
    assert not tone_service.should_display_tone(urgent_tone, 0.65, False)