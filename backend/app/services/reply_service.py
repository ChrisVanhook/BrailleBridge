from .gemma_service import GemmaService
from typing import Tuple, Optional, Dict, Any

class ReplyService:
    def __init__(self):
        self.gemma_service = GemmaService()

    async def expand_reply(self, input_text: str, style: str = "spoken_conversation", preserve_entities: bool = True, context: Optional[Dict[str, Any]] = None) -> Tuple[str, str]:
        """Expand abbreviated reply text with optional conversation context."""
        return await self.gemma_service.expand_reply(input_text, style, preserve_entities, context)
