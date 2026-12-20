"""어댑터 인터페이스. 새 AI는 이 클래스를 상속해 추가한다."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from ..schemas import AdapterInfo, AskRequest, ErrorCode, ModelInfo


class AdapterError(Exception):
    """사용자에게 보여줄 오류. message에는 해결 방법을 함께 적는다."""

    def __init__(self, code: ErrorCode, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass
class AdapterReply:
    text: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    tokens_per_sec: float | None = None
    warnings: list[str] = field(default_factory=list)


class Adapter(ABC):
    info: AdapterInfo
    model_required: bool = True
    # API 키가 없어 실제 목록을 못 불러올 때 대신 보여줄 주요 모델
    known_models: tuple[str, ...] = ()

    @abstractmethod
    async def check(self, model: ModelInfo) -> None:
        """사용할 수 없으면 AdapterError를 던진다."""

    @abstractmethod
    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        """질문 1건을 보낸다. 취소되면 하던 일을 정리해야 한다."""

    async def prepare(self, model: ModelInfo) -> None:
        """시간을 재기 전에 할 준비. 필요한 어댑터만 구현한다."""

    async def list_models(self, base_url: str | None = None) -> list[str]:
        raise NotImplementedError
