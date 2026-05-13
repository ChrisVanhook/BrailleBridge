import time
import uuid
from typing import Dict, List, Optional, Any
from ..models.schemas import ConversationOptions, ConversationTurn, UnifiedPipelineResponse
from .transcription_service import TranscriptionService
from .summarization_service import SummarizationService
from .tone_service import ToneService
from ..utils.display_rendering import render_display_output
from ..utils.metrics import calculate_metrics
from ..utils.text_normalization import extract_entities

class ConversationService:
    def __init__(self):
        self.conversations: Dict[str, Dict[str, Any]] = {}
        self.transcription_service = TranscriptionService()
        self.summarization_service = SummarizationService()
        self.tone_service = ToneService()

    def start_conversation(self, options: ConversationOptions) -> str:
        """Start a new conversation and return conversation ID."""
        conversation_id = f"conv_{uuid.uuid4().hex[:8]}"
        self.conversations[conversation_id] = {
            "options": options,
            "turns": [],
            "status": "active",
            "sequence_id": 0
        }
        return conversation_id

    def stop_conversation(self, conversation_id: str) -> Dict[str, Any]:
        """Stop a conversation and return summary."""
        if conversation_id not in self.conversations:
            raise ValueError("Conversation not found")

        conv = self.conversations[conversation_id]
        conv["status"] = "stopped"

        return {
            "conversation_id": conversation_id,
            "status": "stopped",
            "turn_count": len(conv["turns"]),
            "log_available": len(conv["turns"]) > 0
        }

    def get_conversation_log(self, conversation_id: str) -> List[ConversationTurn]:
        """Get the conversation log."""
        if conversation_id not in self.conversations:
            raise ValueError("Conversation not found")

        conv = self.conversations[conversation_id]
        return conv["turns"]

    async def process_audio_chunk(
        self,
        conversation_id: str,
        audio_data: bytes,
        mime_type: str,
        sequence_id: Optional[int] = None,
        is_final_sentence: bool = False
    ) -> Dict[str, Any]:
        """Process an audio chunk through the full pipeline."""
        if conversation_id not in self.conversations:
            raise ValueError("Conversation not found")

        conv = self.conversations[conversation_id]
        options = conv["options"]

        # Increment sequence ID
        if sequence_id is None:
            conv["sequence_id"] += 1
            sequence_id = conv["sequence_id"]

        start_time = time.time()

        # Step 1: Transcribe
        raw_text, transcription_source = await self.transcription_service.transcribe_chunk(audio_data, mime_type)

        # For MVP, assume each chunk is a complete sentence if is_final_sentence is True
        # In real implementation, would need sentence detection
        if not is_final_sentence:
            return {
                "conversation_id": conversation_id,
                "sequence_id": sequence_id,
                "status": "buffering",
                "sentence_complete": False,
                "pipeline_result": None
            }

        # Step 2: Summarize if enabled
        summary = raw_text
        summary_source = "none"
        if options.summarize:
            summary, summary_source = await self.summarization_service.summarize(raw_text, options.summary_mode)

        # Step 3: Extract entities
        entities = extract_entities(raw_text)

        # Step 4: Classify tone
        tone_result = await self.tone_service.classify_tone(raw_text)
        tone_result["should_display"] = self.tone_service.should_display_tone(
            tone_result, options.tone_confidence_threshold, options.tone_enabled
        )

        # Step 5: Speaker identification (placeholder for MVP)
        speaker_result = {
            "label": None,  # No speaker ID in MVP
            "confidence": None,
            "display_prefix": "",
            "source": "unknown",
            "should_display": False
        }

        # Step 6: Render display output
        display_output = render_display_output(
            summary, tone_result, speaker_result, options
        )

        # Step 7: Calculate metrics
        latency_ms = int((time.time() - start_time) * 1000)
        metrics = calculate_metrics(raw_text, display_output, entities, tone_result["should_display"])
        metrics.latency_ms = latency_ms
        metrics.transcription_source = transcription_source

        # Create unified response
        pipeline_result = UnifiedPipelineResponse(
            input_type="live_audio",
            raw_text=raw_text,
            summary=summary,
            summary_source=summary_source,
            transcription_source=transcription_source,
            entities=entities,
            tone=tone_result,
            speaker=speaker_result,
            display_modes={
                "default": summary,
                "tone": f"{tone_result['display_prefix']}: {summary}" if tone_result["should_display"] else summary,
                "speaker": f"{speaker_result['display_prefix']}: {summary}" if speaker_result["should_display"] else summary,
                "full_context": display_output
            },
            screen_reader_output=display_output,
            simulated_display_output=display_output,
            metrics=metrics
        )

        # Add to conversation log if enabled
        if options.log_conversation:
            turn = ConversationTurn(
                turn_id=len(conv["turns"]) + 1,
                speaker_label=speaker_result["label"],
                raw_text=raw_text,
                summary=summary,
                screen_reader_output=display_output,
                tone=tone_result["label"],
                timestamp=time.strftime("%Y-%m-%dT%H:%M:%S")
            )
            conv["turns"].append(turn)

        return {
            "conversation_id": conversation_id,
            "sequence_id": sequence_id,
            "status": "processed",
            "sentence_complete": True,
            "pipeline_result": pipeline_result.dict()
        }
