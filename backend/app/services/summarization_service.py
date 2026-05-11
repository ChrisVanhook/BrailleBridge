from typing import Optional, Tuple
from .gemma_service import GemmaService

class SummarizationService:
    def __init__(self):
        self.gemma_service = GemmaService()

    async def summarize(self, text: str, mode: str = "balanced") -> Tuple[str, str]:
        """Generate summary based on mode. Returns (summary, source)."""
        return await self.gemma_service.summarize_text(text, mode)

    async def extract_context(self, text: str) -> Optional[dict]:
        """Extract structured context (entities, etc.) - placeholder for future."""
        # For now, this could be integrated with summarization
        # In MVP, entities are extracted separately
        return None