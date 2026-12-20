"""OpenAI API 어댑터(Responses API)."""

from . import known_models
from ..schemas import AdapterInfo, AskRequest, ErrorCode, ModelInfo
from .api_common import ApiAdapter, require_text
from .base import AdapterError, AdapterReply

# 모델 목록에는 글 생성용이 아닌 모델도 섞여 있어 이름으로 걸러낸다.
NON_TEXT = ("embedding", "whisper", "tts", "dall-e", "image", "moderation", "realtime", "audio", "transcribe", "sora")


class OpenAIApiAdapter(ApiAdapter):
    info = AdapterInfo(adapter="openai_api", provider="GPT", label="OpenAI API", access="api", billable=True, can_list_models=True)
    key_env = "OPENAI_API_KEY"
    known_models = known_models.OPENAI
    base_url = "https://api.openai.com"

    async def check(self, model: ModelInfo) -> None:
        await self.request("GET", f"/v1/models/{model.model}")

    async def list_models(self, base_url: str | None = None) -> list[str]:
        data = await self.request("GET", "/v1/models")
        return sorted(m["id"] for m in data.get("data", []) if not any(word in m["id"] for word in NON_TEXT))

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        body = {"model": model.model, "input": request.prompt, "store": False}
        data, warnings = await self.generate(model, "/v1/responses", body, request.options.temperature, body)
        if data.get("status") == "failed":
            message = (data.get("error") or {}).get("message") or ""
            raise AdapterError(ErrorCode.UNKNOWN, f"GPT가 답변을 만들지 못했습니다. {message}".strip())
        parts = [c for item in data.get("output", []) if item.get("type") == "message" for c in item.get("content", [])]
        text = "".join(c.get("text", "") for c in parts if c.get("type") == "output_text")
        refusal = "".join(c.get("refusal", "") for c in parts if c.get("type") == "refusal")
        if refusal:
            warnings.append("모델이 답변을 거절했습니다.")
        reason = (data.get("incomplete_details") or {}).get("reason")
        if data.get("status") == "incomplete":
            warnings.append(f"답변이 끝까지 생성되지 않았습니다. (사유: {reason or '알 수 없음'})")
        usage = data.get("usage") or {}
        return AdapterReply(require_text(text or refusal, reason), usage.get("input_tokens"), usage.get("output_tokens"), warnings=warnings)
