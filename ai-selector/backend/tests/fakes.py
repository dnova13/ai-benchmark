"""구독 사용량과 요금을 쓰지 않는 가짜 어댑터."""

import asyncio

from ai_selector.adapters import Adapter, AdapterError, AdapterReply
from ai_selector.schemas import AdapterInfo, ErrorCode


class FakeAdapter(Adapter):
    def __init__(self, name="fake", access="subscription", delay=0.0, error: ErrorCode | None = None):
        self.info = AdapterInfo(adapter=name, provider="가짜", label=name, access=access, billable=access == "api", can_list_models=True, default_url="http://127.0.0.1:1" if access == "local" else None)
        self.model_required = access != "subscription"
        self.delay, self.error = delay, error
        self.running = self.peak = 0
        self.prompts: list[str] = []

    async def check(self, model):
        if self.error:
            raise AdapterError(self.error, "가짜 오류")

    async def list_models(self, base_url=None):
        await self.check(None)
        return ["m1", "m2"]

    async def ask(self, model, request):
        await self.check(model)
        self.prompts.append(request.prompt)
        self.running += 1
        self.peak = max(self.peak, self.running)
        try:
            await asyncio.sleep(self.delay)
        finally:
            self.running -= 1
        return AdapterReply(f"답변: {request.prompt}", 3, 5)
