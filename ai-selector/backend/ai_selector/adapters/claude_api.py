"""Claude API 어댑터."""

from . import known_models
from ..schemas import AdapterInfo, AskRequest, ModelInfo
from .api_common import ApiAdapter, require_text
from .base import AdapterReply

# Claude API는 출력 한도를 반드시 지정해야 한다.
MAX_TOKENS = 16000


class ClaudeApiAdapter(ApiAdapter):
    info = AdapterInfo(adapter="claude_api", provider="Claude", label="Claude API", access="api", billable=True, can_list_models=True)
    key_env = "ANTHROPIC_API_KEY"
    known_models = known_models.CLAUDE
    base_url = "https://api.anthropic.com"

    def headers(self, key: str) -> dict[str, str]:
        return {"x-api-key": key, "anthropic-version": "2023-06-01"}

    async def check(self, model: ModelInfo) -> None:
        await self.request("GET", f"/v1/models/{model.model}")

    async def list_models(self, base_url: str | None = None) -> list[str]:
        names, after = [], None
        while True:
            params = {"limit": 1000, **({"after_id": after} if after else {})}
            data = await self.request("GET", "/v1/models", params=params)
            names += [m["id"] for m in data.get("data", [])]
            after = data.get("last_id")
            if not data.get("has_more") or not after:
                return names

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        body = {"model": model.model, "max_tokens": MAX_TOKENS, "messages": [{"role": "user", "content": request.prompt}]}
        data, warnings = await self.generate(model, "/v1/messages", body, request.options.temperature, body)
        reason = data.get("stop_reason")
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        if reason == "max_tokens":
            warnings.append(f"출력 한도({MAX_TOKENS}토큰)에 도달해 답변이 잘렸습니다.")
        if reason == "refusal":
            warnings.append("모델이 답변을 거절했습니다.")
        usage = data.get("usage") or {}
        known = [usage[k] for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens") if usage.get(k) is not None]
        return AdapterReply(require_text(text, reason), sum(known) if known else None, usage.get("output_tokens"), warnings=warnings)
