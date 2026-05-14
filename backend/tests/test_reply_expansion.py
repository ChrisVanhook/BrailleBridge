import pytest
import json
from pathlib import Path
from app.services.reply_service import ReplyService

@pytest.fixture
def reply_service():
    return ReplyService()

@pytest.fixture
def conversation_cases():
    fixture_path = Path(__file__).parent / "fixtures" / "conversation_cases.json"
    with fixture_path.open("r") as f:
        return json.load(f)

@pytest.mark.asyncio
async def test_reply_expansion(reply_service, conversation_cases):
    """Test reply expansion against fixture cases."""
    for case in conversation_cases:
        result, source = await reply_service.expand_reply(case["input"], case["style"])

        # Check that result is not empty
        assert result
        assert isinstance(result, str)
        assert source

        # Check expected content is present
        for expected in case["expected_contains"]:
            assert expected.lower() in result.lower()

@pytest.mark.asyncio
async def test_reply_expansion_basic(reply_service):
    """Test basic reply expansion functionality."""
    # Test simple expansions
    result, source = await reply_service.expand_reply("yes")
    assert "Yes" in result
    assert source

    result, source = await reply_service.expand_reply("no")
    assert "No" in result
    assert source

    result, source = await reply_service.expand_reply("thank you")
    assert "Thank you" in result
    assert source

    # Test that longer inputs get processed
    result, source = await reply_service.expand_reply("i will be late")
    assert result  # Should not be empty
    assert source

@pytest.mark.asyncio
async def test_reply_expansion_accepts_context(reply_service, monkeypatch):
    """Reply expansion should pass compact context through to the model prompt."""
    captured = {}

    class FakeResponse:
        text = "Got it. I will arrive 15 minutes early and call if I am running late."

    monkeypatch.setattr(reply_service.gemma_service, "_ensure_client", lambda: True)

    async def fake_generate_content(model, contents):
        captured["prompt"] = contents
        return FakeResponse()

    monkeypatch.setattr(reply_service.gemma_service, "_run_sdk_generate_content", fake_generate_content)

    result, source = await reply_service.expand_reply(
        "got it. arrive 15 early + call if late",
        context={
            "recent_incoming": "Please arrive 15 minutes early. Call me if you are running late.",
            "recent_braille_output": "Arrive 15 minutes early. Call if late.",
            "recent_entries": [
                {
                    "type": "braille_output",
                    "text": "Arrive 15 minutes early. Call if late.",
                }
            ],
        },
    )

    assert result == "Got it. I will arrive 15 minutes early and call if I am running late."
    assert source == "gemini"
    assert "recent_incoming" in captured["prompt"]
    assert "The shorthand reply is authored by the deafblind user." in captured["prompt"]
    assert "Do not convert the reply into instructions directed at the user." in captured["prompt"]
