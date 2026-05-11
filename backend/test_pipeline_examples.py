#!/usr/bin/env python3
"""
Test script to demonstrate pipeline examples for manual review.
"""
import asyncio
import time
from app.services.transcription_service import TranscriptionService
from app.services.summarization_service import SummarizationService
from app.services.tone_service import ToneService
from app.utils.text_normalization import extract_entities
from app.utils.display_rendering import render_display_output
from app.utils.metrics import calculate_metrics
from app.models.schemas import UnifiedPipelineResponse

async def test_pipeline_example(transcript: str, example_name: str):
    """Test a single pipeline example."""
    print(f"\n{'='*60}")
    print(f"PIPELINE EXAMPLE: {example_name}")
    print(f"{'='*60}")

    # Initialize services
    transcription_service = TranscriptionService()
    summarization_service = SummarizationService()
    tone_service = ToneService()

    # Mock options
    options = type('Options', (), {'tone_enabled': True, 'speaker_enabled': False})()

    start_time = time.time()

    # 1. Original transcript
    print(f"1. Original transcript:")
    print(f"   {transcript}")
    print()

    # 2. Extracted entities
    entities = extract_entities(transcript)
    print("2. Extracted entities:")
    print(f"   Names: {entities.names}")
    print(f"   Dates: {entities.dates}")
    print(f"   Times: {entities.times}")
    print(f"   Locations: {entities.locations}")
    print(f"   Action items: {entities.action_items}")
    print()

    # 3. Tone classification + confidence
    tone_result = await tone_service.classify_tone(transcript)
    tone_result["should_display"] = tone_service.should_display_tone(tone_result)
    print("3. Tone classification:")
    print(f"   Label: {tone_result['label']}")
    print(f"   Confidence: {tone_result['confidence']}")
    print(f"   Display prefix: '{tone_result['display_prefix']}'")
    print(f"   Should display: {tone_result['should_display']}")
    print()

    # 4. Generated summary
    summary, summary_source = await summarization_service.summarize(transcript, "balanced")
    print("4. Generated summary:")
    print(f"   {summary} (source: {summary_source})")
    print()

    # Mock speaker result
    speaker_result = {
        "label": None,
        "confidence": None,
        "display_prefix": "",
        "source": "unknown",
        "should_display": False
    }

    # 5. Display modes
    display_modes = {
        "default": summary,
        "tone": f"{tone_result['display_prefix']}: {summary}" if tone_result["should_display"] else summary,
        "speaker": f"{speaker_result['display_prefix']}: {summary}" if speaker_result["should_display"] else summary,
        "full_context": render_display_output(summary, tone_result, speaker_result, options)
    }

    print("5. Display modes:")
    for mode, output in display_modes.items():
        print(f"   {mode}: {output}")
    print()

    # 6. screen_reader_output
    screen_reader_output = display_modes["full_context"]
    print("6. screen_reader_output:")
    print(f"   {screen_reader_output}")
    print()

    # 7. Metrics
    latency_ms = int((time.time() - start_time) * 1000)
    metrics = calculate_metrics(transcript, screen_reader_output, entities, tone_result["should_display"])

    print("7. Metrics:")
    print(f"   Latency: {latency_ms}ms")
    print(f"   Compression ratio: {metrics.compression_ratio}")
    print(f"   Entity preservation rate: {metrics.entity_preservation_rate}")
    print()

async def main():
    """Run pipeline examples."""
    print("BRAILLEBRIDGE PIPELINE EXAMPLES")
    print("Demonstrating output quality for manual review")

    # Test cases
    test_cases = [
        {
            "name": "NEUTRAL - Appointment Confirmation",
            "transcript": "Your appointment with Dr. Lee is scheduled for Monday at 3 PM in Room 214. Please bring your insurance card."
        },
        {
            "name": "URGENT - Medical Emergency",
            "transcript": "This is urgent. The patient in room 305 is having chest pains and needs immediate attention. Call the cardiac team now."
        },
        {
            "name": "UNCERTAIN - Schedule Conflict",
            "transcript": "I'm not sure about the meeting time. The calendar shows 2 PM but I think it might have changed. Can you confirm?"
        }
    ]

    for case in test_cases:
        await test_pipeline_example(case["transcript"], case["name"])

if __name__ == "__main__":
    asyncio.run(main())