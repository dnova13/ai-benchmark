"""벤치마크 앱. 실행: python -m ai_benchmark.app"""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from ai_selector import AISelectorService, create_router, install_local_guard, local_origins

from .public import DownloadError, PublicSuites
from .schemas import GradingQuestion, Question, QuestionInput, RunDetail, RunInfo, RunInput, RunPreview, ScoreInput, Suite, SuiteKey
from .service import BenchmarkService, Conflict, NotFound
from .store import Store

PORT = 8030
DEV_PORT = 5190
ROOT = Path(__file__).resolve().parents[2]


class Frontend(StaticFiles):
    """다시 빌드한 화면이 바로 보이도록, 브라우저가 매번 새 버전인지 확인하게 한다."""

    def file_response(self, *args, **kwargs) -> Response:
        response = super().file_response(*args, **kwargs)
        response.headers["cache-control"] = "no-cache"
        return response


def create_benchmark_router(bench: BenchmarkService) -> APIRouter:
    router = APIRouter(tags=["benchmark"])
    store = bench.store

    @router.get("/suites")
    def suites() -> list[Suite]:
        return bench.suites()

    @router.post("/suites/{key}/download")
    async def download(key: SuiteKey) -> Suite:
        return await bench.download(key)

    @router.get("/questions")
    def questions() -> list[Question]:
        return store.questions()

    @router.post("/questions", status_code=201)
    def add_question(data: QuestionInput) -> Question:
        return store.add_question(data)

    @router.put("/questions/{question_id}")
    def update_question(question_id: int, data: QuestionInput) -> Question:
        question = store.update_question(question_id, data)
        if not question:
            raise NotFound("문항이 없습니다.")
        return question

    @router.delete("/questions/{question_id}", status_code=204)
    def delete_question(question_id: int) -> Response:
        if not store.delete_question(question_id):
            raise NotFound("문항이 없습니다.")
        return Response(status_code=204)

    @router.get("/runs")
    def runs() -> list[RunInfo]:
        return bench.runs()

    @router.post("/runs/preview")
    def preview(data: RunInput) -> RunPreview:
        return bench.preview(data)

    @router.post("/runs", status_code=201)
    async def start(data: RunInput) -> dict[str, int]:
        return {"id": await bench.start(data)}

    @router.get("/runs/{run_id}")
    def detail(run_id: int, category: str | None = None) -> RunDetail:
        return bench.detail(run_id, category)

    @router.post("/runs/{run_id}/cancel", status_code=204)
    async def cancel(run_id: int) -> Response:
        await bench.cancel(run_id)
        return Response(status_code=204)

    @router.delete("/runs/{run_id}", status_code=204)
    def delete_run(run_id: int) -> Response:
        bench.delete_run(run_id)
        return Response(status_code=204)

    @router.get("/runs/{run_id}/grading")
    def grading(run_id: int) -> list[GradingQuestion]:
        return bench.grading(run_id)

    @router.put("/results/{result_id}/score", status_code=204)
    def grade(result_id: int, data: ScoreInput) -> Response:
        bench.grade(result_id, data.points)
        return Response(status_code=204)

    return router


def create_app(data_dir: Path, selector: AISelectorService | None = None, public: PublicSuites | None = None) -> FastAPI:
    selector = selector or AISelectorService(data_dir / "ai_selector.db")
    bench = BenchmarkService(Store(data_dir / "benchmark.db"), selector, public or PublicSuites(data_dir / "public"))

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await bench.shutdown()

    app = FastAPI(title="AI 벤치마크", lifespan=lifespan)
    install_local_guard(app, local_origins(PORT, DEV_PORT))

    @app.exception_handler(NotFound)
    async def not_found(_: Request, exc: NotFound) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=404)

    @app.exception_handler(Conflict)
    async def conflict(_: Request, exc: Conflict) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=409)

    @app.exception_handler(DownloadError)
    async def download_failed(_: Request, exc: DownloadError) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=502)

    app.include_router(create_router(selector), prefix="/api/ai")
    app.include_router(create_benchmark_router(bench), prefix="/api/benchmark")

    # 화면을 빌드해 두었으면 같은 주소에서 함께 보여준다.
    dist = ROOT / "frontend" / "dist"
    if dist.is_dir():
        app.mount("/", Frontend(directory=dist, html=True), name="frontend")
    return app


def main() -> None:
    data_dir = Path(os.environ.get("AI_BENCHMARK_DATA") or ROOT / "data")
    uvicorn.run(create_app(data_dir), host="127.0.0.1", port=PORT)


if __name__ == "__main__":
    main()
