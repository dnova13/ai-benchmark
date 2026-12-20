"""Claude Code CLI 어댑터(구독)."""

import json

from . import known_models
from ..schemas import AdapterInfo, AskRequest, ErrorCode, ModelInfo
from .base import AdapterError, AdapterReply
from .cli_common import CliAdapter, shorten


class ClaudeCliAdapter(CliAdapter):
    info = AdapterInfo(adapter="claude_cli", provider="Claude", label="Claude Code CLI", access="subscription", billable=False, can_list_models=True)
    command = "claude"
    display = "Claude Code CLI"
    install_hint = "Claude Code를 설치한 뒤 다시 확인하세요."
    login_hint = "터미널에서 `claude auth login`으로 구독 계정에 로그인하세요."
    # API 키, 다른 서버 주소, Bedrock/Vertex 설정이 구독을 대신하지 않게 한다.
    blocked_env = ("ANTHROPIC_", "CLAUDE_CODE_USE_", "CLAUDECODE")

    async def list_models(self, base_url: str | None = None) -> list[str]:
        # CLI에 목록 명령이 없어 공식 문서의 모델을 보여준다.
        # Fable은 요금제에 따라 크레딧이 따로 필요해, 처음 선택되지 않게 뒤로 보낸다.
        return sorted(known_models.CLAUDE, key=lambda name: name.startswith("claude-fable"))

    async def verify_login(self) -> None:
        result = await self.run(["auth", "status"])
        try:
            status = json.loads(result.stdout)
        except json.JSONDecodeError:
            raise AdapterError(ErrorCode.UNKNOWN, "Claude 로그인 상태를 읽지 못했습니다. Claude Code를 업데이트해 보세요.")
        if not status.get("loggedIn"):
            raise self.not_logged_in()
        if not status.get("subscriptionType"):
            raise self.not_logged_in("구독이 아닌 방식으로 로그인되어 있습니다.")

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        args = [
            "-p", "--output-format", "json",
            "--tools", "",
            "--safe-mode",
            "--strict-mcp-config",
            "--disable-slash-commands",
            "--no-session-persistence",
            "--system-prompt", "You are a helpful assistant.",
        ]
        if model.model:
            args += ["--model", model.model]
        result = await self.run(args, request.prompt)
        reply = self.parse(result.stdout, result.stderr)
        if request.options.temperature is not None:
            reply.warnings.append("Claude 구독 방식은 temperature를 지원하지 않아 무시했습니다.")
        return reply

    def parse(self, stdout: str, stderr: str = "") -> AdapterReply:
        data = None
        for line in [stdout, *reversed(stdout.splitlines())]:
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(data, dict) and data.get("type") == "result":
                break
            data = None
        if data is None:
            raise AdapterError(ErrorCode.UNKNOWN, f"Claude 응답을 읽지 못했습니다. {shorten(stderr or stdout)}")

        text = data.get("result") or ""
        if data.get("is_error"):
            raise self._error(data.get("api_error_status"), text)
        if not text:
            raise AdapterError(ErrorCode.UNKNOWN, "Claude가 빈 답변을 보냈습니다.")

        usage = data.get("usage") or {}
        parts = [usage.get(k) for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")]
        known = [p for p in parts if p is not None]
        warnings = []
        if data.get("stop_reason") == "max_tokens":
            warnings.append("길이 제한으로 답변이 잘렸습니다.")
        if data.get("stop_reason") == "refusal":
            warnings.append("모델이 답변을 거절했습니다.")
        return AdapterReply(text, sum(known) if known else None, usage.get("output_tokens"), warnings=warnings)

    def _error(self, status: int | None, text: str) -> AdapterError:
        lowered = text.lower()
        if status == 404:
            return AdapterError(ErrorCode.MODEL_NOT_FOUND, "모델을 찾을 수 없습니다. 모델명과 구독에서 쓸 수 있는 모델인지 확인하세요.")
        if "requires usage credits" in lowered:
            return AdapterError(ErrorCode.RATE_LIMITED, "이 모델은 구독과 별도로 사용 크레딧이 필요합니다. 다른 모델을 고르거나 Claude 설정에서 크레딧을 확인하세요.")
        if status == 429 or "usage limit" in lowered or "limit reached" in lowered or "hit your" in lowered:
            return AdapterError(ErrorCode.RATE_LIMITED, f"Claude 사용 한도에 도달했습니다. 잠시 뒤 다시 시도하세요. {shorten(text)}")
        if status in (401, 403) or "/login" in lowered:
            return self.not_logged_in()
        return AdapterError(ErrorCode.UNKNOWN, f"Claude 호출에 실패했습니다. {shorten(text)}")
