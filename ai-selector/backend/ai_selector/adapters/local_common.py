"""로컬 AI 서버 공통: 주소 처리, HTTP 호출, 오류 변환."""

import json
from abc import abstractmethod
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx
from pydantic import SecretStr

from ..schemas import ErrorCode, ModelInfo
from .base import Adapter, AdapterError
from .cli_common import shorten

# 504는 일반적인 중간 서버, 524는 Cloudflare가 기다리다 포기했다는 뜻이다.
GATEWAY_TIMEOUTS = (504, 524)


async def _lines(response: httpx.Response) -> AsyncIterator[str]:
    """JSON 줄과 SSE의 data만 골라낸다.

    httpx의 aiter_lines는 답변 속 특수 줄바꿈 문자(U+2028 등)에서도 줄을 나눠 쓰지 않는다.
    """
    buffer = b""
    async for chunk in response.aiter_bytes():
        *complete, buffer = (buffer + chunk).split(b"\n")
        for raw in complete:
            if text := _payload(raw):
                yield text
    if text := _payload(buffer):
        yield text


def _payload(raw: bytes) -> str:
    text = raw.decode("utf-8", "replace").strip()
    if text.startswith("data:"):
        return text[5:].strip()
    return text if text.startswith("{") else ""  # SSE의 주석, event, id 줄은 버린다.


class LocalServerAdapter(Adapter):
    """모델마다 서버 주소를 다르게 쓸 수 있다. 주소가 없으면 기본 주소를 쓴다."""

    missing_hint: str

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport

    def url(self, base_url: str | None) -> str:
        # 설명서의 주소를 그대로 붙여넣어도 되도록 끝의 /v1은 뗀다.
        return (base_url or self.info.default_url or "").rstrip("/").removesuffix("/v1")

    @asynccontextmanager
    async def _open(self, base_url: str | None, method: str, path: str, api_key: SecretStr | None, **kwargs: Any) -> AsyncIterator[httpx.Response]:
        url, label = self.url(base_url), self.info.label
        headers = {"authorization": f"Bearer {api_key.get_secret_value()}"} if api_key else {}
        try:
            # 로컬 주소가 시스템 프록시를 거치지 않게 trust_env를 끈다.
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(None, connect=5), trust_env=False, transport=self._transport
            ) as client:
                async with client.stream(method, url + path, headers=headers, **kwargs) as response:
                    yield response
        except (httpx.ConnectError, httpx.ConnectTimeout):
            raise AdapterError(ErrorCode.NOT_RUNNING, f"{label}에 연결할 수 없습니다. 서버가 켜져 있는지, 주소가 맞는지 확인하세요. (주소: {url})")
        except httpx.HTTPError as exc:
            raise AdapterError(ErrorCode.UNKNOWN, f"{label}와(과) 통신이 끊겼습니다. ({type(exc).__name__})")

    async def _read(self, response: httpx.Response, base_url: str | None, api_key: SecretStr | None) -> dict[str, Any]:
        """응답 전체를 읽는다. 실패한 응답이면 AdapterError를 던진다."""
        await response.aread()
        try:
            data = response.json()
        except ValueError:
            data = {}
        data = data if isinstance(data, dict) else {}
        if response.is_success and not data.get("error"):
            return data
        url, status = self.url(base_url), response.status_code
        # 403은 엉뚱한 프로그램도 돌려준다(예: macOS AirPlay의 5000번 포트). 401만 키 문제로 본다.
        if status == 401:
            raise AdapterError(ErrorCode.NO_API_KEY, f"{'서버가 API 키를 거부했습니다. 키를 확인하세요.' if api_key else '이 서버는 API 키가 필요합니다. API 키를 입력하세요.'} (주소: {url})")
        if status == 404 and response.request.method == "POST":
            raise self.missing()
        if status in GATEWAY_TIMEOUTS:
            raise AdapterError(ErrorCode.TIMEOUT, f"AI 서버 앞의 중간 서버(Cloudflare 등)가 응답을 기다리다 연결을 끊었습니다. 모델을 올리는 시간이 길 수 있으니 다시 시도하거나, 중간 서버를 거치지 않는 주소로 등록하세요. (HTTP {status}, 주소: {url})")
        raise self._server_error(data.get("error") or f"HTTP {status}", base_url, api_key)

    def _server_error(self, error: Any, base_url: str | None, api_key: SecretStr | None) -> AdapterError:
        detail = str((error.get("message") if isinstance(error, dict) else None) or error)
        if api_key:
            detail = detail.replace(api_key.get_secret_value(), "***")  # 오류에 키를 그대로 적어 보내는 서버가 있다.
        return AdapterError(ErrorCode.UNKNOWN, f"{self.info.label} 오류: {shorten(detail)} (주소: {self.url(base_url)})")

    async def request(self, base_url: str | None, method: str, path: str, api_key: SecretStr | None = None, **kwargs: Any) -> dict[str, Any]:
        async with self._open(base_url, method, path, api_key, **kwargs) as response:
            return await self._read(response, base_url, api_key)

    async def stream(self, base_url: str | None, path: str, api_key: SecretStr | None, body: dict[str, Any]) -> AsyncIterator[dict[str, Any]]:
        """답변을 만들어지는 대로 조각으로 받는다.

        한 번에 받으면 답변이 끝날 때까지 응답이 없어, Cloudflare 같은 중간 서버가 약 2분 뒤 연결을 끊는다(HTTP 524).
        줄 단위 JSON(Ollama)과 SSE(OpenAI 호환)를 모두 읽는다. 끝났다는 표시 없이 끊기면 실패로 본다.
        """
        async with self._open(base_url, "POST", path, api_key, json={**body, "stream": True}) as response:
            unsupported = response.status_code in (400, 422) and b"stream" in (await response.aread()).lower()
            if not unsupported:
                if not response.is_success or "application/json" in response.headers.get("content-type", ""):
                    yield await self._read(response, base_url, api_key)  # 스트리밍을 무시하고 한 번에 준 서버
                    return
                finished = False
                async for line in _lines(response):
                    if line == "[DONE]":
                        finished = True
                        break
                    try:
                        data = json.loads(line)
                    except ValueError:
                        raise AdapterError(ErrorCode.UNKNOWN, f"{self.info.label}의 답변을 읽지 못했습니다. (주소: {self.url(base_url)})")
                    if data.get("error"):
                        raise self._server_error(data["error"], base_url, api_key)
                    finished = finished or bool(data.get("done") or any(c.get("finish_reason") for c in data.get("choices") or []))
                    yield data
                if not finished:
                    raise AdapterError(ErrorCode.UNKNOWN, f"{self.info.label}의 답변이 중간에 끊겼습니다. 다시 시도하세요. (주소: {self.url(base_url)})")
                return
        # 스트리밍을 거부하는 서버는 답변을 만들지 않았으므로 한 번에 받는 방식으로 다시 보낸다.
        plain = {k: v for k, v in body.items() if k != "stream_options"}
        yield await self.request(base_url, "POST", path, api_key, json={**plain, "stream": False})

    async def request_list(self, base_url: str | None, path: str, key: str, api_key: SecretStr | None = None) -> list[dict[str, Any]]:
        try:
            items = (await self.request(base_url, "GET", path, api_key)).get(key)
        except AdapterError as exc:
            if exc.code != ErrorCode.UNKNOWN:
                raise
            items = None
        if not isinstance(items, list):
            raise AdapterError(ErrorCode.UNKNOWN, f"{self.info.label}의 모델 목록을 읽지 못했습니다. 서버 종류와 주소가 맞는지 확인하세요. (주소: {self.url(base_url)})")
        return items

    def missing(self) -> AdapterError:
        return AdapterError(ErrorCode.MODEL_NOT_FOUND, f"이 모델이 서버에 없습니다. {self.missing_hint}")

    def full_name(self, name: str) -> str:
        return name

    @abstractmethod
    async def list_models(self, base_url: str | None = None, api_key: SecretStr | None = None) -> list[str]: ...

    async def check(self, model: ModelInfo) -> None:
        if self.full_name(model.model or "") not in await self.list_models(model.base_url, model.api_key):
            raise self.missing()

    async def prepare(self, model: ModelInfo) -> None:
        await self.check(model)
