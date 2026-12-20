"""API 방식 공통: 키 읽기, HTTP 호출, 오류 변환."""

import os
from typing import Any

import httpx

from ..schemas import ErrorCode, ModelInfo
from .base import Adapter, AdapterError
from .cli_common import shorten


class ApiAdapter(Adapter):
    key_env: str
    base_url: str

    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._transport = transport
        self._no_temperature: set[str] = set()

    def api_key(self) -> str:
        key = os.environ.get(self.key_env, "").strip()
        if not key:
            raise AdapterError(
                ErrorCode.NO_API_KEY,
                f"API 키가 없습니다. 환경변수 {self.key_env}에 키를 설정하고 서버를 다시 시작하세요.",
            )
        return key

    def headers(self, key: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {key}"}

    async def request(self, method: str, path: str, **kwargs: Any) -> dict[str, Any]:
        key = self.api_key()
        # 답변 대기 시간은 service가 관리하므로 여기서는 연결 시간만 제한한다.
        timeout = httpx.Timeout(None, connect=15)
        try:
            async with httpx.AsyncClient(base_url=self.base_url, timeout=timeout, transport=self._transport) as client:
                response = await client.request(method, path, headers=self.headers(key), **kwargs)
        except httpx.HTTPError as exc:
            raise AdapterError(ErrorCode.UNKNOWN, f"{self.info.provider} 서버에 연결하지 못했습니다. 인터넷 연결을 확인하세요. ({type(exc).__name__})")
        try:
            data = response.json()
        except ValueError:
            data = {}
        if not isinstance(data, dict):
            data = {}
        if response.is_success:
            return data
        raise self.to_error(response.status_code, data, key)

    def to_error(self, status: int, data: dict[str, Any], key: str) -> "ApiError":
        error = data.get("error")
        error = error if isinstance(error, dict) else {}
        detail = shorten(str(error.get("message") or f"HTTP {status}")).replace(key, "***")
        marks = f"{error.get('code')} {error.get('type')} {error.get('status')} {error.get('details')}".lower()
        if status in (401, 403) or "api_key_invalid" in marks:
            return ApiError(ErrorCode.NO_API_KEY, f"API 키가 거부되었습니다. {self.key_env} 값과 권한을 확인하세요. {detail}", status, detail)
        if status == 404 or "model_not_found" in marks:
            return ApiError(ErrorCode.MODEL_NOT_FOUND, f"모델을 찾을 수 없습니다. 모델명을 확인하세요. {detail}", status, detail)
        if status in (402, 429):
            return ApiError(ErrorCode.RATE_LIMITED, f"사용 한도나 잔액을 확인하세요. {detail}", status, detail)
        return ApiError(ErrorCode.UNKNOWN, f"{self.info.provider} API 호출에 실패했습니다. {detail}", status, detail)

    async def generate(self, model: ModelInfo, path: str, body: dict, temperature: float | None, holder: dict) -> tuple[dict, list[str]]:
        """temperature를 거부하는 모델이면 그 옵션만 빼고 한 번 더 보낸다."""
        name = model.model or ""
        warning = "이 모델은 temperature를 지원하지 않아 무시했습니다."
        if temperature is None:
            return await self.request("POST", path, json=body), []
        if name in self._no_temperature:
            return await self.request("POST", path, json=body), [warning]
        holder["temperature"] = temperature
        try:
            return await self.request("POST", path, json=body), []
        except ApiError as exc:
            if exc.status != 400 or "temperature" not in exc.detail.lower():
                raise
        self._no_temperature.add(name)
        del holder["temperature"]
        return await self.request("POST", path, json=body), [warning]


class ApiError(AdapterError):
    def __init__(self, code: ErrorCode, message: str, status: int, detail: str):
        super().__init__(code, message)
        self.status = status
        self.detail = detail


def require_text(text: str, reason: str | None = None) -> str:
    if not text:
        raise AdapterError(ErrorCode.UNKNOWN, f"모델이 답변을 만들지 않았습니다.{f' (사유: {reason})' if reason else ''}")
    return text
