from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from enum import Enum

class ConversationOptions(BaseModel):
    summarize: bool = True
    summary_mode: str = Field("balanced", description="balanced, compact, or verbose")
    tone_enabled: bool = True
    speaker_enabled: bool = True
    log_conversation: bool = True
    tone_confidence_threshold: float = 0.65

class StartConversationRequest(BaseModel):
    options: ConversationOptions

class StartConversationResponse(BaseModel):
    conversation_id: str
    status: str = "started"

class AudioChunkRequest(BaseModel):
    # This will be handled via multipart upload
    pass

class AudioChunkResponse(BaseModel):
    conversation_id: str
    sequence_id: Optional[int] = None
    status: str  # "processed" or "buffering"
    sentence_complete: bool = False
    pipeline_result: Optional[Dict[str, Any]] = None

class StopConversationResponse(BaseModel):
    conversation_id: str
    status: str = "stopped"
    turn_count: int
    log_available: bool

class ConversationTurn(BaseModel):
    turn_id: int
    speaker_label: Optional[str] = None
    raw_text: str
    summary: str
    screen_reader_output: str
    tone: str
    timestamp: str

class ConversationLogResponse(BaseModel):
    conversation_id: str
    turns: List[ConversationTurn]

class UploadedAudioRequest(BaseModel):
    # Handled via multipart
    evaluation_mode: Optional[str] = None
    split_by_numbered_markers: bool = False

class ReplyExpandRequest(BaseModel):
    input_text: str
    style: str = "spoken_conversation"
    preserve_entities: bool = True
    context: Optional[Dict[str, Any]] = None  # Recent conversation context for reply expansion

class ReplyExpandResponse(BaseModel):
    input_text: str
    expanded_text: str
    reply_source: str
    tts_ready: bool = True

class EntityExtraction(BaseModel):
    names: List[str] = []
    dates: List[str] = []
    times: List[str] = []
    locations: List[str] = []
    action_items: List[str] = []

class ToneClassification(BaseModel):
    label: str  # neutral, urgent, excited, uncertain, sad
    confidence: float
    display_prefix: str
    should_display: bool

class SpeakerIdentification(BaseModel):
    label: Optional[str] = None
    confidence: Optional[float] = None
    display_prefix: str
    source: str  # user_supplied, scripted_demo, unknown
    should_display: bool

class DisplayModes(BaseModel):
    default: str
    tone: str
    speaker: str
    full_context: str

class Metrics(BaseModel):
    latency_ms: int
    char_count_original: int
    char_count_display: int
    compression_ratio: float
    entity_preservation_rate: float
    tone_displayed: bool
    transcription_source: Optional[str] = None

class UnifiedPipelineResponse(BaseModel):
    input_type: str  # live_audio, uploaded_audio, dev_text
    raw_text: str
    summary: str
    summary_source: str  # gemma, gemini_fallback, deterministic_fallback
    transcription_source: Optional[str] = None
    entities: EntityExtraction
    tone: ToneClassification
    speaker: SpeakerIdentification
    display_modes: DisplayModes
    screen_reader_output: str
    simulated_display_output: str
    metrics: Metrics

class UploadedAudioResponse(BaseModel):
    evaluation_results: List[UnifiedPipelineResponse]
    aggregate_metrics: Dict[str, Any]
