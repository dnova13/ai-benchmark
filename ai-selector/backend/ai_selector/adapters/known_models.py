"""목록을 직접 불러올 수 없을 때 보여줄 모델. 2026-12-20 공식 문서에서 지원 종료 예정이 아닌 것만 옮겼다.

새 모델이 나오거나 지원이 끝나면 여기만 고친다. 버전을 분명히 알 수 있게 별칭은 넣지 않는다.
"""

CLAUDE = (
    "claude-fable-5-2", "claude-fable-5-1", "claude-fable-5",
    "claude-opus-5-5", "claude-opus-5", "claude-opus-4-8", "claude-opus-4-7", "claude-opus-4-6",
    "claude-sonnet-5-5", "claude-sonnet-5", "claude-sonnet-4-6",
    "claude-haiku-5-5", "claude-haiku-4-5-20251001",
)
OPENAI = (
    "gpt-6.3-astra", "gpt-6.2-astra", "gpt-6-astra",
    "gpt-6.2-sol", "gpt-6.1-sol", "gpt-6-sol",
    "gpt-6.1-terra", "gpt-6-luna",
    "gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna",
    "gpt-5.5-pro", "gpt-5.5", "gpt-5.4-pro", "gpt-5.4", "gpt-5.4-mini", "gpt-5.2-pro", "gpt-5.2",
)
GEMINI = (
    "gemini-4-carbon", "gemini-4-neon", "gemini-4-hydrogen", "gemini-helium",
    "gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite",
    "gemini-3.1-pro-preview", "gemini-3.1-flash-lite", "gemini-3-flash-preview", "gemini-2.5-flash-lite",
)
