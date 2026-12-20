"""등록 가능한 어댑터 목록. 새 어댑터는 여기에 한 줄 추가한다."""

from .antigravity_cli import AntigravityCliAdapter
from .base import Adapter, AdapterError, AdapterReply
from .claude_api import ClaudeApiAdapter
from .claude_cli import ClaudeCliAdapter
from .codex_cli import CodexCliAdapter
from .gemini_api import GeminiApiAdapter
from .ollama import OllamaAdapter
from .openai_api import OpenAIApiAdapter
from .openai_compatible import OpenAICompatibleAdapter

__all__ = ["Adapter", "AdapterError", "AdapterReply", "default_adapters"]


# OpenAI 호환 서버: (id, 표시 이름, 기본 주소). 기본 주소는 2026-12-20 공식 문서와 소스 기준이다.
OPENAI_COMPATIBLE = [
    ("lm_studio", "LM Studio", "http://127.0.0.1:1234"),
    ("llama_cpp", "llama.cpp", "http://127.0.0.1:9931"),  # 예전 버전은 8080
    ("vllm", "vLLM", "http://127.0.0.1:8000"),
    ("jan", "Jan", "http://127.0.0.1:1337"),
    ("gpt4all", "GPT4All", "http://127.0.0.1:4891"),
    ("koboldcpp", "KoboldCpp", "http://127.0.0.1:5001"),
    ("localai", "LocalAI", "http://127.0.0.1:8080"),
    ("text_generation_webui", "Text Generation WebUI", "http://127.0.0.1:5000"),
    ("sglang", "SGLang", "http://127.0.0.1:30000"),
    ("mlx_lm", "MLX LM", "http://127.0.0.1:8080"),
    ("docker_model_runner", "Docker Model Runner", "http://127.0.0.1:12434/engines"),
    ("openai_compatible", "기타 (OpenAI 호환)", "http://127.0.0.1:8000"),
]


def default_adapters() -> list[Adapter]:
    return [
        ClaudeCliAdapter(),
        CodexCliAdapter(),
        AntigravityCliAdapter(),
        ClaudeApiAdapter(),
        OpenAIApiAdapter(),
        GeminiApiAdapter(),
        OllamaAdapter(),
        *(OpenAICompatibleAdapter(*server) for server in OPENAI_COMPATIBLE),
    ]
