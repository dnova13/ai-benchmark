import asyncio

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from ai_selector import AISelectorService, create_router, install_local_guard, local_origins
from ai_selector.schemas import AskRequest, ErrorCode, ModelCreate
from fakes import FakeAdapter


def make(tmp_path, *adapters):
    return AISelectorService(tmp_path / "t.db", adapters or [FakeAdapter()])


def ask(model_id, **options):
    return AskRequest(model_id=model_id, prompt="안녕", options=options)


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    install_local_guard(app, local_origins(5180))
    app.include_router(create_router(make(tmp_path, FakeAdapter(), FakeAdapter("api", "api"), FakeAdapter("bad", error=ErrorCode.NOT_RUNNING))))
    return TestClient(app, base_url="http://127.0.0.1")


def test_ask_returns_common_shape(tmp_path):
    service = make(tmp_path)
    service.add_model(ModelCreate(id="a", name="A", adapter="fake"))
    result = asyncio.run(service.ask(ask("a")))
    assert result.ok and result.text == "답변: 안녕"
    assert (result.input_tokens, result.output_tokens, result.tokens_per_sec) == (3, 5, None)


def test_timeout(tmp_path):
    service = make(tmp_path, FakeAdapter(delay=5))
    service.add_model(ModelCreate(id="a", name="A", adapter="fake"))
    result = asyncio.run(service.ask(ask("a", timeout_sec=0.05)))
    assert not result.ok and result.error.code == ErrorCode.TIMEOUT
    assert result.latency_ms < 2000


@pytest.mark.parametrize("access,peak", [("local", 1), ("subscription", 3)])
def test_only_local_runs_one_at_a_time(tmp_path, access, peak):
    adapter = FakeAdapter(access=access, delay=0.05)
    service = make(tmp_path, adapter)
    for i in range(3):
        service.add_model(ModelCreate(id=f"m{i}", name=f"M{i}", adapter="fake", model="x"))

    async def run():
        return await asyncio.gather(*(service.ask(ask(f"m{i}")) for i in range(3)))

    results = asyncio.run(run())
    assert adapter.peak == peak
    # 순서를 기다린 시간은 소요 시간에 들어가지 않는다.
    assert all(r.ok and r.latency_ms < 100 for r in results)


def test_waiting_does_not_consume_timeout(tmp_path):
    service = make(tmp_path, FakeAdapter(access="local", delay=0.1))
    service.add_model(ModelCreate(id="a", name="A", adapter="fake", model="x"))

    async def run():
        return await asyncio.gather(*(service.ask(ask("a", timeout_sec=0.18)) for _ in range(3)))

    assert all(r.ok for r in asyncio.run(run()))


def test_unexpected_exception_becomes_unknown(tmp_path):
    adapter = FakeAdapter()

    async def boom(model, request):
        raise ValueError("secret detail")

    adapter.ask = boom
    service = make(tmp_path, adapter)
    service.add_model(ModelCreate(id="a", name="A", adapter="fake"))
    result = asyncio.run(service.ask(ask("a")))
    assert result.error.code == ErrorCode.UNKNOWN and "secret" not in result.error.message


def test_crud(client):
    created = client.post("/models", json={"name": "클로드", "adapter": "fake"})
    assert created.status_code == 201
    model = created.json()
    assert model["kind"] == "cloud" and model["model"] is None
    path = f"/models/{model['id']}"
    assert client.patch(path, json={"name": "새 이름"}).json()["name"] == "새 이름"
    assert client.post("/models", json={"name": "새 이름", "adapter": "fake"}).status_code == 409
    assert client.patch(path, json={"name": None}).status_code == 422
    assert client.patch(path, json={"enabled": False}).json()["enabled"] is False
    assert client.post("/ask", json={"model_id": model["id"], "prompt": "q"}).status_code == 422
    assert client.delete(path).status_code == 204
    assert client.delete(path).status_code == 404


@pytest.mark.parametrize("body", [
    {"name": "x", "adapter": "shell"},
    {"name": "x", "adapter": "fake", "model": "--dangerous"},
    {"name": "x", "adapter": "fake", "model": "a b"},
    {"name": "x", "adapter": "fake", "model": "a/../b"},
    {"name": "x", "adapter": "fake", "command": "rm"},
    {"name": "x", "adapter": "api"},
    {"name": " ", "adapter": "fake"},
])
def test_rejects_bad_registration(client, body):
    assert client.post("/models", json=body).status_code == 422


def test_ask_status_codes(client):
    client.post("/models", json={"id": "bad", "name": "B", "adapter": "bad"})
    failed = client.post("/ask", json={"model_id": "bad", "prompt": "q"})
    assert failed.status_code == 200 and failed.json()["error"]["code"] == "NOT_RUNNING"
    assert client.post("/ask", json={"model_id": "none", "prompt": "q"}).status_code == 404
    assert client.post("/ask", json={"model_id": "bad", "prompt": "  "}).status_code == 422
    assert client.post("/models/bad/test").json()["ready"] is False
    assert client.get("/adapters/bad/models").json()["error"]["code"] == "NOT_RUNNING"
    assert client.get("/adapters/none/models").status_code == 404


def test_blocks_other_sites(client):
    body = {"name": "x", "adapter": "fake"}
    assert client.post("/models", json=body, headers={"origin": "https://evil.example"}).status_code == 403
    assert client.post("/models", json=body, headers={"origin": "null"}).status_code == 403
    assert client.post("/models", json=body, headers={"origin": "http://localhost:5180"}).status_code == 201
    assert client.get("/models", headers={"host": "evil.example"}).status_code == 400
