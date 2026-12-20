"""Antigravity CLI 어댑터(Gemini, Google 계정 로그인).

개인 계정의 Gemini CLI 지원이 끝나 공식 후속 도구인 agy를 쓴다.
"""

import json
import re

from ..schemas import MODEL_NAME_PATTERN, AdapterInfo, AskRequest, ErrorCode, ModelInfo
from .base import AdapterError, AdapterReply
from .cli_common import CliAdapter, shorten

# 이번 실행에만 적용되는 설정. 파일, 명령, 웹, MCP 도구를 모두 거부한다.
SETTINGS = {
    "agentMode": "default",
    "permissions": {"deny": [f"{action}(*)" for action in ("command", "read_file", "write_file", "read_url", "execute_url", "mcp")]},
}


class AntigravityCliAdapter(CliAdapter):
    info = AdapterInfo(adapter="antigravity_cli", provider="Gemini", label="Antigravity CLI", access="subscription", billable=False, can_list_models=True)
    command = "agy"
    display = "Antigravity CLI"
    install_hint = "https://antigravity.google/download 에서 CLI를 설치하세요."
    login_hint = "터미널에서 `agy login`을 실행해 Google 계정으로 로그인하세요."
    # API 키가 없으면 agy는 API 과금 설정에서 실행을 거부하므로 요금이 생기지 않는다.
    blocked_env = ("GEMINI_", "GOOGLE_", "AGY_ADC_AUTH")

    async def verify_login(self) -> None:
        result = await self.run(["login", "--status"])
        if result.returncode != 0:
            raise self.not_logged_in()

    async def list_models(self, base_url: str | None = None) -> list[str]:
        result = await self.run(["models"])
        # 한 줄에 하나씩 "모델명   설명" 형식으로 나온다.
        rows = [re.split(r"\s{2,}|\t", line.strip()) for line in result.stdout.splitlines()]
        names = [row[0] for row in rows if len(row) > 1 and re.match(MODEL_NAME_PATTERN, row[0])]
        if not names:
            raise self._error(result.stderr or result.stdout or "모델 목록이 비어 있습니다.")
        return names

    async def ask(self, model: ModelInfo, request: AskRequest) -> AdapterReply:
        args = [
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--disable-slash-commands",
            "--settings", json.dumps(SETTINGS),
        ]
        if model.model:
            args += ["--model", model.model]
        message = {"event": "user", "message": {"content": request.prompt}}
        result = await self.run(args, json.dumps(message, ensure_ascii=False) + "\n")
        reply = self.parse(result.stdout, result.stderr)
        if request.options.temperature is not None:
            reply.warnings.append("Gemini 구독 방식은 temperature를 지원하지 않아 무시했습니다.")
        return reply

    def parse(self, stdout: str, stderr: str = "") -> AdapterReply:
        final = None
        for line in stdout.splitlines():
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if not isinstance(event, dict):
                continue
            if event.get("event") == "result":
                final = event.get("result") or {}
            elif "event" not in event and "status" in event:
                final = event  # 시작 전에 실패하면 결과만 바로 나올 수 있다.
        if final is None:
            raise self._error(stderr or stdout or "응답이 없습니다.")
        if final.get("status") != "SUCCESS":
            raise self._error(str(final.get("error") or stderr or final.get("status")))
        text = (final.get("response") or "").strip()
        if not text:
            raise AdapterError(ErrorCode.UNKNOWN, f"Gemini가 빈 답변을 보냈습니다. {shorten(stderr)}".strip())
        usage = final.get("usage") or {}
        return AdapterReply(text, usage.get("input_tokens"), usage.get("output_tokens"))

    def _error(self, raw: str) -> AdapterError:
        lowered = raw.lower()
        if "invalid model" in lowered or "not recognized as a known model" in lowered:
            return AdapterError(ErrorCode.MODEL_NOT_FOUND, "모델을 찾을 수 없습니다. 터미널에서 `agy models`로 쓸 수 있는 모델명을 확인하세요.")
        if any(word in lowered for word in ("quota", "rate limit", "resource_exhausted", "429")):
            return AdapterError(ErrorCode.RATE_LIMITED, f"Gemini 사용 한도에 도달했습니다. 잠시 뒤 다시 시도하세요. {shorten(raw)}")
        if "gemini_api_key" in lowered:
            return self.not_logged_in("Antigravity CLI가 구독이 아닌 API 키를 쓰도록 설정되어 있습니다.")
        if any(word in lowered for word in ("authentication", "unauthenticated", "sign in", "signed in", "agy login")):
            return self.not_logged_in()
        return AdapterError(ErrorCode.UNKNOWN, f"Gemini 호출에 실패했습니다. {shorten(raw)}")
