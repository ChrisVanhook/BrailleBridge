from .gemma_service import GemmaService

class ReplyService:
    def __init__(self):
        self.gemma_service = GemmaService()

    async def expand_reply(self, input_text: str, style: str = "spoken_conversation", preserve_entities: bool = True) -> str:
        """Expand abbreviated reply text."""
        return await self.gemma_service.expand_reply(input_text, style)