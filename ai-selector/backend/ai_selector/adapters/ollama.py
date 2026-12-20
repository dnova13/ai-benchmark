"""Ollama 어댑터(로컬)."""

import os
from typing import Any

import httpx

from ..schemas import AdapterInfo, AskRequest, ErrorCode, ModelInfo
from .base import Adapter, AdapterError, AdapterReply
from .cli_common import shorten

DEFAULT_URL = "http://127.0.0.1:11434"
URL_ENV = "AI_SELECTOR_OLLAMA_URL"
SLOW_LOAD_SEC = 0.5


def _is_remote(item: dict[str, Any]) -> bool:
    """Ollama 목록에 섞인 클라우드 실행 모델인지 본다."""
    name = item.get("name", "")
    return bool(item.get("remote_host") or item.get("remote_model")) or name.endswith(("-cloud", ":cloud"))


def _full_name(name: str) -> str:
    return name if ":" in name.rsplit("/", 1)[-1] else f"{name}:latest"


class OllamaAdapter(Adapter):
    info = AdapterInfo(adapter="ollama", provider="로컬", access="local", billable=False, can_list_models=True)

    def __init__(self, base_url: str | None = None, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.base_url = (base_url or os.environ.get(URL_ENV) or DEFAULT_URL).rstrip("/")
        self._transport = transport

    async def _request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        try:
            # 로컬 주소가 시스템 프록시를 거치지 않게 trust_env를 끈다.
            async with httpx.AsyncClient(
                base_url=self.base_url, timeout=httpx.Timeout(None, connect=5), trust_env=False, transport=self._transport
            ) as client:
                response = await client.request(method, path, **kwargs)
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise AdapterError(ErrorCode.NOT_RUNNING, f"Ollama에 연결할 수 없습니다. Ollama 앱을 실행한 뒤 다시 시도하세요. (주소: {self.base_url})")
        except httpx.HTTPError as exc:
            raise AdapterError(ErrorCode.UNKNOWN, f"Ollama와 통신이 끊겼습니다. ({type(exc).__name__})")
        try:
            data = response.json()
        except ValueError:
            data = {}
        if response.status_code == 404:
            raise self._missing()
        if not response.is_success or data.get("error"):
            raise AdapterError(ErrorCode.UNKNOWN, f"Ollama 오류: {shorten(str(data.get('error') or response.status_code))}")
        return data

    @staticmethod
    def _missing() -> AdapterError:
        return AdapterError(ErrorCode.MODEL_NOT_FOUND, "이 모델이 PC에 없습니다. 터미널에서 `ollama pull 모델명`으로 받은 뒤 다시 시도하세요.")

    async def list_models(self) -> list[str]:
        data = await self._request("GET", "/api/tags")
        return [m["name"] for m in data.get("models", []) if not _is_remote(m)]

    async def check(self, model: ModelInfo) -> None:
        if _full_name(model.model or "") not in await self.list_models():
            raise self._missing()

    async def prepare(self, model: ModelInfo) -> None:
        await self.check(model)

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        body: dict[str, Any] = {"model": model.model, "prompt": request.prompt, "stream": False}
        if request.options.temperature is not None:
            body["options"] = {"temperature": request.options.temperature}
        data = await self._request("POST", "/api/generate", json=body)
        text = data.get("response") or ""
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
