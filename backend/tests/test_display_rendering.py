import pytest
from app.utils.display_rendering import render_display_output

def test_display_rendering():
    """Test display output rendering logic."""
    # Mock options
    class MockOptions:
        def __init__(self, tone_enabled=True, speaker_enabled=True):
            self.tone_enabled = tone_enabled
            self.speaker_enabled = speaker_enabled

    text = "Can you come here right now?"

    # Test neutral tone, no speaker
    tone = {"label": "neutral", "confidence": 0.9, "display_prefix": "", "should_display": False}
    speaker = {"label": None, "display_prefix": "", "should_display": False}
    options = MockOptions()

    result = render_display_output(text, tone, speaker, options)
    assert result == text

    # Test urgent tone only
    tone = {"label": "urgent", "confidence": 0.8, "display_prefix": "URG", "should_display": True}
    speaker = {"label": None, "display_prefix": "", "should_display": False}

    result = render_display_output(text, tone, speaker, options)
    assert result == "URG: Can you come here right now?"

    # Test speaker only
    tone = {"label": "neutral", "confidence": 0.9, "display_prefix": "", "should_display": False}
    speaker = {"label": "Maria", "display_prefix": "MARIA", "should_display": True}

    result = render_display_output(text, tone, speaker, options)
    assert result == "MARIA: Can you come here right now?"

    # Test both speaker and tone
    tone = {"label": "urgent", "confidence": 0.8, "display_prefix": "URG", "should_display": True}
    speaker = {"label": "Maria", "display_prefix": "MARIA", "should_display": True}

    result = render_display_output(text, tone, speaker, options)
    assert result == "MARIA/URG: Can you come here right now?"

    # Test tone disabled
    options = MockOptions(tone_enabled=False, speaker_enabled=True)
    tone = {"label": "urgent", "confidence": 0.8, "display_prefix": "URG", "should_display": True}
    speaker = {"label": "Maria", "display_prefix": "MARIA", "should_display": True}

    result = render_display_output(text, tone, speaker, options)
    assert result == "MARIA: Can you come here right now?"

    # Test speaker disabled
    options = MockOptions(tone_enabled=True, speaker_enabled=False)
    result = render_display_output(text, tone, speaker, options)
    assert result == "URG: Can you come here right now?"