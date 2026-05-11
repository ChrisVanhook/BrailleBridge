import pytest
from app.utils.text_normalization import extract_entities
from app.utils.metrics import calculate_metrics, calculate_entity_preservation_rate
from app.models.schemas import EntityExtraction

def test_entity_extraction():
    """Test entity extraction from text."""
    text = "Your appointment with Dr. Lee is Monday at 3 PM in Room 214. Please bring your insurance card."

    entities = extract_entities(text)

    assert "Dr. Lee" in entities.names
    assert "Monday" in entities.dates
    assert "3 PM" in entities.times
    assert "Room 214" in entities.locations
    assert any("insurance card" in action for action in entities.action_items)

def test_metrics_calculation():
    """Test metrics calculation."""
    original = "This is a long sentence with many words that should be compressed."
    display = "Long sentence compressed."

    # Mock entities and tone
    entities = EntityExtraction(names=[], dates=[], times=[], locations=[], action_items=[])
    tone_displayed = True

    metrics = calculate_metrics(original, display, entities, tone_displayed)

    assert metrics.char_count_original == len(original)
    assert metrics.char_count_display == len(display)
    assert metrics.compression_ratio < 1  # Compression in this case
    assert metrics.tone_displayed == tone_displayed

def test_entity_preservation_rate():
    """Test entity preservation rate calculation."""
    extracted = EntityExtraction(
        names=["Dr. Lee"],
        dates=["Monday"],
        times=["3 PM"],
        locations=["Room 214"],
        action_items=["bring insurance card"]
    )

    expected = EntityExtraction(
        names=["Dr. Lee"],
        dates=["Monday"],
        times=["3 PM"],
        locations=["Room 214"],
        action_items=["bring insurance card"]
    )

    rate = calculate_entity_preservation_rate(extracted, expected)
    assert rate == 1.0

    # Test partial preservation
    extracted_partial = EntityExtraction(
        names=["Dr. Lee"],
        dates=[],
        times=["3 PM"],
        locations=[],
        action_items=[]
    )

    rate = calculate_entity_preservation_rate(extracted_partial, expected)
    assert rate == 0.4  # 2 out of 5 preserved