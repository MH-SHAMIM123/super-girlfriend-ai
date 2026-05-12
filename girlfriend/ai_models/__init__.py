"""AI provider bridges and routing for Super Girlfriend."""

from girlfriend.ai_models.claude_bridge import ClaudeBridge
from girlfriend.ai_models.fallback_handler import FallbackHandler
from girlfriend.ai_models.gemini_bridge import GeminiBridge
from girlfriend.ai_models.local_llm_bridge import LocalLLMBridge
from girlfriend.ai_models.model_router import ModelRouter, RouterResult
from girlfriend.ai_models.openai_bridge import OpenAIBridge

__all__ = [
    "ClaudeBridge",
    "FallbackHandler",
    "GeminiBridge",
    "LocalLLMBridge",
    "ModelRouter",
    "OpenAIBridge",
    "RouterResult",
]
