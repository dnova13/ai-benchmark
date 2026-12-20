"""모든 AI를 같은 방식으로 호출하는 진입점. 다른 앱은 이 클래스를 직접 쓸 수 있다."""

import asyncio
import logging
import time
import uuid
from collections.abc import Iterable
from contextlib import AsyncExitStack
from pathlib import Path

from .adapters import Adapter, AdapterError, default_adapters
from .registry import Registry
from .schemas import (
    AdapterInfo, AskRequest, AskResponse, ErrorCode, ErrorInfo, ModelCreate, ModelInfo, ModelStatus, ModelUpdate,
)

logger = logging.getLogger(__name__)
CHECK_TIMEOUT_SEC = 30


class ModelNotRegistered(Exception):
    pass


class InvalidModel(Exception):
    pass


class AISelectorService:
    def __init__(self, db_path: str | Path, adapters: Iterable[Adapter] | None = None) -> None:
        self._adapters = {a.info.adapter: a for a in (default_adapters() if adapters is None else adapters)}
        self._registry = Registry(db_path)
        # 속도 측정이 섞이지 않도록 로컬 AI는 한 번에 하나만 실행한다.
        self._local_lock = asyncio.Lock()

    def adapters(self) -> list[AdapterInfo]:
        return [a.info for a in self._adapters.values()]

    def adapter_info(self, name: str) -> AdapterInfo:
        return self._adapter(name).info

    def _adapter(self, name: str) -> Adapter:
        if name not in self._adapters:
            raise InvalidModel(f"지원하지 않는 어댑터입니다: {name}")
        return self._adapters[name]

    async def list_adapter_models(self, name: str) -> list[str]:
        adapter = self._adapter(name)
        if not adapter.info.can_list_models:
            raise InvalidModel("모델 목록을 지원하지 않는 방식입니다.")
        try:
            async with asyncio.timeout(CHECK_TIMEOUT_SEC):
                return await adapter.list_models()
        except TimeoutError:
            raise AdapterError(ErrorCode.TIMEOUT, "모델 목록을 불러오는 데 시간이 너무 오래 걸립니다.")

    def models(self) -> list[ModelInfo]:
        return self._registry.list()

    def model(self, model_id: str) -> ModelInfo:
        found = self._registry.get(model_id)
        if not found:
            raise ModelNotRegistered(model_id)
        return found

    def _validate(self, adapter_name: str, model: str | None) -> Adapter:
        adapter = self._adapter(adapter_name)
        if adapter.model_required and not model:
            raise InvalidModel("모델을 선택하세요.")
        return adapter

    def add_model(self, data: ModelCreate) -> ModelInfo:
        adapter = self._validate(data.adapter, data.model)
        model = ModelInfo(
            id=data.id or f"{data.adapter}-{uuid.uuid4().hex[:8]}",
            name=data.name, kind=adapter.info.kind, adapter=data.adapter, model=data.model, enabled=data.enabled,
        )
        self._registry.add(model)
        return model

    def update_model(self, model_id: str, data: ModelUpdate) -> ModelInfo:
        current = self.model(model_id)
        changes = data.model_dump(exclude_unset=True)
        if changes.get("name", "") is None or changes.get("enabled", True) is None:
            raise InvalidModel("이름과 사용 여부는 비울 수 없습니다.")
        updated = current.model_copy(update=changes)
        self._validate(updated.adapter, updated.model)
        self._registry.save(updated)
        return updated

    def delete_model(self, model_id: str) -> None:
        if not self._registry.delete(model_id):
            raise ModelNotRegistered(model_id)

    async def check(self, model_id: str) -> ModelStatus:
        model = self.model(model_id)
        error = None
        try:
            async with asyncio.timeout(CHECK_TIMEOUT_SEC):
                await self._adapter(model.adapter).check(model)
        except Exception as exc:
            error = self._error_info(exc, CHECK_TIMEOUT_SEC)
        return ModelStatus(model_id=model_id, ready=error is None, error=error)

    async def ask(self, request: AskRequest) -> AskResponse:
        """AI 호출 실패는 예외가 아니라 ok=False로 돌려준다."""
        model = self.model(request.model_id)
        if not model.enabled:
            raise InvalidModel("사용하지 않도록 설정한 AI입니다.")
        adapter = self._adapter(model.adapter)
        limit = request.options.timeout_sec
        started = None
        async with AsyncExitStack() as stack:
            if model.kind == "local":
                await stack.enter_async_context(self._local_lock)
            try:
                async with asyncio.timeout(CHECK_TIMEOUT_SEC):
                    await adapter.prepare(model)
                started = time.perf_counter()
                async with asyncio.timeout(limit):
                    reply = await adapter.ask(model, request)
                latency = self._elapsed(started)
            except Exception as exc:
                info = self._error_info(exc, CHECK_TIMEOUT_SEC if started is None else limit)
                return AskResponse(model_id=model.id, ok=False, latency_ms=self._elapsed(started), error=info)
        return AskResponse(
            model_id=model.id, ok=True, text=reply.text, latency_ms=latency, input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens, tokens_per_sec=reply.tokens_per_sec, warnings=reply.warnings,
        )

    @staticmethod
    def _elapsed(started: float | None) -> float:
        return 0 if started is None else round((time.perf_counter() - started) * 1000, 1)

    @staticmethod
    def _error_info(exc: Exception, limit: float) -> ErrorInfo:
        if isinstance(exc, AdapterError):
            return ErrorInfo(code=exc.code, message=exc.message)
        if isinstance(exc, TimeoutError):
            return ErrorInfo(code=ErrorCode.TIMEOUT, message=f"제한 시간 {limit:g}초를 넘겨 중단했습니다. 제한 시간을 늘리거나 다시 시도하세요.")
        logger.exception("어댑터에서 예상하지 못한 오류가 났습니다")
        return ErrorInfo(code=ErrorCode.UNKNOWN, message=f"예상하지 못한 오류입니다. 서버 로그를 확인하세요. ({type(exc).__name__})")
