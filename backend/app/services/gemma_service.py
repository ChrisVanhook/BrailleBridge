import asyncio
import os
from typing import Optional, Dict, Any, Tuple
from ..utils.text_normalization import extract_entities

DEFAULT_SUMMARY_MODEL = "gemma-4-31b-it"
DEFAULT_TRANSCRIPTION_MODEL = "gemini-2.5-flash"
DEFAULT_SUMMARY_FALLBACK_MODEL = "gemma-4-31b-it"
DEFAULT_TRANSCRIPTION_FALLBACK_MODEL = "gemini-2.0-flash"

class GemmaService:
    def __init__(self):
        self.gemma_api_key = os.getenv("GEMMA_API_KEY", "")
        self.gemma_summary_model = os.getenv("GEMMA_SUMMARY_MODEL", DEFAULT_SUMMARY_MODEL)
        self.gemma_transcription_model = os.getenv("GEMMA_TRANSCRIPTION_MODEL", DEFAULT_TRANSCRIPTION_MODEL)
        self.fallback_summary_model = os.getenv("GEMMA_SUMMARY_FALLBACK_MODEL", DEFAULT_SUMMARY_FALLBACK_MODEL)
        self.fallback_transcription_model = os.getenv("GEMMA_TRANSCRIPTION_FALLBACK_MODEL", DEFAULT_TRANSCRIPTION_FALLBACK_MODEL)
        self.request_timeout = 20.0
        self.connect_timeout = 5.0
        self.gemma_client = None
        self.gemma_types = None
        self.gemma_client_initialized = False

    def _log_request(self, action: str, model: str, provider: str = "gemma-sdk") -> None:
        print(f"GemmaService: action={action}, provider={provider}, model={model}, api_key_detected={bool(self.gemma_api_key)}")

    async def _run_in_thread(self, func, *args, **kwargs):
        try:
            return await asyncio.wait_for(
                asyncio.to_thread(func, *args, **kwargs),
                timeout=self.request_timeout,
            )
        except asyncio.TimeoutError:
            raise TimeoutError("GemmaService: request timed out")

    def _extract_response_text(self, response: Any) -> str:
        if response is None:
            return ""
        if hasattr(response, "text") and response.text:
            return response.text.strip()
        return str(response).strip()

    def _ensure_client(self) -> bool:
        if self.gemma_client_initialized:
            return bool(self.gemma_client)

        self.gemma_client_initialized = True
        if not self.gemma_api_key:
            return False

        try:
            from google import genai
            from google.genai import types
            self.gemma_client = genai.Client(api_key=self.gemma_api_key)
            self.gemma_types = types
            return True
        except Exception as e:
            print(f"GemmaService: failed to initialize GenAI client ({type(e).__name__}: {e})")
            self.gemma_client = None
            self.gemma_types = None
            return False

    async def transcribe_audio(self, audio_data: bytes, mime_type: str) -> str:
        """Transcribe audio using Gemini/Gemma SDK or deterministic fallback."""
        if not self._ensure_client():
            print("GemmaService: transcription_source=fallback")
            return self._deterministic_transcription_fallback(audio_data)

        models = [
            self.gemma_transcription_model,
            self.fallback_transcription_model,
        ]

        for model in models:
            if not model:
                continue

            self._log_request("transcribe", model)

            try:
                response = await self._run_in_thread(
                    self.gemma_client.models.generate_content,
                    model=model,
                    contents=[
                        """Transcribe this audio exactly.

Important formatting rules:
- Preserve numbered markers in numeric form.
- If the speaker says "Number one", output "Number 1."
- If the speaker says "Number two", output "Number 2."
- Preserve sentence boundaries and punctuation.
- Return only the transcript text.""",
                        self.gemma_types.Part.from_bytes(
                            data=audio_data,
                            mime_type=mime_type,
                        ),
                    ],
                )

                transcript = self._extract_response_text(response)

                if transcript:
                    print("GemmaService: transcription_source=model")
                    return transcript.strip()

                print(f"GemmaService: transcription returned no text for model {model}")

            except TimeoutError as e:
                print(f"GemmaService: transcription timed out on model {model}: {e}")
            except Exception as e:
                print(
                    f"GemmaService: transcription failed on model {model} "
                    f"({type(e).__name__}: {e})"
                )

        print("GemmaService: transcription_source=fallback")
        return self._deterministic_transcription_fallback(audio_data)

    async def summarize_text(self, text: str, mode: str = "balanced") -> Tuple[str, str]:
        """Summarize text using the Gemini/Gemma SDK or deterministic fallback."""
        if not self._ensure_client():
            print("GemmaService: summarization_source=fallback")
            return self._deterministic_summarization_fallback(text, mode), "deterministic_fallback"

        models = [self.gemma_summary_model, self.fallback_summary_model]
        prompt = self._build_tactile_summary_prompt(text, mode)
        for model in models:
            if not model:
                continue
            self._log_request("summarize", model)
            try:
                response = await self._run_in_thread(
                    self.gemma_client.models.generate_content,
                    model=model,
                    contents=prompt,
                )
                summary = self._extract_response_text(response)
                if summary:
                    source = "gemma" if model == self.gemma_summary_model else "gemini_fallback"
                    print(f"GemmaService: summarization_source={source}")
                    return summary, source
                print(f"GemmaService: summarization returned no text for model {model}")
            except TimeoutError as e:
                print(f"GemmaService: summarization timed out on model {model}: {e}")
            except Exception as e:
                print(f"GemmaService: summarization failed on model {model} ({type(e).__name__}: {repr(e)})")

        print("GemmaService: summarization_source=fallback")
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
        """Classify tone using the Gemini/Gemma SDK or deterministic fallback."""
        if not self.gemma_client:
            return self._deterministic_tone_fallback(text)

        models = [self.gemma_summary_model, self.fallback_summary_model]
        for model in models:
            if not model:
                continue
            self._log_request("classify-tone", model)
            try:
                response = await self._run_in_thread(
                    self.gemma_client.models.generate_content,
                    model=model,
                    contents=f"Classify the tone of this text as one of: neutral, urgent, excited, uncertain, sad. Return JSON with 'label' and 'confidence': {text}",
                    timeout=self.request_timeout,
                )
                response_text = self._extract_response_text(response)
                if response_text:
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
                print(f"GemmaService: tone classification returned no text for model {model}")
            except Exception as e:
                print(f"GemmaService: tone classification failed on model {model} ({type(e).__name__})")

        return self._deterministic_tone_fallback(text)

    async def expand_reply(self, text: str, style: str = "spoken_conversation") -> str:
        """Expand reply text using the Gemini/Gemma SDK or deterministic fallback."""
        if not self.gemma_client:
            return self._deterministic_reply_expansion_fallback(text)

        models = [self.gemma_summary_model, self.fallback_summary_model]
        for model in models:
            if not model:
                continue
            self._log_request("expand-reply", model)
            try:
                response = await self._run_in_thread(
                    self.gemma_client.models.generate_content,
                    model=model,
                    contents=f"Expand this abbreviated reply into full spoken conversation text: {text}",
                )
                expanded = self._extract_response_text(response)
                if expanded:
                    return expanded
                print(f"GemmaService: reply expansion returned no text for model {model}")
            except Exception as e:
                print(f"GemmaService: reply expansion failed on model {model} ({type(e).__name__})")

        return self._deterministic_reply_expansion_fallback(text)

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