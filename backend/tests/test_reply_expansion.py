import pytest
import json
from app.services.reply_service import ReplyService

@pytest.fixture
def reply_service():
    return ReplyService()

@pytest.fixture
def conversation_cases():
    with open("tests/fixtures/conversation_cases.json", "r") as f:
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
