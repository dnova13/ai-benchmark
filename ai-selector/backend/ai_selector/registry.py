"""AI 목록을 SQLite에 저장하고 조회한다."""

import os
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
    base_url TEXT,
    api_key TEXT,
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
            columns = {row["name"] for row in db.execute("PRAGMA table_info(models)")}
            for column in ("base_url", "api_key"):  # 이전 버전에서 만든 DB
                if column not in columns:
                    db.execute(f"ALTER TABLE models ADD COLUMN {column} TEXT")
        # 로컬 서버의 API 키가 들어가므로 이 PC의 다른 사용자가 읽지 못하게 한다.
        os.chmod(self._path, 0o600)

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

    @staticmethod
    def _model(row: sqlite3.Row) -> ModelInfo:
        return ModelInfo(**dict(row), has_api_key=bool(row["api_key"]))

    @staticmethod
    def _values(model: ModelInfo) -> dict:
        return {**model.model_dump(), "api_key": model.api_key.get_secret_value() if model.api_key else None}

    def list(self) -> list[ModelInfo]:
        with self._connect() as db:
            return [self._model(row) for row in db.execute("SELECT * FROM models ORDER BY rowid")]

    def get(self, model_id: str) -> ModelInfo | None:
        with self._connect() as db:
            row = db.execute("SELECT * FROM models WHERE id = ?", (model_id,)).fetchone()
        return self._model(row) if row else None

    def add(self, model: ModelInfo) -> None:
        with self._connect() as db:
            db.execute(
                "INSERT INTO models (id, name, kind, adapter, model, base_url, api_key, enabled)"
                " VALUES (:id, :name, :kind, :adapter, :model, :base_url, :api_key, :enabled)",
                self._values(model),
            )

    def save(self, model: ModelInfo) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE models SET name = :name, model = :model, base_url = :base_url, api_key = :api_key, enabled = :enabled WHERE id = :id",
                self._values(model),
            )

    def delete(self, model_id: str) -> bool:
        with self._connect() as db:
            return db.execute("DELETE FROM models WHERE id = ?", (model_id,)).rowcount > 0
