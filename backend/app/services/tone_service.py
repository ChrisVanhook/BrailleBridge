from typing import Dict, Any
from .gemma_service import GemmaService

class ToneService:
    ALLOWED_LABELS = ["neutral", "urgent", "excited", "uncertain", "sad"]
    PREFIXES = {
        "neutral": "",
        "urgent": "URG",
        "excited": "EXC",
        "uncertain": "UNC",
        "sad": "SAD"
    }

    def __init__(self):
        self.gemma_service = GemmaService()

    async def classify_tone(self, text: str) -> Dict[str, Any]:
        """Classify tone and return structured result."""
        result = await self.gemma_service.classify_tone(text)

        # Ensure label is allowed
        label = result.get("label", "neutral")
        if label not in self.ALLOWED_LABELS:
            label = "neutral"
            result["confidence"] = 0.5  # Low confidence for unknown

        result["label"] = label
        result["display_prefix"] = self.PREFIXES.get(label, "")
        return result

    def should_display_tone(self, tone_result: Dict[str, Any], threshold: float = 0.65, enabled: bool = True) -> bool:
        """Determine if tone should be displayed based on rules."""
        if not enabled:
            return False
        label = tone_result.get("label", "neutral")
        confidence = tone_result.get("confidence", 0.0)
        return label != "neutral" and confidence >= threshold