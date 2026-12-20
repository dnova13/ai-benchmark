"""문항과 실행 기록을 SQLite에 저장한다."""

import json
import random
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path

from ai_selector.schemas import AskResponse

from .schemas import ModelSnapshot, Question, QuestionInput, Result

SCHEMA = """
CREATE TABLE IF NOT EXISTS questions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL, prompt TEXT NOT NULL, category TEXT NOT NULL,
    scoring TEXT NOT NULL, expected TEXT NOT NULL, rubric TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    status TEXT NOT NULL, created_at TEXT NOT NULL, finished_at TEXT, suite TEXT
);
CREATE TABLE IF NOT EXISTS results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    question_id INTEGER NOT NULL,
    model_id TEXT NOT NULL,
    question_json TEXT NOT NULL,
    model_json TEXT NOT NULL,
    shuffle REAL NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    response_json TEXT,
    score REAL
);
CREATE INDEX IF NOT EXISTS results_run ON results(run_id);
"""
FIELDS = "title, prompt, category, scoring, expected, rubric"


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class Store:
    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.executescript(SCHEMA)
            if "suite" not in {row["name"] for row in db.execute("PRAGMA table_info(runs)")}:  # 이전 버전에서 만든 DB
                db.execute("ALTER TABLE runs ADD COLUMN suite TEXT")

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    # 문항

    def questions(self) -> list[Question]:
        with self._connect() as db:
            return [Question(**dict(row)) for row in db.execute("SELECT * FROM questions ORDER BY id")]

    def add_question(self, data: QuestionInput) -> Question:
        with self._connect() as db:
            cursor = db.execute(
                f"INSERT INTO questions ({FIELDS}) VALUES (:title, :prompt, :category, :scoring, :expected, :rubric)", data.model_dump()
            )
            return Question(id=cursor.lastrowid, **data.model_dump())

    def update_question(self, question_id: int, data: QuestionInput) -> Question | None:
        with self._connect() as db:
            cursor = db.execute(
                "UPDATE questions SET title=:title, prompt=:prompt, category=:category, scoring=:scoring,"
                " expected=:expected, rubric=:rubric WHERE id=:id",
                {**data.model_dump(), "id": question_id},
            )
        return Question(id=question_id, **data.model_dump()) if cursor.rowcount else None

    def delete_question(self, question_id: int) -> bool:
        with self._connect() as db:
            return db.execute("DELETE FROM questions WHERE id = ?", (question_id,)).rowcount > 0

    # 실행

    def create_run(self, questions: list[Question], models: list[ModelSnapshot], suite: str | None = None) -> int:
        with self._connect() as db:
            run_id = db.execute("INSERT INTO runs (status, created_at, suite) VALUES ('running', ?, ?)", (now(), suite)).lastrowid
            db.executemany(
                "INSERT INTO results (run_id, question_id, model_id, question_json, model_json, shuffle) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    (run_id, q.id, m.id, q.model_dump_json(), m.model_dump_json(), random.random())
                    for q in questions for m in models
                ],
            )
        return run_id

    def runs(self) -> list[sqlite3.Row]:
        with self._connect() as db:
            return db.execute("SELECT * FROM runs ORDER BY id DESC").fetchall()

    def run(self, run_id: int) -> sqlite3.Row | None:
        with self._connect() as db:
            return db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()

    def delete_run(self, run_id: int) -> bool:
        with self._connect() as db:
            return db.execute("DELETE FROM runs WHERE id = ?", (run_id,)).rowcount > 0

    def finish_run(self, run_id: int, status: str) -> None:
        with self._connect() as db:
            db.execute("UPDATE results SET status = 'cancelled' WHERE run_id = ? AND status IN ('pending', 'running')", (run_id,))
            db.execute("UPDATE runs SET status = ?, finished_at = ? WHERE id = ?", (status, now(), run_id))

    def mark_interrupted(self) -> None:
        """서버가 꺼져 끝나지 못한 실행을 정리한다."""
        for row in self.runs():
            if row["status"] == "running":
                self.finish_run(row["id"], "interrupted")

    def set_running(self, result_id: int) -> None:
        with self._connect() as db:
            db.execute("UPDATE results SET status = 'running' WHERE id = ?", (result_id,))

    def save_response(self, result_id: int, response: AskResponse, score: float | None) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE results SET status = ?, response_json = ?, score = ? WHERE id = ?",
                ("done" if response.ok else "failed", response.model_dump_json(), score, result_id),
            )

    def set_score(self, result_id: int, score: float) -> None:
        with self._connect() as db:
            db.execute("UPDATE results SET score = ? WHERE id = ?", (score, result_id))

    def results(self, run_id: int) -> list[tuple[str, Result]]:
        """(model_id, 결과) 목록. 순서는 문항별로 섞여 있다."""
        with self._connect() as db:
            rows = db.execute("SELECT * FROM results WHERE run_id = ? ORDER BY question_id, shuffle", (run_id,)).fetchall()
        return [(row["model_id"], self._result(row)) for row in rows]

    def run_id_of(self, result_id: int) -> int | None:
        with self._connect() as db:
            row = db.execute("SELECT run_id FROM results WHERE id = ?", (result_id,)).fetchone()
        return row["run_id"] if row else None

    @staticmethod
    def _result(row: sqlite3.Row) -> Result:
        response = json.loads(row["response_json"]) if row["response_json"] else {}
        keys = ("text", "latency_ms", "input_tokens", "output_tokens", "tokens_per_sec", "error")
        return Result(
            id=row["id"],
            question=Question.model_validate_json(row["question_json"]),
            model=ModelSnapshot.model_validate_json(row["model_json"]),
            status=row["status"],
            score=row["score"],
            warnings=response.get("warnings", []),
            **{k: response.get(k) for k in keys},
        )
