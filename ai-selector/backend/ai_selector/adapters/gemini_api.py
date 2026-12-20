"""Gemini API 어댑터."""

from . import known_models
from ..schemas import AdapterInfo, AskRequest, ModelInfo
from .api_common import ApiAdapter, require_text
from .base import AdapterReply


class GeminiApiAdapter(ApiAdapter):
    info = AdapterInfo(adapter="gemini_api", provider="Gemini", label="Gemini API", access="api", billable=True, can_list_models=True)
    key_env = "GEMINI_API_KEY"
    known_models = known_models.GEMINI
    base_url = "https://generativelanguage.googleapis.com"

    def headers(self, key: str) -> dict[str, str]:
        return {"x-goog-api-key": key}

    async def check(self, model: ModelInfo) -> None:
        await self.request("GET", f"/v1beta/models/{model.model}")

    async def list_models(self, base_url: str | None = None) -> list[str]:
        names, token = [], None
        while True:
            params = {"pageSize": 1000, **({"pageToken": token} if token else {})}
            data = await self.request("GET", "/v1beta/models", params=params)
            names += [
                m["name"].removeprefix("models/")
                for m in data.get("models", [])
                if "generateContent" in m.get("supportedGenerationMethods", [])
            ]
            token = data.get("nextPageToken")
            if not token:
                return names

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        config: dict = {}
        body = {"contents": [{"role": "user", "parts": [{"text": request.prompt}]}], "generationConfig": config}
        path = f"/v1beta/models/{model.model}:generateContent"
        data, warnings = await self.generate(model, path, body, request.options.temperature, config)
        candidate = (data.get("candidates") or [{}])[0]
        parts = (candidate.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        reason = candidate.get("finishReason") or (data.get("promptFeedback") or {}).get("blockReason")
        if text and reason == "MAX_TOKENS":
            warnings.append("길이 제한으로 답변이 잘렸습니다.")
        elif text and reason not in (None, "STOP"):
            warnings.append(f"답변이 정상적으로 끝나지 않았습니다. (사유: {reason})")
        usage = data.get("usageMetadata") or {}
        # 다른 회사와 같은 기준이 되도록 생각에 쓴 토큰도 출력에 더한다.
        known = [usage[k] for k in ("candidatesTokenCount", "thoughtsTokenCount") if usage.get(k) is not None]
        return AdapterReply(require_text(text, reason), usage.get("promptTokenCount"), sum(known) if known else None, warnings=warnings)
