"""등록 가능한 어댑터 목록. 새 어댑터는 여기에 한 줄 추가한다."""

from .antigravity_cli import AntigravityCliAdapter
from .base import Adapter, AdapterError, AdapterReply
from .claude_api import ClaudeApiAdapter
from .claude_cli import ClaudeCliAdapter
from .codex_cli import CodexCliAdapter
from .gemini_api import GeminiApiAdapter
from .ollama import OllamaAdapter
from .openai_api import OpenAIApiAdapter

__all__ = ["Adapter", "AdapterError", "AdapterReply", "default_adapters"]


def default_adapters() -> list[Adapter]:
    return [
        ClaudeCliAdapter(),
        CodexCliAdapter(),
        AntigravityCliAdapter(),
        ClaudeApiAdapter(),
        OpenAIApiAdapter(),
        GeminiApiAdapter(),
        OllamaAdapter(),
    ]
