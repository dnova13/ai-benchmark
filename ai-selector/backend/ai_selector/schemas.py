"""모듈의 핵심 계약인 요청/응답 형식."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

# 모델명이 CLI 옵션이나 URL 경로로 해석되지 않도록 허용 문자를 제한한다.
MODEL_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:/@\[\]-]{0,199}$"


class ErrorCode(StrEnum):
    NOT_INSTALLED = "NOT_INSTALLED"
    NOT_LOGGED_IN = "NOT_LOGGED_IN"
    NO_API_KEY = "NO_API_KEY"
    NOT_RUNNING = "NOT_RUNNING"
    MODEL_NOT_FOUND = "MODEL_NOT_FOUND"
    RATE_LIMITED = "RATE_LIMITED"
    TIMEOUT = "TIMEOUT"
    UNKNOWN = "UNKNOWN"


Kind = Literal["cloud", "local"]
Access = Literal["subscription", "api", "local"]


class ErrorInfo(BaseModel):
    code: ErrorCode
    message: str


class AdapterInfo(BaseModel):
    adapter: str
    provider: str
    access: Access
    billable: bool
    can_list_models: bool

    @property
    def kind(self) -> Kind:
        return "local" if self.access == "local" else "cloud"


class _ModelFields(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("model", mode="before", check_fields=False)
    @classmethod
    def _blank_model_is_default(cls, value):
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("model", check_fields=False)
    @classmethod
    def _no_parent_path(cls, value):
        if value and ".." in value:
            raise ValueError("모델명에 '..'를 쓸 수 없습니다.")
        return value


class ModelCreate(_ModelFields):
    """등록 요청. kind는 어댑터에서 정해지므로 받지 않는다."""

    id: str | None = Field(default=None, pattern=r"^[a-z0-9][a-z0-9_-]{0,63}$")
    name: str = Field(min_length=1, max_length=80)
    adapter: str
    model: str | None = Field(default=None, pattern=MODEL_NAME_PATTERN)
    enabled: bool = True


class ModelUpdate(_ModelFields):
    """수정 요청. 보낸 항목만 바꾼다."""

    name: str | None = Field(default=None, min_length=1, max_length=80)
    model: str | None = Field(default=None, pattern=MODEL_NAME_PATTERN)
    enabled: bool | None = None


class ModelInfo(BaseModel):
    id: str
    name: str
    kind: Kind
    adapter: str
    model: str | None = None
    enabled: bool = True


class AskOptions(BaseModel):
    model_config = ConfigDict(extra="forbid")

    timeout_sec: float = Field(default=300, gt=0, le=3600)
    temperature: float | None = Field(default=None, ge=0, le=2)


class AskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    model_id: str
    prompt: str = Field(max_length=200_000)
    options: AskOptions = Field(default_factory=AskOptions)

    @field_validator("prompt")
    @classmethod
    def _not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("질문을 입력하세요.")
        return value


class AskResponse(BaseModel):
    model_id: str
    ok: bool
    text: str | None = None
    latency_ms: float = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    tokens_per_sec: float | None = None
    warnings: list[str] = Field(default_factory=list)
    error: ErrorInfo | None = None


class ModelStatus(BaseModel):
    model_id: str
    ready: bool
    error: ErrorInfo | None = None
