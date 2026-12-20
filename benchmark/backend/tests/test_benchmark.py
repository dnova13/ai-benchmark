import time

import pytest
from fastapi.testclient import TestClient

from ai_benchmark.app import create_app
from ai_benchmark.scoring import auto_score
from ai_benchmark.store import Store
from ai_selector import AISelectorService
from ai_selector.adapters import Adapter, AdapterError, AdapterReply
from ai_selector.schemas import AdapterInfo, ErrorCode, ModelCreate

API = "/api/benchmark"


class Fake(Adapter):
    model_required = False

    def __init__(self, name, access, delay=0.0):
        self.info = AdapterInfo(adapter=name, provider=name, access=access, billable=access == "api", can_list_models=False)
        self.delay = delay
        self.order = []

    async def check(self, model):
        pass

    async def ask(self, model, request):
        import asyncio
        self.order.append(model.id)
        await asyncio.sleep(self.delay)
        if model.model == "broken":
            raise AdapterError(ErrorCode.NOT_RUNNING, "꺼짐")
        return AdapterReply("정답은 서울입니다" if model.model != "wrong" else "부산")


@pytest.fixture
def env(tmp_path):
    adapters = {"sub": Fake("sub", "subscription"), "api": Fake("api", "api"), "local": Fake("local", "local"), "slow": Fake("slow", "subscription", 30)}
    selector = AISelectorService(tmp_path / "s.db", adapters.values())
    for id, adapter, model in [("good", "sub", None), ("wrong", "sub", "wrong"), ("broken", "sub", "broken"), ("paid", "api", None), ("l1", "local", None), ("l2", "local", None), ("slow", "slow", None)]:
        selector.add_model(ModelCreate(id=id, name=id, adapter=adapter, model=model))
    with TestClient(create_app(tmp_path, selector), base_url="http://127.0.0.1") as client:
        client.adapters, client.selector, client.dir = adapters, selector, tmp_path
        yield client


def question(client, scoring="contains", category="기본", **extra):
    body = {"title": "수도", "prompt": "한국의 수도는?", "scoring": scoring, "category": category, "expected": "서울" if scoring != "manual" else "", **extra}
    response = client.post(f"{API}/questions", json=body)
    assert response.status_code == 201
    return response.json()["id"]


def wait(client, run_id, until=lambda d: d["status"] != "running"):
    for _ in range(200):
        detail = client.get(f"{API}/runs/{run_id}").json()
        if until(detail):
            return detail
        time.sleep(0.02)
    raise AssertionError("끝나지 않음")


def start(client, questions, models, **extra):
    return client.post(f"{API}/runs", json={"question_ids": questions, "model_ids": models, **extra})


def test_auto_score():
    assert auto_score("exact", "서울", " 서울\n") == 100
    assert auto_score("exact", "서울", "서울입니다") == 0
    assert auto_score("contains", "Seoul", "it is SEOUL") == 100
    assert auto_score("exact", "서울", "\u1109\u1165\u110b\u116e\u11af") == 100


def test_question_validation(env):
    assert env.post(f"{API}/questions", json={"title": "a", "prompt": "b", "scoring": "exact"}).status_code == 422
    qid = question(env)
    body = {"title": "새", "prompt": "b", "scoring": "manual"}
    assert env.put(f"{API}/questions/{qid}", json=body).json()["title"] == "새"
    assert env.put(f"{API}/questions/999", json=body).status_code == 404


def test_failure_does_not_stop_others_and_is_not_zero(env):
    run = start(env, [question(env), question(env, "exact")], ["good", "wrong", "broken"]).json()["id"]
    detail = wait(env, run)
    assert detail["status"] == "done" and detail["finished"] == 6 and detail["failed"] == 2
    summary = {s["model"]["id"]: s for s in detail["summary"]}
    assert (summary["good"]["score"], summary["good"]["rank"], summary["good"]["provisional"]) == (50, 1, False)
    assert (summary["wrong"]["score"], summary["wrong"]["rank"]) == (0, 2)
    broken = summary["broken"]
    assert broken["score"] is None and broken["rank"] is None and broken["failure_rate"] == 100 and broken["provisional"]


def test_api_needs_exact_confirmation(env):
    q = question(env)
    body = {"question_ids": [q], "model_ids": ["paid", "good"]}
    assert env.post(f"{API}/runs/preview", json=body).json() == {"total_calls": 2, "api_calls": 1, "subscription_calls": 1, "local_calls": 0}
    assert start(env, [q], ["paid", "good"]).status_code == 409
    assert env.adapters["api"].order == []
    run = start(env, [q], ["paid", "good"], confirmed_api_calls=1)
    assert run.status_code == 201
    wait(env, run.json()["id"])


def test_local_models_run_grouped(env):
    run = start(env, [question(env), question(env)], ["l1", "l2"]).json()["id"]
    wait(env, run)
    assert env.adapters["local"].order == ["l1", "l1", "l2", "l2"]


def test_cancel_keeps_finished(env):
    q = question(env)
    run = start(env, [q], ["good", "slow"]).json()["id"]
    wait(env, run, lambda d: d["finished"] == 1)
    assert start(env, [q], ["good"]).status_code == 409
    assert env.delete(f"{API}/runs/{run}").status_code == 409
    assert env.post(f"{API}/runs/{run}/cancel").status_code == 204
    detail = env.get(f"{API}/runs/{run}").json()
    assert detail["status"] == "cancelled"
    assert {r["model"]["id"]: r["status"] for r in detail["results"]} == {"good": "done", "slow": "cancelled"}
    assert env.post(f"{API}/runs/{run}/cancel").status_code == 409


def test_blind_grading_hides_until_all_scored(env):
    run = start(env, [question(env, "manual")], ["good", "wrong", "broken"]).json()["id"]
    detail = wait(env, run)
    assert detail["to_grade"] == 2
    hidden = [r for r in detail["results"] if r["text_hidden"]]
    assert len(hidden) == 2 and all(r["text"] is None and r["latency_ms"] is None for r in hidden)
    raw = env.get(f"{API}/runs/{run}/grading")
    assert not any(name in raw.text for name in ("good", "wrong", "latency"))
    items = raw.json()[0]["items"]
    points = {i["result_id"]: (5 if "서울" in i["text"] else 2) for i in items}
    first, second = points
    assert env.put(f"{API}/results/{first}/score", json={"points": points[first]}).status_code == 204
    partial = env.get(f"{API}/runs/{run}").json()
    assert all(s["scored"] == 0 for s in partial["summary"]) and all(r["score"] is None for r in partial["results"])
    assert env.put(f"{API}/results/{second}/score", json={"points": 6}).status_code == 422
    env.put(f"{API}/results/{second}/score", json={"points": points[second]})
    done = env.get(f"{API}/runs/{run}").json()
    scores = {s["model"]["id"]: s["manual_score"] for s in done["summary"]}
    assert scores == {"good": 100, "wrong": 25, "broken": None}
    assert env.get(f"{API}/runs/{run}/grading").json() == []
    assert env.put(f"{API}/results/{first}/score", json={"points": 1}).status_code == 409


def test_history_survives_changes(env):
    q = question(env)
    run = start(env, [q], ["good"]).json()["id"]
    before = wait(env, run)
    env.delete(f"{API}/questions/{q}")
    env.selector.delete_model("good")
    assert env.get(f"{API}/runs/{run}").json() == before
    assert start(env, [q], ["good"]).status_code == 404


def test_category_filter(env):
    run = start(env, [question(env, category="가"), question(env, category="나")], ["good"]).json()["id"]
    wait(env, run)
    detail = env.get(f"{API}/runs/{run}", params={"category": "가"}).json()
    assert len(detail["results"]) == 1 and detail["categories"] == ["가", "나"] and detail["summary"][0]["total"] == 1


def test_restart_marks_interrupted(env):
    run = start(env, [question(env)], ["slow"]).json()["id"]
    other = Store(env.dir / "benchmark.db")
    other.mark_interrupted()
    assert other.run(run)["status"] == "interrupted"
