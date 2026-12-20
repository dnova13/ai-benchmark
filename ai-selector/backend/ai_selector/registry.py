"""AI 목록을 SQLite에 저장하고 조회한다."""

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .schemas import ModelInfo

SCHEMA = """
CREATE TABLE IF NOT EXISTS models (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
    kind TEXT NOT NULL,
    adapter TEXT NOT NULL,
    model TEXT,
    enabled INTEGER NOT NULL DEFAULT 1
)
"""


class DuplicateModel(Exception):
    """id나 표시 이름이 이미 있다."""


class Registry:
    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(SCHEMA)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self._path)
        db.row_factory = sqlite3.Row
        try:
            with db:
                yield db
        except sqlite3.IntegrityError as exc:
            raise DuplicateModel from exc
        finally:
            db.close()

    def list(self) -> list[ModelInfo]:
        with self._connect() as db:
            return [ModelInfo(**dict(row)) for row in db.execute("SELECT * FROM models ORDER BY rowid")]

    def get(self, model_id: str) -> ModelInfo | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM models WHERE id = ?", (model_id,)).fetchone()
        return ModelInfo(**dict(row)) if row else None

    def add(self, model: ModelInfo) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO models (id, name, kind, adapter, model, enabled) VALUES (:id, :name, :kind, :adapter, :model, :enabled)",
                model.model_dump(),
            )

    def save(self, model: ModelInfo) -> None:
        with self._connect() as db:
            db.execute("UPDATE models SET name = :name, model = :model, enabled = :enabled WHERE id = :id", model.model_dump())

    def delete(self, model_id: str) -> bool:
        with self._connect() as db:
            return db.execute("DELETE FROM models WHERE id = ?", (model_id,)).rowcount > 0
