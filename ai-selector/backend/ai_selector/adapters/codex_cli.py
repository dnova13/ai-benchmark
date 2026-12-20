"""Codex CLI 어댑터(ChatGPT 구독)."""

import json
import re

from ..schemas import AdapterInfo, AskRequest, ErrorCode, ModelInfo
from .base import AdapterError, AdapterReply
from .cli_common import CliAdapter, shorten

# 질문과 답변에 필요 없는 도구와 확장 기능을 끈다.
DISABLED_FEATURES = (
    "apps", "plugins", "remote_plugin", "shell_tool", "unified_exec", "view_image", "image_generation",
    "multi_agent", "hooks", "goals", "skill_search", "tool_suggest", "browser_use", "browser_use_external",
    "computer_use", "in_app_browser", "sleep_tool", "shell_snapshot",
)
CONFIG = (
    "project_doc_max_bytes=0",
    'web_search="disabled"',
    "skills.include_instructions=false",
    "include_permissions_instructions=false",
    "include_environment_context=false",
    "include_apps_instructions=false",
)


class CodexCliAdapter(CliAdapter):
    info = AdapterInfo(adapter="codex_cli", provider="GPT", label="Codex CLI", access="subscription", billable=False, can_list_models=True)
    command = "codex"
    display = "Codex CLI"
    install_hint = "터미널에서 `npm install -g @openai/codex`로 설치하세요."
    login_hint = "터미널에서 `codex login`을 실행해 ChatGPT 계정으로 로그인하세요."
    blocked_env = ("OPENAI_", "CODEX_API_KEY")

    async def list_models(self, base_url: str | None = None) -> list[str]:
        result = await self.run(["debug", "models"])
        try:
            models = json.loads(result.stdout)["models"]
            # 숨김으로 표시된 이전 버전도 실제로 쓸 수 있어 함께 보여준다. 내부용(codex-auto-review 등)은 뺀다.
            numbered = [m for m in models if re.match(r"gpt-\d", m["slug"])]
            names = [m["slug"] for m in sorted(numbered, key=lambda m: m.get("visibility") != "list")]
        except (ValueError, KeyError, TypeError):
            names = []
        if not names:
            raise AdapterError(ErrorCode.UNKNOWN, "Codex의 모델 목록을 읽지 못했습니다. 모델명을 직접 입력하거나 비워두세요.")
        return names

    async def verify_login(self) -> None:
        result = await self.run(["login", "status"])
        output = f"{result.stdout}\n{result.stderr}".lower()
        if "using chatgpt" in output:
            return
        if "api key" in output:
            raise self.not_logged_in("Codex가 구독이 아닌 API 키로 로그인되어 있습니다.")
        raise self.not_logged_in()

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        args = [
            "exec", "--json", "--ephemeral", "--ignore-user-config", "--ignore-rules",
            "--skip-git-repo-check", "--sandbox", "read-only", "--color", "never",
        ]
        for feature in DISABLED_FEATURES:
            args += ["-c", f"features.{feature}=false"]
        for item in CONFIG:
            args += ["-c", item]
        if model.model:
            args += ["--model", model.model]
        args.append("-")  # 질문을 stdin으로 읽는다.
        result = await self.run(args, request.prompt)
        reply = self.parse(result.stdout, result.stderr)
        if request.options.temperature is not None:
            reply.warnings.append("GPT 구독 방식은 temperature를 지원하지 않아 무시했습니다.")
        return reply

    def parse(self, stdout: str, stderr: str = "") -> AdapterReply:
        text, usage, failure = None, {}, None
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue
            kind = event.get("type")
            if kind == "item.completed" and (event.get("item") or {}).get("type") == "agent_message":
                text = event["item"].get("text")
            elif kind == "turn.completed":
                usage = event.get("usage") or {}
            elif kind == "turn.failed":
                failure = (event.get("error") or {}).get("message") or "알 수 없는 오류"
        if failure:
            raise self._error(failure)
        if not text:
            raise AdapterError(ErrorCode.UNKNOWN, f"GPT 답변을 받지 못했습니다. {shorten(stderr)}")
        return AdapterReply(text, usage.get("input_tokens"), usage.get("output_tokens"))

    def _error(self, raw: str) -> AdapterError:
        status, code, message = None, "", raw
        try:
            data = json.loads(raw)
            status = data.get("status")
            code = (data.get("error") or {}).get("code") or ""
            message = (data.get("error") or {}).get("message") or raw
        except (json.JSONDecodeError, AttributeError):
            pass
        lowered = message.lower()
        if code == "model_not_found" or status == 404:
            return AdapterError(ErrorCode.MODEL_NOT_FOUND, f"모델을 찾을 수 없습니다. 모델명을 확인하세요. {shorten(message)}")
        if status == 429 or "usage limit" in lowered or "rate limit" in lowered:
            return AdapterError(ErrorCode.RATE_LIMITED, f"ChatGPT 사용 한도에 도달했습니다. 잠시 뒤 다시 시도하세요. {shorten(message)}")
        if status in (401, 403) or "401" in lowered:
            return self.not_logged_in()
        return AdapterError(ErrorCode.UNKNOWN, f"GPT 호출에 실패했습니다. {shorten(message)}")
