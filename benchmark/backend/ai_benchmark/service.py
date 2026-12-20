"""벤치마크 실행, 채점, 결과 조회."""

import asyncio
import logging

from ai_selector import AISelectorService
from ai_selector.schemas import AskOptions, AskRequest, AskResponse, ErrorCode, ErrorInfo
from ai_selector.service import InvalidModel, ModelNotRegistered

from .schemas import (
    GradingItem, GradingQuestion, ModelSnapshot, Question, Result, RunDetail, RunInfo, RunInput, RunPreview, Suite,
)
from .scoring import auto_score, points_to_score, score_to_points, summarize
from .public import PublicSuites
from .store import Store
from .suite import SUITES

logger = logging.getLogger(__name__)


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class BenchmarkService:
    def __init__(self, store: Store, selector: AISelectorService, public: PublicSuites) -> None:
        self.store = store
        self.public = public
        self._selector = selector
        self._task: asyncio.Task | None = None
        self._run_id: int | None = None
        store.mark_interrupted()

    # 준비된 문항

    def suites(self) -> list[Suite]:
        return [*SUITES.values(), *self.public.all()]

    async def download(self, key: str) -> Suite:
        if key in SUITES:
            raise NotFound("받을 필요가 없는 측정입니다.")
        return await self.public.download(key)

    # 실행

    def _plan(self, data: RunInput) -> tuple[list[Question], list[ModelSnapshot]]:
        if data.suite:
            questions = next(s.questions for s in self.suites() if s.key == data.suite)
            if not questions:
                raise Conflict("아직 받지 않은 공개 벤치마크입니다. 먼저 문항을 받으세요.")
        else:
            by_id = {q.id: q for q in self.store.questions()}
            if any(i not in by_id for i in data.question_ids):
                raise NotFound("삭제된 문항이 포함되어 있습니다. 문항을 다시 고르세요.")
            questions = [by_id[i] for i in dict.fromkeys(data.question_ids)]
        models = []
        for model_id in dict.fromkeys(data.model_ids):
            try:
                model = self._selector.model(model_id)
            except ModelNotRegistered:
                raise NotFound("삭제된 AI가 포함되어 있습니다. AI를 다시 고르세요.")
            if not model.enabled:
                raise Conflict(f"'{model.name}'은(는) 사용하지 않도록 설정되어 있습니다.")
            info = self._selector.adapter_info(model.adapter)
            models.append(ModelSnapshot(id=model.id, name=model.name, provider=info.provider, access=info.access, model=model.model))
        return questions, models

    def preview(self, data: RunInput) -> RunPreview:
        questions, models = self._plan(data)
        count = {access: len(questions) * sum(m.access == access for m in models) for access in ("api", "subscription", "local")}
        return RunPreview(
            total_calls=len(questions) * len(models),
            api_calls=count["api"], subscription_calls=count["subscription"], local_calls=count["local"],
        )

    async def start(self, data: RunInput) -> int:
        if self._task and not self._task.done():
            raise Conflict("이미 실행 중인 벤치마크가 있습니다. 끝나거나 중단한 뒤 다시 시작하세요.")
        questions, models = self._plan(data)
        api_calls = self.preview(data).api_calls
        if data.confirmed_api_calls != api_calls:
            raise Conflict(f"API 요금이 발생하는 호출이 {api_calls}회 있습니다. 횟수를 확인한 뒤 시작하세요.")
        run_id = self.store.create_run(questions, models, data.suite)
        self._run_id = run_id
        self._task = asyncio.create_task(self._execute(run_id, data.timeout_sec))
        return run_id

    async def cancel(self, run_id: int) -> None:
        self._require_run(run_id)
        if self._run_id != run_id or not self._task or self._task.done():
            raise Conflict("실행 중이 아닙니다.")
        self._task.cancel()
        await asyncio.wait([self._task])

    async def shutdown(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
            await asyncio.wait([self._task])

    async def _execute(self, run_id: int, timeout_sec: float) -> None:
        status = "interrupted"
        try:
            groups: dict[str, list[tuple[str, Result]]] = {}
            for model_id, result in sorted(self.store.results(run_id), key=lambda r: r[1].id):
                # 로컬은 한 줄로 세우고, 같은 AI끼리 이어서 실행해 모델을 다시 올리는 일을 줄인다.
                key = "local" if result.model.access == "local" else model_id
                groups.setdefault(key, []).append((model_id, result))
            if "local" in groups:
                groups["local"].sort(key=lambda r: r[0])
            async with asyncio.TaskGroup() as tasks:
                for items in groups.values():
                    tasks.create_task(self._run_items(items, timeout_sec))
            status = "done"
        except asyncio.CancelledError:
            status = "cancelled"
            raise
        except Exception:
            logger.exception("벤치마크 실행이 중단되었습니다")
        finally:
            self.store.finish_run(run_id, status)

    async def _run_items(self, items: list[tuple[str, Result]], timeout_sec: float) -> None:
        for model_id, result in items:
            self.store.set_running(result.id)
            question = result.question
            try:
                response = await self._selector.ask(
                    AskRequest(model_id=model_id, prompt=question.prompt, options=AskOptions(timeout_sec=timeout_sec))
                )
            except (ModelNotRegistered, InvalidModel):
                error = ErrorInfo(code=ErrorCode.UNKNOWN, message="실행 중에 AI가 삭제되었거나 사용이 꺼졌습니다.")
                response = AskResponse(model_id=model_id, ok=False, error=error)
            score = None
            if response.ok and question.scoring != "manual":
                score = auto_score(question.scoring, question.expected, response.text or "")
            self.store.save_response(result.id, response, score)

    # 조회

    def _require_run(self, run_id: int):
        row = self.store.run(run_id)
        if not row:
            raise NotFound("실행 기록이 없습니다.")
        return row

    @staticmethod
    def _hidden(run_status: str, results: list[tuple[str, Result]]) -> set[int]:
        """이름을 가려야 하는 결과. 한 문항의 채점이 모두 끝나면 그 문항을 공개한다."""
        manual = [r for _, r in results if r.question.scoring == "manual" and r.status not in ("failed", "cancelled")]
        open_questions = {r.question.id for r in manual if run_status == "running" or r.score is None}
        return {r.id for r in manual if r.question.id in open_questions}

    def _info(self, row, results: list[tuple[str, Result]]) -> RunInfo:
        items = [r for _, r in results]
        return RunInfo(
            id=row["id"], suite=row["suite"], status=row["status"], created_at=row["created_at"], finished_at=row["finished_at"],
            total=len(items),
            finished=sum(r.status in ("done", "failed") for r in items),
            failed=sum(r.status == "failed" for r in items),
            to_grade=sum(r.status == "done" and r.score is None for r in items),
        )

    def runs(self) -> list[RunInfo]:
        return [self._info(row, self.store.results(row["id"])) for row in self.store.runs()]

    def detail(self, run_id: int, category: str | None = None) -> RunDetail:
        row = self._require_run(run_id)
        results = self.store.results(run_id)
        hidden = self._hidden(row["status"], results)
        shown = [(m, r) for m, r in results if category is None or r.question.category == category]
        model_order = {m: i for i, m in enumerate(dict.fromkeys(m for m, _ in sorted(results, key=lambda r: r[1].id)))}
        visible = []
        for _, r in sorted(shown, key=lambda item: (item[1].question.id, model_order[item[0]])):
            if r.id in hidden:
                # 답변을 가리고 상태만 보여준다. 점수도 어느 AI 것인지 드러나지 않게 숨긴다.
                r = Result(id=r.id, question=r.question, model=r.model, status=r.status, text_hidden=True)
            visible.append(r)
        return RunDetail(
            **self._info(row, results).model_dump(),
            categories=sorted({r.question.category for _, r in results}),
            summary=summarize(shown, hidden),
            results=visible,
        )

    def delete_run(self, run_id: int) -> None:
        if self._require_run(run_id)["status"] == "running":
            raise Conflict("실행 중인 기록은 지울 수 없습니다. 먼저 중단하세요.")
        self.store.delete_run(run_id)

    # 직접 채점

    def grading(self, run_id: int) -> list[GradingQuestion]:
        row = self._require_run(run_id)
        if row["status"] == "running":
            return []
        results = self.store.results(run_id)
        hidden = self._hidden(row["status"], results)
        groups: dict[int, GradingQuestion] = {}
        for _, r in results:
            if r.id in hidden:
                group = groups.setdefault(r.question.id, GradingQuestion(question=r.question, items=[]))
                points = None if r.score is None else score_to_points(r.score)
                group.items.append(GradingItem(result_id=r.id, text=r.text or "", points=points))
        return list(groups.values())

    def grade(self, result_id: int, points: int) -> None:
        run_id = self.store.run_id_of(result_id)
        if run_id is None:
            raise NotFound("결과가 없습니다.")
        row = self._require_run(run_id)
        if row["status"] == "running":
            raise Conflict("실행이 끝난 뒤 채점할 수 있습니다.")
        if result_id not in self._hidden(row["status"], self.store.results(run_id)):
            raise Conflict("직접 채점 대상이 아니거나 이미 이름이 공개되었습니다.")
        self.store.set_score(result_id, points_to_score(points))
