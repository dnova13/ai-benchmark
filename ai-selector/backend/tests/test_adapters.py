import asyncio
import json
import os
import stat
import sys
import time

import httpx
import pytest

from ai_selector import AISelectorService
from ai_selector.adapters import AdapterError
from ai_selector.adapters.antigravity_cli import AntigravityCliAdapter
from ai_selector.adapters.claude_api import ClaudeApiAdapter
from ai_selector.adapters.claude_cli import ClaudeCliAdapter
from ai_selector.adapters.codex_cli import CodexCliAdapter
from ai_selector.adapters.gemini_api import GeminiApiAdapter
from ai_selector.adapters.ollama import OllamaAdapter
from ai_selector.adapters.openai_api import OpenAIApiAdapter
from ai_selector.schemas import AskRequest, ErrorCode, ModelCreate, ModelInfo

posix_only = pytest.mark.skipif(sys.platform == "win32", reason="가짜 실행 파일을 sh로 만든다")


def model(adapter="x", name="m"):
    return ModelInfo(id="a", name="A", kind="cloud", adapter=adapter, model=name)


def request(**options):
    return AskRequest(model_id="a", prompt="한글 질문", options=options)


def mock(handler):
    return httpx.MockTransport(handler)


def code_of(coro):
    with pytest.raises(AdapterError) as caught:
        asyncio.run(coro)
    return caught.value.code


# --- Ollama ---

TAGS = {"models": [{"name": "qwen:latest"}, {"name": "gemma:2b"}, {"name": "big:120b-cloud"}, {"name": "r:1", "remote_host": "https://x"}]}


def test_ollama_ask_and_speed():
    def handler(req):
        body = json.loads(req.content)
        assert body["stream"] is False and body["options"] == {"temperature": 0.5} and body["prompt"] == "한글 질문"
        return httpx.Response(200, json={"response": "답", "prompt_eval_count": 7, "eval_count": 50, "eval_duration": 2_000_000_000, "load_duration": 3_000_000_000})

    reply = asyncio.run(OllamaAdapter(transport=mock(handler)).ask(model(), request(temperature=0.5)))
    assert (reply.text, reply.input_tokens, reply.output_tokens, reply.tokens_per_sec) == ("답", 7, 50, 25.0)
    assert "3.0초" in reply.warnings[0]


def test_ollama_missing_values_stay_null():
    reply = asyncio.run(OllamaAdapter(transport=mock(lambda r: httpx.Response(200, json={"response": "답"}))).ask(model(), request()))
    assert reply.tokens_per_sec is None and reply.output_tokens is None and reply.warnings == []


def test_ollama_lists_only_local_and_checks():
    adapter = OllamaAdapter(transport=mock(lambda r: httpx.Response(200, json=TAGS)))
    assert asyncio.run(adapter.list_models()) == ["qwen:latest", "gemma:2b"]
    asyncio.run(adapter.check(model(name="qwen")))
    assert code_of(adapter.check(model(name="big:120b-cloud"))) == ErrorCode.MODEL_NOT_FOUND


def test_ollama_not_running():
    assert code_of(OllamaAdapter("http://127.0.0.1:9").check(model())) == ErrorCode.NOT_RUNNING


# --- API ---

API = [(ClaudeApiAdapter, "ANTHROPIC_API_KEY"), (OpenAIApiAdapter, "OPENAI_API_KEY"), (GeminiApiAdapter, "GEMINI_API_KEY")]
ANSWERS = {
    ClaudeApiAdapter: {"content": [{"type": "thinking", "thinking": "음"}, {"type": "text", "text": "답"}], "stop_reason": "end_turn", "usage": {"input_tokens": 2, "cache_read_input_tokens": 5, "output_tokens": 9}},
    OpenAIApiAdapter: {"status": "completed", "output": [{"type": "reasoning"}, {"type": "message", "content": [{"type": "output_text", "text": "답"}]}], "usage": {"input_tokens": 7, "output_tokens": 9}},
    GeminiApiAdapter: {"candidates": [{"content": {"parts": [{"text": "생각", "thought": True}, {"text": "답"}]}, "finishReason": "STOP"}], "usageMetadata": {"promptTokenCount": 7, "candidatesTokenCount": 4, "thoughtsTokenCount": 5}},
}


@pytest.mark.parametrize("cls,env", API)
def test_api_answer(cls, env, monkeypatch):
    monkeypatch.setenv(env, "secret-key")

    def handler(req):
        assert "secret-key" in " ".join(req.headers.values())
        assert "secret-key" not in str(req.url)
        return httpx.Response(200, json=ANSWERS[cls])

    reply = asyncio.run(cls(mock(handler)).ask(model(), request()))
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("답", 7, 9)


@pytest.mark.parametrize("cls,env", API)
def test_api_errors(cls, env, monkeypatch):
    monkeypatch.delenv(env, raising=False)
    assert code_of(cls().ask(model(), request())) == ErrorCode.NO_API_KEY
    monkeypatch.setenv(env, "secret-key")
    for status, expected in [(401, "NO_API_KEY"), (404, "MODEL_NOT_FOUND"), (429, "RATE_LIMITED"), (500, "UNKNOWN")]:
        adapter = cls(mock(lambda r: httpx.Response(status, json={"error": {"message": "bad secret-key"}})))
        with pytest.raises(AdapterError) as caught:
            asyncio.run(adapter.ask(model(), request()))
        assert caught.value.code == expected and "secret-key" not in caught.value.message


@pytest.mark.parametrize("cls,env", API)
def test_api_drops_rejected_temperature(cls, env, monkeypatch):
    monkeypatch.setenv(env, "k")
    bodies = []

    def handler(req):
        bodies.append(req.content.decode())
        if "temperature" in bodies[-1]:
            return httpx.Response(400, json={"error": {"message": "temperature is not supported"}})
        return httpx.Response(200, json=ANSWERS[cls])

    adapter = cls(mock(handler))
    for _ in range(2):
        assert "temperature" in asyncio.run(adapter.ask(model(), request(temperature=0.1))).warnings[0]
    assert len(bodies) == 3


def test_model_lists(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "k")
    monkeypatch.setenv("GEMINI_API_KEY", "k")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "k")
    data = {"data": [{"id": "gpt-x"}, {"id": "text-embedding-3"}]}
    assert asyncio.run(OpenAIApiAdapter(mock(lambda r: httpx.Response(200, json=data))).list_models()) == ["gpt-x"]

    def gemini(req):
        if "pageToken" in str(req.url):
            return httpx.Response(200, json={"models": [{"name": "models/b", "supportedGenerationMethods": ["generateContent"]}]})
        return httpx.Response(200, json={"models": [{"name": "models/e", "supportedGenerationMethods": ["embedContent"]}], "nextPageToken": "t"})

    assert asyncio.run(GeminiApiAdapter(mock(gemini)).list_models()) == ["b"]

    def claude(req):
        more = "after_id" not in str(req.url)
        return httpx.Response(200, json={"data": [{"id": "c1" if more else "c2"}], "has_more": more, "last_id": "c1"})

    assert asyncio.run(ClaudeApiAdapter(mock(claude)).list_models()) == ["c1", "c2"]


# --- CLI ---

def test_claude_parse():
    adapter = ClaudeCliAdapter()
    ok = {"type": "result", "is_error": False, "result": "답", "stop_reason": "end_turn", "usage": {"input_tokens": 2, "cache_creation_input_tokens": 804, "cache_read_input_tokens": 0, "output_tokens": 11}}
    reply = adapter.parse("[claude-code:note] {}\n" + json.dumps(ok))
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("답", 806, 11)
    for status, text, code in [(404, "model", "MODEL_NOT_FOUND"), (429, "x", "RATE_LIMITED"), (None, "Please run /login", "NOT_LOGGED_IN"), (500, "x", "UNKNOWN")]:
        with pytest.raises(AdapterError) as caught:
            adapter.parse(json.dumps({"type": "result", "is_error": True, "result": text, "api_error_status": status}))
        assert caught.value.code == code


def test_codex_parse():
    adapter = CodexCliAdapter()
    lines = [
        {"type": "item.completed", "item": {"type": "error", "message": "경고"}},
        {"type": "item.completed", "item": {"type": "agent_message", "text": "답"}},
        {"type": "turn.completed", "usage": {"input_tokens": 20, "cached_input_tokens": 5, "output_tokens": 3}},
    ]
    reply = adapter.parse("\n".join(map(json.dumps, lines)))
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("답", 20, 3)
    inner = json.dumps({"status": 400, "error": {"code": "model_not_found", "message": "no"}})
    for raw, code in [(inner, "MODEL_NOT_FOUND"), ("You've hit your usage limit", "RATE_LIMITED"), ("boom", "UNKNOWN")]:
        with pytest.raises(AdapterError) as caught:
            adapter.parse(json.dumps({"type": "turn.failed", "error": {"message": raw}}))
        assert caught.value.code == code


def install_fake(tmp_path, monkeypatch, command, code):
    """진짜 CLI 대신 실행할 가짜 명령을 PATH 맨 앞에 둔다."""
    path = tmp_path / "bin" / command
    path.parent.mkdir()
    script = tmp_path / f"fake_{command}.py"
    script.write_text(f"import json, os, subprocess, sys, time\n{code}\n", encoding="utf-8")
    # 파이썬 경로에 공백이 있으면 shebang을 쓸 수 없어 sh로 감싼다.
    path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{path.parent}{os.pathsep}{os.environ['PATH']}")


def install_fake_claude(tmp_path, monkeypatch, ask_body, status=None):
    status = {"loggedIn": True, "subscriptionType": "pro"} if status is None else status
    auth = f"if sys.argv[1] == 'auth':\n    print({json.dumps(status)!r})\n    sys.exit()\n"
    install_fake(tmp_path, monkeypatch, "claude", auth + ask_body)


def run_claude(tmp_path, **options):
    service = AISelectorService(tmp_path / "t.db", [ClaudeCliAdapter()])
    service.add_model(ModelCreate(id="a", name="A", adapter="claude_cli"))
    return asyncio.run(service.ask(request(**options)))


@posix_only
def test_cli_isolation_and_korean(tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "secret")
    body = """
q = sys.stdin.buffer.read().decode("utf-8")
out = {"q": q, "env": [k for k in os.environ if k.startswith("ANTHROPIC_")], "files": os.listdir(".")}
sys.stdout.buffer.write(json.dumps({"type": "result", "result": json.dumps(out, ensure_ascii=False)}, ensure_ascii=False).encode("utf-8"))
"""
    install_fake_claude(tmp_path, monkeypatch, body)
    result = run_claude(tmp_path, temperature=1)
    assert json.loads(result.text) == {"q": "한글 질문", "env": [], "files": []}
    assert "temperature" in result.warnings[0]


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


@posix_only
def test_timeout_kills_grandchildren(tmp_path, monkeypatch):
    pid_file = tmp_path / "pids"
    body = f"""
child = subprocess.Popen(["sleep", "60"])
open({str(pid_file)!r}, "w").write(f"{{os.getpid()}} {{child.pid}}")
time.sleep(60)
"""
    install_fake_claude(tmp_path, monkeypatch, body)
    started = time.monotonic()
    result = run_claude(tmp_path, timeout_sec=2)
    assert result.error.code == ErrorCode.TIMEOUT and time.monotonic() - started < 10
    pids = [int(p) for p in pid_file.read_text().split()]
    deadline = time.monotonic() + 3
    while any(map(alive, pids)) and time.monotonic() < deadline:
        time.sleep(0.05)
    assert not any(map(alive, pids))


@posix_only
@pytest.mark.parametrize("status", [{"loggedIn": False}, {"loggedIn": True, "authMethod": "api_key"}])
def test_claude_requires_subscription(tmp_path, monkeypatch, status):
    install_fake_claude(tmp_path, monkeypatch, "raise SystemExit(1)", status)
    assert run_claude(tmp_path).error.code == ErrorCode.NOT_LOGGED_IN


def test_not_installed(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert run_claude(tmp_path).error.code == ErrorCode.NOT_INSTALLED


# --- Antigravity (Gemini 구독) ---

def test_antigravity_parse():
    adapter = AntigravityCliAdapter()
    result = {"status": "SUCCESS", "response": "답\n", "usage": {"input_tokens": 10, "output_tokens": 6, "thinking_tokens": 4}}
    lines = [{"event": "init"}, {"event": "step_update"}, {"event": "result", "result": result}]
    reply = adapter.parse("\n".join(map(json.dumps, lines)))
    assert (reply.text, reply.input_tokens, reply.output_tokens) == ("답", 10, 6)

    model_error = "invalid model selection: model x is not recognized as a known model"
    for error, code in [(model_error, "MODEL_NOT_FOUND"), ("quota exceeded", "RATE_LIMITED"), ("authentication required", "NOT_LOGGED_IN"), ("GEMINI_API_KEY is not set", "NOT_LOGGED_IN"), ("boom", "UNKNOWN")]:
        failed = {"status": "ERROR", "response": "", "error": error}
        for stdout, stderr in [(json.dumps({"event": "result", "result": failed}), ""), (json.dumps(failed), ""), ("", error)]:
            with pytest.raises(AdapterError) as caught:
                adapter.parse(stdout, stderr)
            assert caught.value.code == code


FAKE_AGY = """
if sys.argv[1] == "login":
    sys.exit(0 if os.environ.get("FAKE_LOGIN") == "1" else 1)
if sys.argv[1] == "models":
    print("Available models:\\ngemini-a-high   Gemini A (High)\\ngemini-b   Gemini B")
    sys.exit()
event = json.loads(sys.stdin.buffer.read().decode("utf-8"))
settings = json.loads(sys.argv[sys.argv.index("--settings") + 1])
out = {"q": event["message"]["content"], "model": sys.argv[sys.argv.index("--model") + 1], "deny": len(settings["permissions"]["deny"]),
       "env": [k for k in os.environ if k.startswith(("GEMINI_", "GOOGLE_"))], "files": os.listdir(".")}
print(json.dumps({"event": "result", "result": {"status": "SUCCESS", "response": json.dumps(out)}}))
"""


@posix_only
def test_antigravity_run(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "secret")
    monkeypatch.setenv("GOOGLE_API_KEY", "secret")
    install_fake(tmp_path, monkeypatch, "agy", FAKE_AGY)
    service = AISelectorService(tmp_path / "t.db", [AntigravityCliAdapter()])
    service.add_model(ModelCreate(id="a", name="A", adapter="antigravity_cli", model="gemini-a-high"))
    assert asyncio.run(service.list_adapter_models("antigravity_cli")) == ["gemini-a-high", "gemini-b"]
    assert asyncio.run(service.check("a")).error.code == ErrorCode.NOT_LOGGED_IN
    monkeypatch.setenv("FAKE_LOGIN", "1")
    question = AskRequest(model_id="a", prompt="첫 줄\n둘째 줄")
    result = asyncio.run(service.ask(question))
    assert json.loads(result.text) == {"q": "첫 줄\n둘째 줄", "model": "gemini-a-high", "deny": 6, "env": [], "files": []}
