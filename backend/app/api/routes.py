from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from typing import Optional
from ..models.schemas import (
    StartConversationRequest, StartConversationResponse,
    AudioChunkResponse, StopConversationResponse, ConversationLogResponse,
    ReplyExpandRequest, ReplyExpandResponse, UploadedAudioResponse
)
from ..services.conversation_service import ConversationService
from ..services.reply_service import ReplyService
from ..services.transcription_service import TranscriptionService
from ..services.summarization_service import SummarizationService
from ..services.tone_service import ToneService
from ..utils.text_normalization import extract_entities
from ..utils.display_rendering import render_display_output
from ..utils.metrics import calculate_metrics, calculate_entity_preservation_rate
import time

router = APIRouter()
conversation_service = None
reply_service = None
transcription_service = None
summarization_service = None
tone_service = None


def get_conversation_service() -> ConversationService:
    global conversation_service
    if conversation_service is None:
        conversation_service = ConversationService()
    return conversation_service


def get_reply_service() -> ReplyService:
    global reply_service
    if reply_service is None:
        reply_service = ReplyService()
    return reply_service


def get_transcription_service() -> TranscriptionService:
    global transcription_service
    if transcription_service is None:
        transcription_service = TranscriptionService()
    return transcription_service


def get_summarization_service() -> SummarizationService:
    global summarization_service
    if summarization_service is None:
        summarization_service = SummarizationService()
    return summarization_service


def get_tone_service() -> ToneService:
    global tone_service
    if tone_service is None:
        tone_service = ToneService()
    return tone_service


@router.post("/conversation/start", response_model=StartConversationResponse)
async def start_conversation(request: StartConversationRequest):
    """Start a new live conversation."""
    service = get_conversation_service()
    conversation_id = service.start_conversation(request.options)
    return StartConversationResponse(conversation_id=conversation_id)

@router.post("/conversation/{conversation_id}/audio-chunk", response_model=AudioChunkResponse)
async def process_audio_chunk(
    conversation_id: str,
    chunk: UploadFile = File(...),
    sequence_id: Optional[int] = Form(None),
    is_final_sentence: bool = Form(False)
):
    """Process a live audio chunk."""
    try:
        service = get_conversation_service()
        audio_data = await chunk.read()
        mime_type = chunk.content_type or "audio/webm"

        result = await service.process_audio_chunk(
            conversation_id, audio_data, mime_type, sequence_id, is_final_sentence
        )
        return AudioChunkResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Audio processing failed: {str(e)}")

@router.post("/conversation/{conversation_id}/stop", response_model=StopConversationResponse)
async def stop_conversation(conversation_id: str):
    """Stop a live conversation."""
    try:
        service = get_conversation_service()
        result = service.stop_conversation(conversation_id)
        return StopConversationResponse(**result)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.get("/conversation/{conversation_id}/log", response_model=ConversationLogResponse)
async def get_conversation_log(conversation_id: str):
    """Get the conversation log."""
    try:
        service = get_conversation_service()
        turns = service.get_conversation_log(conversation_id)
        return ConversationLogResponse(conversation_id=conversation_id, turns=turns)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))

@router.post("/process/uploaded-audio", response_model=UploadedAudioResponse)
async def process_uploaded_audio(
    file: UploadFile = File(...),
    evaluation_mode: Optional[str] = Form(None),
    split_by_numbered_markers: bool = Form(False)
):
    """Process uploaded audio for evaluation."""
    try:
        audio_data = await file.read()
        mime_type = file.content_type or "audio/webm"

        # Transcribe the audio
        transcription = get_transcription_service()
        transcripts, transcription_source = await transcription.transcribe_uploaded_audio(
            audio_data, mime_type, split_by_numbered_markers
        )
        transcripts = [transcript.strip() for transcript in transcripts if transcript and transcript.strip()]
        if not transcripts or all(transcript == "NO_SPEECH_DETECTED" for transcript in transcripts):
            raise HTTPException(status_code=422, detail="No clear speech was detected in the audio.")

        print(
            "Uploaded audio received: "
            f"segments={len(transcripts)}, split_by_numbered_markers={split_by_numbered_markers}, "
            f"field=file, mime_type={mime_type}, audio_byte_length={len(audio_data)}, "
            f"transcription_source={transcription_source}"
        )

        evaluation_results = []
        start_time = time.time()

        summarization = get_summarization_service()
        tone = get_tone_service()

        for i, transcript in enumerate(transcripts):
            # Process each segment through the pipeline
            summary, summary_source = await summarization.summarize(transcript, "balanced")
            entities = extract_entities(transcript)
            tone_result = await tone.classify_tone(transcript)
            tone_result["should_display"] = tone.should_display_tone(tone_result)

            # Placeholder speaker
            speaker_result = {
                "label": None,
                "confidence": None,
                "display_prefix": "",
                "source": "unknown",
                "should_display": False
            }

            display_output = render_display_output(
                summary, tone_result, speaker_result,
                type('Options', (), {'tone_enabled': True, 'speaker_enabled': False})()  # Mock options
            )

            latency_ms = int((time.time() - start_time) * 1000 / len(transcripts))
            metrics = calculate_metrics(transcript, display_output, entities, tone_result["should_display"])
            metrics.transcription_source = transcription_source

            from ..models.schemas import UnifiedPipelineResponse
            result = UnifiedPipelineResponse(
                input_type="uploaded_audio",
                raw_text=transcript,
                summary=summary,
                summary_source=summary_source,
                transcription_source=transcription_source,
                entities=entities,
                tone=tone_result,
                speaker=speaker_result,
                display_modes={
                    "default": summary,
                    "tone": f"{tone_result['display_prefix']}: {summary}" if tone_result["should_display"] else summary,
                    "speaker": summary,
                    "full_context": display_output
                },
                screen_reader_output=display_output,
                simulated_display_output=display_output,
                metrics=metrics
            )
            evaluation_results.append(result)

        # Aggregate metrics placeholder
        aggregate_metrics = {
            "total_segments": len(evaluation_results),
            "average_latency_ms": sum(r.metrics.latency_ms for r in evaluation_results) / len(evaluation_results) if evaluation_results else 0,
            "average_compression_ratio": sum(r.metrics.compression_ratio for r in evaluation_results) / len(evaluation_results) if evaluation_results else 0,
            "transcription_source": transcription_source
        }

        return UploadedAudioResponse(
            evaluation_results=evaluation_results,
            aggregate_metrics=aggregate_metrics
        )
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Audio processing failed: {str(e)}")

@router.post("/reply/expand", response_model=ReplyExpandResponse)
async def expand_reply(request: ReplyExpandRequest):
    """Expand a typed reply for speech output."""
    try:
        service = get_reply_service()
        expanded_text, reply_source = await service.expand_reply(
            request.input_text, request.style, request.preserve_entities, request.context
        )
        print(f"DEBUG: reply_source = {reply_source}")
        return ReplyExpandResponse(
            input_text=request.input_text,
            expanded_text=expanded_text,
            reply_source=reply_source,
            tts_ready=True
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Reply expansion failed: {str(e)}")
