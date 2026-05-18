from typing import List, Tuple
import re
from .gemma_service import GemmaService

class TranscriptionService:
    def __init__(self):
        self.gemma_service = GemmaService()

    async def transcribe_chunk(self, audio_data: bytes, mime_type: str) -> Tuple[str, str]:
        """Transcribe a single audio chunk."""
        return await self.gemma_service.transcribe_audio(
            audio_data, self._normalize_mime_type(mime_type)
        )

    async def transcribe_uploaded_audio(
        self,
        audio_data: bytes,
        mime_type: str,
        split_by_markers: bool = False
    ) -> Tuple[List[str], str]:
        """Transcribe uploaded audio file, optionally splitting by numbered markers."""
        full_transcript, transcription_source = await self.gemma_service.transcribe_audio(
            audio_data, self._normalize_mime_type(mime_type)
        )

        if split_by_markers:
            # Split by "Number X." patterns
            segments = re.split(r'(?=Number \d+\.)', full_transcript)
            # Filter out empty segments and clean up
            segments = [seg.strip() for seg in segments if seg.strip()]
            return segments, transcription_source

        return [full_transcript], transcription_source

    def split_transcript_by_markers(self, transcript: str) -> List[str]:
        """Split a transcript by numbered markers for evaluation."""
        segments = re.split(r'(?=Number \d+\.)', transcript)
        return [seg.strip() for seg in segments if seg.strip()]

    def _normalize_mime_type(self, mime_type: str) -> str:
        """Map common browser/file MIME aliases to Gemini-supported audio MIME types."""
        mime_type = (mime_type or "audio/webm").lower()
        # Strip codec parameters (e.g. audio/webm;codecs=opus → audio/webm)
        mime_type = mime_type.split(";")[0].strip()
        if mime_type in {"audio/m4a", "audio/x-m4a"}:
            return "audio/mp4"
        return mime_type
