"""벤치마크 앱의 요청/응답 형식."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Scoring = Literal["answer", "choice", "exact", "contains", "manual"]
SuiteKey = Literal["quick", "full", "hard", "mmlu_pro", "kmmlu"]
RunStatus = Literal["running", "done", "cancelled", "interrupted"]
ResultStatus = Literal["pending", "running", "done", "failed", "cancelled"]


class QuestionInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    title: str = Field(min_length=1, max_length=100)
    prompt: str = Field(min_length=1, max_length=100_000)
    category: str = Field(default="기본", min_length=1, max_length=40)
    scoring: Scoring
    expected: str = Field(default="", max_length=20_000)  # 자동 채점의 정답
    rubric: str = Field(default="", max_length=20_000)  # 직접 채점의 기준

    @model_validator(mode="after")
    def _needs_answer(self):
        if self.scoring != "manual" and not self.expected:
            raise ValueError("자동 채점에는 정답이 필요합니다.")
        return self


class Question(QuestionInput):
    id: int


class Suite(BaseModel):
    """자동 벤치마크용 기본 문항 묶음."""

    key: SuiteKey
    label: str
    description: str
    questions: list[Question]  # 공개 벤치마크는 받기 전까지 비어 있다
    count: int
    source: str | None = None  # 공개 벤치마크의 출처
    license: str | None = None


class RunInput(BaseModel):
    """자동이면 suite를, 직접이면 question_ids를 보낸다."""

    model_config = ConfigDict(extra="forbid")

    suite: SuiteKey | None = None
    question_ids: list[int] = Field(default_factory=list, max_length=500)
    model_ids: list[str] = Field(min_length=1, max_length=50)
    timeout_sec: float = Field(default=300, gt=0, le=3600)
    # 화면에서 확인받은 API 호출 횟수. 실제 횟수와 다르면 시작하지 않는다.
    confirmed_api_calls: int = 0

    @model_validator(mode="after")
    def _one_source(self):
        if (self.suite is None) == (not self.question_ids):
            raise ValueError("자동 측정이나 문항 중 하나만 고르세요.")
        return self


class RunPreview(BaseModel):
    total_calls: int
    api_calls: int
    subscription_calls: int
    local_calls: int


class ModelSnapshot(BaseModel):
    """실행 당시의 AI 정보. 나중에 AI를 삭제해도 남는다."""

    id: str
    name: str
    provider: str
    access: str
    model: str | None


class Result(BaseModel):
    id: int
    question: Question
    model: ModelSnapshot
    status: ResultStatus
    text: str | None = None
    latency_ms: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    tokens_per_sec: float | None = None
    warnings: list[str] = Field(default_factory=list)
    error: dict | None = None
    score: float | None = None
    text_hidden: bool = False


class ModelSummary(BaseModel):
    model: ModelSnapshot
    rank: int | None
    score: float | None
    auto_score: float | None
    manual_score: float | None
    scored: int
    total: int
    failed: int
    failure_rate: float | None
    category_scores: dict[str, float | None]
    avg_latency_ms: float | None
    avg_tokens_per_sec: float | None
    provisional: bool


class RunInfo(BaseModel):
    id: int
    suite: SuiteKey | None
    status: RunStatus
    created_at: str
    finished_at: str | None
    total: int
    finished: int
    failed: int
    to_grade: int


class RunDetail(RunInfo):
    categories: list[str]
    summary: list[ModelSummary]
    results: list[Result]


class GradingItem(BaseModel):
    """AI를 알 수 있는 정보는 넣지 않는다."""

    result_id: int
    text: str
    points: int | None


class GradingQuestion(BaseModel):
    question: Question
    items: list[GradingItem]


class ScoreInput(BaseModel):
    points: int = Field(ge=1, le=5)
