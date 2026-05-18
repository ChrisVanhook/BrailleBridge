import os
import json
import asyncio
from typing import Dict, Any, List, Tuple, Union, Optional

DEFAULT_SUMMARY_MODEL = "gemma-4-31b-it"
DEFAULT_TRANSCRIPTION_MODEL = "gemini-2.5-flash"
DEFAULT_SUMMARY_FALLBACK_MODEL = "gemini-2.5-flash"
DEFAULT_TRANSCRIPTION_FALLBACK_MODEL = "gemini-1.5-flash"

class GemmaService:
    def __init__(self):
        self.gemma_api_key = os.getenv("GEMMA_API_KEY", "")
        self.gemma_summary_model = os.getenv("GEMMA_SUMMARY_MODEL", DEFAULT_SUMMARY_MODEL)
        self.gemma_transcription_model = os.getenv("GEMMA_TRANSCRIPTION_MODEL", DEFAULT_TRANSCRIPTION_MODEL)
        self.fallback_summary_model = os.getenv("GEMMA_SUMMARY_FALLBACK_MODEL", DEFAULT_SUMMARY_FALLBACK_MODEL)
        self.fallback_transcription_model = os.getenv("GEMMA_TRANSCRIPTION_FALLBACK_MODEL", DEFAULT_TRANSCRIPTION_FALLBACK_MODEL)
        self.request_timeout = 20.0
        self.gemma_client = None
        self.genai_types = None
        self._transcription_source = None
        self._client_unavailable_reason = None

    def _log_request(self, action: str, model: str, provider: str = "gemini-sdk") -> None:
        print(f"GemmaService: action={action}, provider={provider}, model={model}, api_key_detected={bool(self.gemma_api_key)}")

    def _ensure_client(self) -> bool:
        if not self.gemma_api_key:
            self._client_unavailable_reason = "missing_api_key"
            return False

        if self.gemma_client is None:
            try:
                from google import genai
                from google.genai import types

                self.gemma_client = genai.Client(api_key=self.gemma_api_key)
                self.genai_types = types
                self._client_unavailable_reason = None
            except Exception as exc:
                self._client_unavailable_reason = f"sdk_unavailable:{type(exc).__name__}"
                print(f"GemmaService: sdk unavailable ({type(exc).__name__}: {exc})")
                return False

        return bool(self.gemma_api_key)

    async def _run_sdk_generate_content(self, model: str, contents):
        """Run Gemini SDK generate_content without blocking the event loop.

        Keep all model calls on the official SDK path. This mirrors the working
        call pattern used by expand_reply and avoids drifting back to direct HTTP
        or Ollama-style local calls when this file is regenerated.
        """
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            lambda: self.gemma_client.models.generate_content(
                model=model,
                contents=contents,
            ),
        )

    async def _generate_text_with_sdk(
        self,
        *,
        action: str,
        models: List[str],
        contents,
        primary_model: str,
        source_prefix: str,
    ) -> Tuple[str, str]:
        """Generate text using the Gemini SDK and return (text, source).

        This is the shared SDK implementation used by summarize_text,
        classify_tone, and expand_reply. It intentionally follows the same SDK
        method shape as expand_reply:

            await self._run_sdk_generate_content(model=model, contents=prompt)

        Source values are:
        - "gemini" for the configured primary model
        - "gemini_fallback" for the configured fallback model
        """
        for model in models:
            if not model:
                continue

            self._log_request(action, model)

            try:
                response = await self._run_sdk_generate_content(
                    model=model,
                    contents=contents,
                )
                response_text = self._extract_response_text(response)
                if response_text:
                    source = "gemini" if model == primary_model else "gemini_fallback"
                    print(f"GemmaService: {source_prefix}_source={source}")
                    return response_text, source

                print(f"GemmaService: {source_prefix} failed for model {model}, status=empty_response")

            except Exception as e:
                print(f"GemmaService: {source_prefix} failed on model {model} ({type(e).__name__}: {e})")

        return "", ""

    def _make_audio_part(self, audio_data: bytes, mime_type: str):
        if self.genai_types is None:
            raise RuntimeError("Gemini SDK types are not initialized")
        return self.genai_types.Part.from_bytes(data=audio_data, mime_type=mime_type)

    def _extract_response_text(self, response) -> str:
        text = getattr(response, "text", None)
        if text:
            return text.strip()

        extracted = ""
        for candidate in getattr(response, "candidates", []) or []:
            content = getattr(candidate, "content", None)
            for part in getattr(content, "parts", []) or []:
                part_text = getattr(part, "text", None)
                if part_text:
                    extracted += part_text
        return extracted.strip()

    def _exception_status_code(self, exc: Exception) -> Union[str, int]:
        for attr in ("code", "status_code", "status"):
            value = getattr(exc, attr, None)
            if value:
                return value
        return type(exc).__name__

    def _log_transcription_failure(
        self,
        model: str,
        status_code: Union[str, int],
        response_text: str,
        mime_type: str,
        audio_byte_length: int,
    ) -> None:
        truncated_response = response_text.replace("\n", " ")[:500]
        print(
            "GemmaService: transcription failed "
            f"model={model}, status={status_code}, mime_type={mime_type}, "
            f"audio_byte_length={audio_byte_length}, response_text={truncated_response}"
        )

    def _log_transcription_unavailable_fallback(self, mime_type: str, audio_byte_length: int) -> None:
        reason = self._client_unavailable_reason or "client_unavailable"
        print(
            "GemmaService: transcription_source=deterministic_fallback "
            f"reason={reason}, "
            f"mime_type={mime_type}, audio_byte_length={audio_byte_length}"
        )

    async def transcribe_audio(self, audio_data: bytes, mime_type: str) -> Tuple[str, str]:
        """Transcribe audio using the Gemini SDK or deterministic fallback."""
        self._transcription_source = None
        audio_byte_length = len(audio_data)

        if not self._ensure_client():
            source = "deterministic_fallback"
            self._transcription_source = source
            self._log_transcription_unavailable_fallback(mime_type, audio_byte_length)
            return self._deterministic_transcription_fallback(audio_data), source

        models = [
            self.gemma_transcription_model,
            self.fallback_transcription_model,
        ]

        for model in models:
            if not model:
                continue

            self._log_request("transcribe", model)

            try:
                prompt = """Transcribe this audio exactly.

Important formatting rules:
- If the audio contains no clear speech, return exactly: NO_SPEECH_DETECTED
- Do not invent speech.
- Do not generate example numbered lists.
- Return only words actually spoken.
- Preserve numbered markers in numeric form.
- If the speaker says "Number one", output "Number 1."
- If the speaker says "Number two", output "Number 2."
- Preserve sentence boundaries and punctuation.
- Return only the transcript text."""

                response = await self._run_sdk_generate_content(
                    model,
                    [prompt, self._make_audio_part(audio_data, mime_type)],
                )
                transcript = self._extract_response_text(response)
                if transcript:
                    source = "gemini" if model == self.gemma_transcription_model else "gemini_fallback"
                    self._transcription_source = source
                    print(f"GemmaService: transcription_source={source}")
                    return transcript, source

                self._log_transcription_failure(
                    model,
                    "empty_response",
                    str(response),
                    mime_type,
                    audio_byte_length,
                )

            except Exception as e:
                self._log_transcription_failure(
                    model,
                    self._exception_status_code(e),
                    str(e),
                    mime_type,
                    audio_byte_length,
                )

        source = "deterministic_fallback"
        self._transcription_source = source
        print("GemmaService: transcription_source=deterministic_fallback")
        return self._deterministic_transcription_fallback(audio_data), source

    async def summarize_text(self, text: str, mode: str = "balanced") -> Tuple[str, str]:
        """Summarize text using the Gemini SDK or deterministic fallback."""
        if not self._ensure_client():
            print("GemmaService: summarization_source=deterministic_fallback")
            return self._deterministic_summarization_fallback(text, mode), "deterministic_fallback"

        summary, source = await self._generate_text_with_sdk(
            action="summarize",
            models=[self.gemma_summary_model, self.fallback_summary_model],
            contents=self._build_tactile_summary_prompt(text, mode),
            primary_model=self.gemma_summary_model,
            source_prefix="summarization",
        )
        if summary:
            return summary, source

        print("GemmaService: summarization_source=deterministic_fallback")
        return self._deterministic_summarization_fallback(text, mode), "deterministic_fallback"

    def _build_tactile_summary_prompt(self, text: str, mode: str) -> str:
        """Build a prompt for tactile-bandwidth-aware summarization."""
        length_guidance = {
            "compact": "Use the shortest complete version possible, but do not remove critical entities.",
            "balanced": "Use a concise but complete version. Prefer clarity over extreme brevity.",
            "verbose": "Preserve most details while improving readability for tactile display.",
        }.get(mode, "Use a concise but complete version. Prefer clarity over extreme brevity.")

        return f"""You are preparing incoming speech for a deafblind user reading on a refreshable braille display.

    This is not a generic summary. It is an accessibility-critical tactile reading output.

    Goal:
    Compress the message only enough to make it efficient to read by touch while preserving all information needed for the user to act, respond, navigate, arrive, call back, bring items, or remember commitments.

    Audience:
    - The reader may rely on this braille output as their only access to the spoken message.
    - Do not remove details that would change what the user can do next.

    Must preserve exactly when present:
    - names and titles
    - dates and days
    - times
    - phone numbers and callback numbers
    - addresses, locations, buildings, floors, and room numbers
    - appointment details
    - deadlines
    - prices or quantities
    - medication, medical, legal, financial, or safety details
    - urgent instructions
    - action items
    - required items to bring
    - negations such as not, do not, cannot, cancelled, delayed, changed

    Style:
    - Use clear, direct sentences.
    - Keep entities and numbers exact.
    - Remove filler, greetings, repetition, and small talk.
    - Do not invent details.
    - Do not simply truncate.
    - If the text is already short, keep it mostly unchanged.
    - If unsure whether a detail matters, preserve it.

    Mode: {mode}
    Length guidance: {length_guidance}

    Incoming speech:
    {text}

    Braille display output:"""

    async def classify_tone(self, text: str) -> Dict[str, Any]:
        """Classify tone using the Gemini SDK or deterministic fallback."""
        if not self._ensure_client():
            return self._deterministic_tone_fallback(text)

        models = [self.gemma_summary_model, self.fallback_summary_model]
        prompt = f"""Classify the tone of this text for an accessibility display.

Allowed labels: neutral, urgent, excited, uncertain, sad.
Return only JSON with this shape:
{{"label":"neutral","confidence":0.9}}

Text: {text}"""

        response_text, _source = await self._generate_text_with_sdk(
            action="classify-tone",
            models=models,
            contents=prompt,
            primary_model=self.gemma_summary_model,
            source_prefix="tone_classification",
        )
        if response_text:
            return self._parse_tone_response(response_text)

        return self._deterministic_tone_fallback(text)

    def _parse_tone_response(self, response_text: str) -> Dict[str, Any]:
        cleaned = response_text.strip()
        if cleaned.startswith("```"):
            cleaned = cleaned.strip("`")
            cleaned = cleaned.removeprefix("json").strip()

        try:
            parsed = json.loads(cleaned)
            label = str(parsed.get("label", "neutral")).lower()
            confidence = float(parsed.get("confidence", 0.5))
            return {"label": label, "confidence": confidence}
        except (json.JSONDecodeError, TypeError, ValueError):
            lowered = response_text.lower()
            if "urgent" in lowered:
                return {"label": "urgent", "confidence": 0.8}
            if "excited" in lowered:
                return {"label": "excited", "confidence": 0.8}
            if "uncertain" in lowered:
                return {"label": "uncertain", "confidence": 0.8}
            if "sad" in lowered:
                return {"label": "sad", "confidence": 0.8}
            return {"label": "neutral", "confidence": 0.9}

    async def expand_reply(
        self,
        text: str,
        style: str = "spoken_conversation",
        preserve_entities: bool = True,
        context: Optional[Dict[str, Any]] = None,
    ) -> Tuple[str, str]:
        """Expand reply text using the Gemini SDK or deterministic fallback.
        
        Args:
            text: The abbreviated reply text to expand
            style: The speaking style (e.g., 'spoken_conversation')
            preserve_entities: Whether to preserve names, dates, times, etc.
            context: Optional conversation context dict with 'recent_incoming' and/or 'recent_braille_output' keys
        """
        if not self._ensure_client():
            print("GemmaService: reply_expansion_source=deterministic_fallback")
            return self._deterministic_reply_expansion_fallback(text), "deterministic_fallback"

        models = [self.gemma_summary_model, self.fallback_summary_model]
        entity_instruction = (
            "Preserve names, dates, times, locations, room numbers, and numbers exactly."
            if preserve_entities
            else "Keep the same meaning."
        )
        
        context_section = ""
        if context:
            if context.get("recent_incoming"):
                context_section += f"Recent incoming message: {context['recent_incoming']}\n"
            if context.get("recent_braille_output"):
                context_section += f"Context from incoming message: {context['recent_braille_output']}\n"
        
        prompt = f"""You are expanding a shorthand reply authored by the deafblind user.
The reply is being sent as a response to the most recent incoming message.
Use first person for the user's commitments, actions, and availability.
Do not rewrite the reply as instructions directed at the user.
Use the conversation context only to resolve references and understand intent.

Style: {style}
{entity_instruction}
Return only the expanded reply text.
"""
        
        if context_section:
            prompt += f"\n{context_section}"
        
        prompt += f"\nReply: {text}"

        expanded, source = await self._generate_text_with_sdk(
            action="expand-reply",
            models=models,
            contents=prompt,
            primary_model=self.gemma_summary_model,
            source_prefix="reply_expansion",
        )
        if expanded:
            return expanded, source

        print("GemmaService: reply_expansion_source=deterministic_fallback")
        return self._deterministic_reply_expansion_fallback(text), "deterministic_fallback"

    def _deterministic_transcription_fallback(self, audio_data: bytes) -> str:
        """Deterministic fallback for transcription when APIs unavailable."""
        # For demo purposes, return a placeholder
        return "This is a demo transcription. Please configure Gemma API for real transcription."

    def _deterministic_summarization_fallback(self, text: str, mode: str) -> str:
        """Deterministic fallback for summarization - improved to not arbitrarily truncate."""
        from ..utils.text_normalization import extract_entities

        entities = extract_entities(text)
        words = text.split()

        if mode == "compact":
            # For compact mode, extract key information without truncation
            key_parts = []

            # Add names, times, locations first
            if entities.names:
                key_parts.extend(entities.names[:2])  # Up to 2 names
            if entities.times:
                key_parts.extend(entities.times[:1])  # Up to 1 time
            if entities.locations:
                key_parts.extend(entities.locations[:1])  # Up to 1 location
            if entities.action_items:
                key_parts.extend(entities.action_items[:1])  # Up to 1 action

            # If we have key entities, use them as the summary
            if key_parts:
                return " ".join(key_parts)

            # Otherwise, take first meaningful sentence fragment
            if len(words) > 3:
                return " ".join(words[:min(8, len(words)//2)])
            return text

        elif mode == "balanced":
            # For balanced mode, try to preserve coherence
            if len(words) <= 20:
                return text  # Don't summarize short text

            # Extract first sentence or meaningful chunk
            sentences = text.split('.')
            if len(sentences) > 1 and len(sentences[0].split()) > 5:
                first_sentence = sentences[0].strip()
                if len(first_sentence.split()) <= 15:
                    return first_sentence

            # Fallback to word-based extraction with key entities
            summary_words = words[:12]

            # Ensure key entities are included if not already present
            additional_parts = []
            if entities.names and not any(name.lower() in " ".join(summary_words).lower() for name in entities.names):
                additional_parts.extend(entities.names[:1])
            if entities.times and not any(time.lower() in " ".join(summary_words).lower() for time in entities.times):
                additional_parts.extend(entities.times[:1])
            if entities.locations and not any(loc.lower() in " ".join(summary_words).lower() for loc in entities.locations):
                additional_parts.extend(entities.locations[:1])

            result = " ".join(summary_words + additional_parts)
            return result if len(result.split()) > 3 else text

        # verbose mode - return original text
        return text

    def _deterministic_tone_fallback(self, text: str) -> Dict[str, Any]:
        """Deterministic fallback for tone classification."""
        text_lower = text.lower()
        if "urgent" in text_lower or "now" in text_lower or "immediately" in text_lower:
            return {"label": "urgent", "confidence": 0.8}
        elif "excited" in text_lower or "great" in text_lower or "wonderful" in text_lower:
            return {"label": "excited", "confidence": 0.8}
        elif "not sure" in text_lower or "maybe" in text_lower or "perhaps" in text_lower:
            return {"label": "uncertain", "confidence": 0.8}
        elif "sorry" in text_lower or "unfortunately" in text_lower or "cancelled" in text_lower:
            return {"label": "sad", "confidence": 0.8}
        else:
            return {"label": "neutral", "confidence": 0.9}

    def _deterministic_reply_expansion_fallback(self, text: str) -> str:
        """Deterministic fallback for reply expansion."""
        # Capitalize first letter and add punctuation
        if text:
            result = text[0].upper() + text[1:]
            if not result.endswith((".", "!", "?")):
                result += "."

            # Capitalize proper names (Dr. Lee, etc.)
            import re
            result = re.sub(r'\bdr\.?\s+([a-z])', lambda m: f"Dr. {m.group(1).upper()}", result, flags=re.IGNORECASE)

            return result
        return text
