from typing import Dict, Any, List
from ..models.schemas import EntityExtraction, Metrics

def calculate_metrics(
    original_text: str,
    display_text: str,
    entities: EntityExtraction,
    tone_displayed: bool
) -> Metrics:
    """Calculate performance metrics for the pipeline."""
    char_count_original = len(original_text)
    char_count_display = len(display_text)

    # Compression ratio: display_chars / original_chars
    # < 1 means compression, > 1 means expansion
    compression_ratio = char_count_display / char_count_original if char_count_original > 0 else 0.0

    # Entity preservation rate - placeholder, would need expected entities
    # For now, assume all entities are preserved if any exist
    entity_preservation_rate = 1.0 if (entities.names or entities.dates or entities.times or entities.locations or entities.action_items) else 0.0

    # Latency is calculated in the service, passed here
    # For this function, return metrics without latency
    return Metrics(
        latency_ms=0,  # Will be set by caller
        char_count_original=char_count_original,
        char_count_display=char_count_display,
        compression_ratio=round(compression_ratio, 3),
        entity_preservation_rate=entity_preservation_rate,
        tone_displayed=tone_displayed
    )

def calculate_entity_preservation_rate(
    extracted_entities: EntityExtraction,
    expected_entities: EntityExtraction
) -> float:
    """Calculate entity preservation rate for evaluation."""
    total_expected = (
        len(expected_entities.names) +
        len(expected_entities.dates) +
        len(expected_entities.times) +
        len(expected_entities.locations) +
        len(expected_entities.action_items)
    )

    if total_expected == 0:
        return 1.0  # No entities expected, perfect preservation

    preserved = 0

    # Simple string matching for demo
    for expected in expected_entities.names:
        if any(expected.lower() in name.lower() for name in extracted_entities.names):
            preserved += 1

    for expected in expected_entities.dates:
        if any(expected.lower() in date.lower() for date in extracted_entities.dates):
            preserved += 1

    for expected in expected_entities.times:
        if any(expected.lower() in time.lower() for time in extracted_entities.times):
            preserved += 1

    for expected in expected_entities.locations:
        if any(expected.lower() in loc.lower() for loc in extracted_entities.locations):
            preserved += 1

    for expected in expected_entities.action_items:
        if any(expected.lower() in action.lower() for action in extracted_entities.action_items):
            preserved += 1

    return preserved / total_expected if total_expected > 0 else 0.0