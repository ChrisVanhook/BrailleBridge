#!/usr/bin/env python3
import asyncio
import sys
from pathlib import Path

from dotenv import load_dotenv

backend_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_root))

EXPECTED_SEGMENTS = [
    {
        "id": 1,
        "expected_text": (
            "Number 1. Your appointment with Dr. Lee is scheduled for Monday at 3 PM in Room 214. "
            "Please bring your insurance card and the blue intake form."
        ),
        "expected_tone": "neutral",
    },
    {
        "id": 2,
        "expected_text": (
            "Number 2. Please come to Building A by 8:30 AM on Thursday for your bloodwork appointment with Nurse Patel."
        ),
        "expected_tone": "neutral",
    },
    {
        "id": 3,
        "expected_text": (
            "Number 3. This is urgent. Please go to the front desk now and ask for Maria before the office closes at 5 PM."
        ),
        "expected_tone": "urgent",
    },
    {
        "id": 4,
        "expected_text": (
            "Number 4. Your follow-up visit with Dr. Hernandez is next Friday at 10:15 AM in Suite 3B."
        ),
        "expected_tone": "neutral",
    },
    {
        "id": 5,
        "expected_text": (
            "Number 5. I am excited to tell you that your application was approved, and your orientation starts Tuesday at noon."
        ),
        "expected_tone": "excited",
    },
    {
        "id": 6,
        "expected_text": (
            "Number 6. I am not completely sure, but I think the meeting moved from Room 102 to Room 204."
        ),
        "expected_tone": "uncertain",
    },
    {
        "id": 7,
        "expected_text": (
            "Number 7. Please call James when you arrive at the south entrance."
        ),
        "expected_tone": "neutral",
    },
    {
        "id": 8,
        "expected_text": (
            "Number 8. Your prescription will be ready tomorrow after 2 PM at the pharmacy counter."
        ),
        "expected_tone": "neutral",
    },
]

AUDIO_FILE = backend_root.parent / "recordings" / "evaluation_audio" / "evaluation_conversation_v1.m4a"


def load_environment():
    fallback_root = backend_root.parent
    for path in [backend_root / ".env", fallback_root / ".env"]:
        if path.exists():
            load_dotenv(dotenv_path=path, override=False)
            print(f"Loaded .env from: {path}")
            return
    print("No .env file found in backend or repo root; continuing with environment variables only.")


def truncate(value: str, max_length: int) -> str:
    text = value.replace("\n", " ").strip()
    if len(text) <= max_length:
        return text
    return text[: max_length - 1].rstrip() + "…"


async def main() -> None:
    load_environment()

    from app.services.transcription_service import TranscriptionService
    from app.services.summarization_service import SummarizationService
    from app.services.tone_service import ToneService
    from app.utils.text_normalization import extract_entities
    from app.utils.metrics import calculate_entity_preservation_rate

    if not AUDIO_FILE.exists():
        raise FileNotFoundError(f"Audio file not found: {AUDIO_FILE}")

    transcription_service = TranscriptionService()
    summarization_service = SummarizationService()
    tone_service = ToneService()

    gemma_service = transcription_service.gemma_service
    original_fallback = gemma_service._deterministic_transcription_fallback

    def fallback_marker(audio_data: bytes) -> str:
        gemma_service._transcription_source = "fallback"
        return original_fallback(audio_data)

    gemma_service._deterministic_transcription_fallback = fallback_marker

    mime_type = "audio/m4a"
    audio_bytes = AUDIO_FILE.read_bytes()
    fallback_placeholder = original_fallback(b"")

    print(f"Processing audio file: {AUDIO_FILE}")
    transcripts = await transcription_service.transcribe_uploaded_audio(
        audio_bytes, mime_type, split_by_markers=True
    )

    transcription_source = getattr(gemma_service, "_transcription_source", None)
    transcription_source = transcription_source or "model"

    if not isinstance(transcripts, list):
        transcripts = [str(transcripts)]

    print(f"Found {len(transcripts)} transcript segment(s)")
    if len(transcripts) != len(EXPECTED_SEGMENTS):
        print(
            f"Warning: expected {len(EXPECTED_SEGMENTS)} segments, but got {len(transcripts)}. "
            "Comparison will proceed with available segments."
        )

    rows = []
    for index, actual_text in enumerate(transcripts):
        expected = EXPECTED_SEGMENTS[index] if index < len(EXPECTED_SEGMENTS) else None
        expected_text = expected["expected_text"] if expected else ""
        expected_tone = expected["expected_tone"] if expected else "unknown"

        summary, summary_source = await summarization_service.summarize(actual_text, "balanced")
        tone_result = await tone_service.classify_tone(actual_text)
        predicted_tone = tone_result.get("label", "neutral")

        actual_entities = extract_entities(actual_text)
        expected_entities = extract_entities(expected_text)
        entity_preservation = calculate_entity_preservation_rate(actual_entities, expected_entities)

        rows.append(
            {
                "segment_id": index + 1,
                "transcript": actual_text,
                "expected_tone": expected_tone,
                "predicted_tone": predicted_tone,
                "summary": summary,
                "entity_preservation": entity_preservation,
                "transcription_source": transcription_source,
                "summary_source": summary_source,
            }
        )

    total_segments_detected = len(rows)
    expected_segments = len(EXPECTED_SEGMENTS)
    tone_matches = sum(1 for row in rows if row["predicted_tone"] == row["expected_tone"])
    tone_accuracy = tone_matches / len(rows) if rows else 0.0
    average_entity_preservation = (
        sum(row["entity_preservation"] for row in rows) / len(rows)
        if rows
        else 0.0
    )

    transcription_source_counts = {}
    summary_source_counts = {}
    for row in rows:
        transcription_source_counts[row["transcription_source"]] = (
            transcription_source_counts.get(row["transcription_source"], 0) + 1
        )
        summary_source_counts[row["summary_source"]] = (
            summary_source_counts.get(row["summary_source"], 0) + 1
        )

    is_placeholder_fallback = (
        transcription_source == "fallback"
        and total_segments_detected == 1
        and transcripts[0].strip() == fallback_placeholder.strip()
    )

    headers = [
        "segment",
        "transcript",
        "expected",
        "predicted",
        "summary",
        "preservation",
        "transcription_source",
        "summary_source",
    ]

    column_widths = [7, 50, 10, 10, 50, 12, 18, 14]
    header_line = " | ".join(h.ljust(w) for h, w in zip(headers, column_widths))
    separator = "-" * len(header_line)

    print(separator)
    print(header_line)
    print(separator)
    for row in rows:
        print(
            " | ".join(
                [
                    str(row["segment_id"]).ljust(column_widths[0]),
                    truncate(row["transcript"], column_widths[1]).ljust(column_widths[1]),
                    row["expected_tone"].ljust(column_widths[2]),
                    row["predicted_tone"].ljust(column_widths[3]),
                    truncate(row["summary"], column_widths[4]).ljust(column_widths[4]),
                    f"{row['entity_preservation']:.2f}".ljust(column_widths[5]),
                    row["transcription_source"].ljust(column_widths[6]),
                    row["summary_source"].ljust(column_widths[7]),
                ]
            )
        )
    print(separator)

    print("\nAggregate summary:")
    print(f"total_segments_detected: {total_segments_detected}")
    print(f"expected_segments: {expected_segments}")
    print(f"tone_accuracy: {tone_accuracy:.2%} ({tone_matches}/{len(rows)})")
    print(f"average_entity_preservation: {average_entity_preservation:.3f}")
    print(f"transcription_source_counts: {transcription_source_counts}")
    print(f"summary_source_counts: {summary_source_counts}")

    if total_segments_detected != expected_segments:
        print(
            f"Warning: expected {expected_segments} segments, but detected {total_segments_detected}."
        )

    if is_placeholder_fallback:
        print(
            "Recorded audio evaluation requires live model transcription to segment real audio."
        )

    print("\nDetailed segment breakdown:")
    for row in rows:
        print(f"\nSegment {row['segment_id']}: expected={row['expected_tone']} predicted={row['predicted_tone']}")
        print(f"Transcript: {row['transcript']}")
        print(f"Summary: {row['summary']}")
        print(f"Entity preservation: {row['entity_preservation']:.2f}")
        print(f"Transcription source: {row['transcription_source']}")
        print(f"Summary source: {row['summary_source']}")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Evaluation interrupted by user")
        raise SystemExit(1)
