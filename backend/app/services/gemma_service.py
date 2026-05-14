import os
import json
import asyncio
from typing import Dict, Any, Tuple, Union, Optional

DEFAULT_SUMMARY_MODEL = "gemini-1.5-flash"
DEFAULT_TRANSCRIPTION_MODEL = "gemini-1.5-flash"
DEFAULT_SUMMARY_FALLBACK_MODEL = "gemini-2.5-flash"
DEFAULT_TRANSCRIPTION_FALLBACK_MODEL = "gemini-2.5-flash"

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
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None,
            lambda: self.gemma_client.models.generate_content(
                model=model,
                contents=contents,
            ),
        )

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

        models = [self.gemma_summary_model, self.fallback_summary_model]
        prompt = self._build_tactile_summary_prompt(text, mode)

        for model in models:
            if not model:
                continue

            self._log_request("summarize", model)

            try:
                response = await self._run_sdk_generate_content(
                    model=model,
                    contents=prompt,
                )
                summary = self._extract_response_text(response)
                if summary:
                    source = "gemini" if model == self.gemma_summary_model else "gemini_fallback"
                    print(f"GemmaService: summarization_source={source}")
                    return summary, source

                print(f"GemmaService: summarization failed for model {model}, status=empty_response")

            except Exception as e:
                print(f"GemmaService: summarization failed on model {model} ({type(e).__name__}: {e})")

        print("GemmaService: summarization_source=deterministic_fallback")
        return self._deterministic_summarization_fallback(text, mode), "deterministic_fallback"

    def _build_tactile_summary_prompt(self, text: str, mode: str) -> str:
        """Build a prompt for tactile-bandwidth-aware summarization."""
        base_prompt = f"""Summarize the following text for display on a refreshable braille display.

Key requirements:
- Preserve names, dates, times, locations, room numbers, urgent instructions, and action items
- Be concise and readable for tactile reading
- Do not simply truncate - create coherent summaries
- Focus on actionable information and key details

Text to summarize: {text}

Mode: {mode} (compact=very brief, balanced=moderate detail, verbose=more detail)

Summary:"""

        if mode == "compact":
            return base_prompt + " (Keep under 50 characters if possible)"
        elif mode == "balanced":
            return base_prompt + " (Keep under 100 characters if possible)"
        else:  # verbose
            return base_prompt + " (Keep under 200 characters if possible)"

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

        for model in models:
            if not model:
                continue

            self._log_request("classify-tone", model)
            try:
                response = await self._run_sdk_generate_content(
                    model=model,
                    contents=prompt,
                )
                response_text = self._extract_response_text(response)

                if response_text:
                    return self._parse_tone_response(response_text)

                print(
                    "GemmaService: tone classification failed "
                    f"model={model}, status=empty_response, response_text={str(response)[:500]}"
                )
            except Exception as e:
                print(f"GemmaService: tone classification failed model={model}, error={type(e).__name__}: {e}")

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
        """Expand reply text using the Gemini SDK or deterministic fallback."""
        if not self._ensure_client():
            print("GemmaService: reply_expansion_source=deterministic_fallback")
            return self._deterministic_reply_expansion_fallback(text), "deterministic_fallback"

        models = [self.gemma_summary_model, self.fallback_summary_model]
        entity_instruction = (
            "Preserve names, dates, times, locations, room numbers, and numbers exactly."
            if preserve_entities
            else "Keep the same meaning."
        )
        context_block = self._build_reply_context_block(context)
        prompt = f"""Expand this abbreviated plaintext reply into natural spoken conversation.

Style: {style}
{context_block}
Important:
- The shorthand reply is authored by the deafblind user.
- It is a response to the most recent incoming message.
- Use first person for the user's commitments/actions.
- Do not convert the reply into instructions directed at the user.
- Preserve names, dates, times, room numbers, phone numbers, and locations.
{entity_instruction}
Return only the expanded reply text.

Reply: {text}"""

        for model in models:
            if not model:
                continue

            self._log_request("expand-reply", model)

            try:
                response = await self._run_sdk_generate_content(
                    model=model,
                    contents=prompt,
                )
                expanded = self._extract_response_text(response)
                if expanded:
                    source = "gemini" if model == self.gemma_summary_model else "gemini_fallback"
                    print(f"GemmaService: reply_expansion_source={source}")
                    return expanded, source

                print(f"GemmaService: reply expansion failed for model {model}, status=empty_response")

            except Exception as e:
                print(f"GemmaService: reply expansion failed on model {model} ({type(e).__name__}: {e})")

        print("GemmaService: reply_expansion_source=deterministic_fallback")
        return self._deterministic_reply_expansion_fallback(text), "deterministic_fallback"

    def _build_reply_context_block(self, context: Optional[Dict[str, Any]]) -> str:
        """Build a compact optional context block for reply expansion."""
        if not context:
            return ""

        lines = ["Recent context:"]
        recent_incoming = str(context.get("recent_incoming") or "").strip()
        recent_braille_output = str(context.get("recent_braille_output") or "").strip()
        recent_entries = context.get("recent_entries")

        if recent_incoming:
            lines.append(f"recent_incoming: {recent_incoming}")
        if recent_braille_output:
            lines.append(f"recent_braille_output: {recent_braille_output}")
        if isinstance(recent_entries, list) and recent_entries:
            compact_entries = []
            for entry in recent_entries[:4]:
                if not isinstance(entry, dict):
                    continue
                entry_type = str(entry.get("type") or "entry").strip()
                entry_text = str(entry.get("text") or "").strip()
                typed_reply = str(entry.get("typed_reply") or "").strip()
                if not entry_text and not typed_reply:
                    continue
                if typed_reply:
                    compact_entries.append(f"- {entry_type}: {entry_text} (typed: {typed_reply})")
                else:
                    compact_entries.append(f"- {entry_type}: {entry_text}")
            if compact_entries:
                lines.append("recent_entries:")
                lines.extend(compact_entries)

        return "\n".join(lines) + "\n" if len(lines) > 1 else ""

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
