import asyncio
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from ai_benchmark import public
from ai_benchmark.app import create_app
from ai_benchmark.public import DownloadError, PublicSuites
from ai_benchmark.scoring import auto_score
from ai_selector import AISelectorService

API = "/api/benchmark"


@pytest.mark.parametrize("answer,ok", [
    ("Because...\n\nAnswer: C", True), ("**Answer: (C)**", True), ("정답: c", True), ("정답: C. 25 60", True), ("정답: C번입니다", True),
    ("Answer: $\\boxed{C}$", True), ("C", True), ("The answer is: C", True), ("정답:\nC", True),
    ("Answer: B", False), ("Answer: C or D", False), ("정답: C, D", False), ("정답: C와 D", False), ("Answer: Company", False), ("Answer: C company", False), ("", False),
])
def test_choice(answer, ok):
    assert (auto_score("choice", "C", answer) == 100) is ok


def fake_hub(calls, fail=lambda n: None):
    def handler(request):
        calls.append(request.url)
        response = fail(len(calls))
        if response:
            return response
        if request.url.host == "datasets-server.huggingface.co":
            offset = int(request.url.params["offset"])
            category = next(k for k, v in public.MMLU_PRO.items() if v[1] == offset)
            row = lambda i, c: {"row": {"question": f"q{i}", "options": ["가", "나", "다"], "answer_index": 2, "category": c}, "truncated_cells": []}
            return httpx.Response(200, json={"rows": [row(i, category) for i in range(90)] + [row(i, "섞임") for i in range(10)]})
        rows = "".join(f'"문제, {i}",4,ㄱ,ㄴ,ㄷ,ㄹ,x,0.5\n' for i in range(100))
        return httpx.Response(200, text="question,answer,A,B,C,D,Category,Human Accuracy\n" + rows)
    return httpx.MockTransport(handler)


def test_download_once_and_run(tmp_path):
    calls = []
    suites = PublicSuites(tmp_path / "public", fake_hub(calls))
    with TestClient(create_app(tmp_path, AISelectorService(tmp_path / "s.db"), suites), base_url="http://127.0.0.1") as client:
        listed = {s["key"]: s for s in client.get(f"{API}/suites").json()}
        assert listed["kmmlu"]["questions"] == [] and listed["kmmlu"]["count"] == 45 and listed["mmlu_pro"]["count"] == 42
        assert all(s["questions"] for k, s in listed.items() if not s["source"]) and not calls
        body = {"suite": "kmmlu", "model_ids": ["claude"]}
        assert client.post(f"{API}/runs/preview", json=body).status_code == 409

        for key, count, requests in [("mmlu_pro", 42, 14), ("kmmlu", 45, 45)]:
            calls.clear()
            loaded = client.post(f"{API}/suites/{key}/download").json()
            assert len(loaded["questions"]) == loaded["count"] == count and len(calls) == requests
            client.post(f"{API}/suites/{key}/download")
            assert len(calls) == requests
        assert loaded["questions"][0]["expected"] == "D" and "D. ㄹ" in loaded["questions"][0]["prompt"]
        assert client.post(f"{API}/suites/quick/download").status_code == 404
        assert client.post(f"{API}/suites/none/download").status_code == 422
        ids = [q["id"] for s in client.get(f"{API}/suites").json() if s["key"] != "quick" for q in s["questions"]]
        assert len(ids) == len(set(ids))


def test_download_retries_then_fails_without_file(tmp_path, monkeypatch):
    monkeypatch.setattr(public, "RETRY_WAITS", (0, 0))
    once = PublicSuites(tmp_path / "a", fake_hub([], lambda n: httpx.Response(429) if n == 1 else None))
    assert len(asyncio.run(once.download("mmlu_pro")).questions) == 42

    limited = PublicSuites(tmp_path / "b", fake_hub([], lambda n: httpx.Response(429)))
    with pytest.raises(DownloadError, match="사용 제한"):
        asyncio.run(limited.download("mmlu_pro"))
    changed = PublicSuites(tmp_path / "b", fake_hub([], lambda n: httpx.Response(200, json={"rows": []})))
    with pytest.raises(DownloadError, match="형식"):
        asyncio.run(changed.download("mmlu_pro"))
    assert not (tmp_path / "b").exists()


def test_broken_file_is_treated_as_missing(tmp_path):
    (tmp_path / "kmmlu.json").write_text(json.dumps([{"title": "x"}]))
    assert PublicSuites(tmp_path).get("kmmlu").questions == []
