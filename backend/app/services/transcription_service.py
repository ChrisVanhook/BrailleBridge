from typing import List, Dict, Any, Optional
import re
from .gemma_service import GemmaService

class TranscriptionService:
    def __init__(self):
        self.gemma_service = GemmaService()

    async def transcribe_chunk(self, audio_data: bytes, mime_type: str) -> str:
        """Transcribe a single audio chunk."""
        return await self.gemma_service.transcribe_audio(audio_data, mime_type)

    async def transcribe_uploaded_audio(self, audio_data: bytes, mime_type: str, split_by_markers: bool = False) -> List[str]:
        """Transcribe uploaded audio file, optionally splitting by numbered markers."""
        full_transcript = await self.gemma_service.transcribe_audio(audio_data, mime_type)

        if split_by_markers:
            # Split by "Number X." patterns
            segments = re.split(r'(?=Number \d+\.)', full_transcript)
            # Filter out empty segments and clean up
            segments = [seg.strip() for seg in segments if seg.strip()]
            return segments

        return [full_transcript]

    def split_transcript_by_markers(self, transcript: str) -> List[str]:
        """Split a transcript by numbered markers for evaluation."""
        segments = re.split(r'(?=Number \d+\.)', transcript)
        return [seg.strip() for seg in segments if seg.strip()]