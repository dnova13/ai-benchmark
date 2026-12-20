"""OpenAI 호환 API를 제공하는 로컬 서버 어댑터: LM Studio, vLLM, llama.cpp 등."""

from typing import Any

import httpx
from pydantic import SecretStr

from ..schemas import AdapterInfo, AskRequest, ErrorCode, ModelInfo
from .base import AdapterError, AdapterReply
from .local_common import LocalServerAdapter


class OpenAICompatibleAdapter(LocalServerAdapter):
    missing_hint = "그 서버에서 모델을 받거나 불러온 뒤 다시 시도하세요."

    def __init__(self, adapter: str, label: str, default_url: str, transport: httpx.AsyncBaseTransport | None = None) -> None:
        super().__init__(transport)
        self.info = AdapterInfo(
            adapter=adapter, provider="로컬", label=label, access="local", billable=False, can_list_models=True, default_url=default_url
        )

    async def list_models(self, base_url: str | None = None, api_key: SecretStr | None = None) -> list[str]:
        items = await self.request_list(base_url, "/v1/models", "data", api_key)
        return [m["id"] for m in items if "embed" not in m["id"].lower()]

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        body: dict[str, Any] = {
            "model": model.model, "messages": [{"role": "user", "content": request.prompt}],
            "stream_options": {"include_usage": True},  # 스트리밍에서는 요청해야 토큰 수를 알려준다.
        }
        if request.options.temperature is not None:
            body["temperature"] = request.options.temperature
        parts, reason, usage, timings = [], None, {}, {}
        async for data in self.stream(model.base_url, "/v1/chat/completions", model.api_key, body):
            choice = (data.get("choices") or [{}])[0]
            parts.append((choice.get("delta") or choice.get("message") or {}).get("content") or "")
            reason = choice.get("finish_reason") or reason
            usage, timings = data.get("usage") or usage, data.get("timings") or timings
        text = "".join(parts)
        if not text:
            raise AdapterError(ErrorCode.UNKNOWN, "모델이 빈 답변을 보냈습니다.")
        warnings = ["길이 제한으로 답변이 잘렸습니다."] if reason == "length" else []
        # 생성 속도는 서버가 직접 알려줄 때만 쓴다(llama.cpp). 전체 시간으로 추정하지 않는다.
        speed = timings.get("predicted_per_second")
        return AdapterReply(text, usage.get("prompt_tokens"), usage.get("completion_tokens"), round(speed, 2) if speed else None, warnings)
