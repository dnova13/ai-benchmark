"""Ollama 어댑터(로컬)."""

import os
from typing import Any

import httpx
from pydantic import SecretStr

from ..schemas import AdapterInfo, AskRequest, ErrorCode, ModelInfo
from .base import AdapterError, AdapterReply
from .local_common import LocalServerAdapter

DEFAULT_URL = "http://127.0.0.1:11434"
URL_ENV = "AI_SELECTOR_OLLAMA_URL"
SLOW_LOAD_SEC = 0.5


def _is_remote(item: dict[str, Any]) -> bool:
    """Ollama 목록에 섞인 클라우드 실행 모델인지 본다."""
    name = item.get("name", "")
    return bool(item.get("remote_host") or item.get("remote_model")) or name.endswith(("-cloud", ":cloud"))


class OllamaAdapter(LocalServerAdapter):
    missing_hint = "그 서버에서 `ollama pull 모델명`으로 받은 뒤 다시 시도하세요."

    def __init__(self, default_url: str | None = None, transport: httpx.AsyncBaseTransport | None = None) -> None:
        super().__init__(transport)
        self.info = AdapterInfo(
            adapter="ollama", provider="로컬", label="Ollama", access="local", billable=False, can_list_models=True,
            default_url=default_url or os.environ.get(URL_ENV) or DEFAULT_URL,
        )

    def full_name(self, name: str) -> str:
        return name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"

    async def list_models(self, base_url: str | None = None, api_key: SecretStr | None = None) -> list[str]:
        return [m["name"] for m in await self.request_list(base_url, "/api/tags", "models", api_key) if not _is_remote(m)]

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        body: dict[str, Any] = {"model": model.model, "prompt": request.prompt}
        if request.options.temperature is not None:
            body["options"] = {"temperature": request.options.temperature}
        parts, data = [], {}
        # 생각하는 내용(thinking)도 조각으로 오지만 답변에는 넣지 않는다. 통계는 마지막 조각에 들어 있다.
        async for data in self.stream(model.base_url, "/api/generate", model.api_key, body):
            parts.append(data.get("response") or "")
        text = "".join(parts)
        if not text:
            raise AdapterError(ErrorCode.UNKNOWN, "모델이 빈 답변을 보냈습니다.")
        warnings = []
        load_sec = (data.get("load_duration") or 0) / 1e9
        if load_sec >= SLOW_LOAD_SEC:
            warnings.append(f"소요 시간에 모델을 메모리에 올리는 시간 {load_sec:.1f}초가 들어 있습니다.")
        if data.get("done_reason") == "length":
            warnings.append("길이 제한으로 답변이 잘렸습니다.")
        count, duration = data.get("eval_count"), data.get("eval_duration")
        speed = round(count / (duration / 1e9), 2) if count and duration else None
        return AdapterReply(text, data.get("prompt_eval_count"), count, speed, warnings)
