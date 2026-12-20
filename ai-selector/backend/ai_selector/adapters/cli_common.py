"""구독 CLI 공통: 실행, 환경변수 정리, 프로세스 종료, 로그인 확인."""

import asyncio
import os
import shutil
import signal
import sys
import tempfile
import time
from abc import abstractmethod
from dataclasses import dataclass

from ..schemas import ErrorCode, ModelInfo
from .base import Adapter, AdapterError

LOGIN_CACHE_SEC = 300


@dataclass
class CliResult:
    returncode: int
    stdout: str
    stderr: str


def _kill_tree_posix(pid: int) -> None:
    try:
        os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        pass


async def _cleanup(proc: asyncio.subprocess.Process) -> None:
    """남은 자식 프로세스까지 종료한다."""
    if sys.platform == "win32":
        if proc.returncode is None:
            killer = await asyncio.create_subprocess_exec(
                "taskkill", "/T", "/F", "/PID", str(proc.pid),
                stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL,
            )
            await killer.wait()
    else:
        # 새 세션으로 띄웠으므로 pid가 곧 프로세스 그룹 번호다.
        _kill_tree_posix(proc.pid)
    if proc.returncode is None:
        await proc.wait()


async def run_cli(args: list[str], *, stdin: str = "", env: dict[str, str], cwd: str) -> CliResult:
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        env=env,
        cwd=cwd,
        start_new_session=sys.platform != "win32",
    )
    try:
        out, err = await proc.communicate(stdin.encode("utf-8"))
    finally:
        await asyncio.shield(_cleanup(proc))
    return CliResult(proc.returncode or 0, out.decode("utf-8", "replace"), err.decode("utf-8", "replace"))


class CliAdapter(Adapter):
    """계정 로그인으로 실행하는 CLI의 공통 부분."""

    model_required = False
    command: str
    display: str
    install_hint: str
    login_hint: str
    # 이 값이나 접두사로 시작하는 환경변수는 자식 프로세스에 넘기지 않는다.
    blocked_env: tuple[str, ...] = ()

    def __init__(self) -> None:
        self._login_ok_until = 0.0

    def executable(self) -> str:
        path = shutil.which(self.command)
        if not path:
            raise AdapterError(ErrorCode.NOT_INSTALLED, f"{self.display}가 설치되어 있지 않습니다. {self.install_hint}")
        return path

    def child_env(self) -> dict[str, str]:
        blocked = tuple(name.upper() for name in self.blocked_env)
        return {k: v for k, v in os.environ.items() if not k.upper().startswith(blocked)}

    async def run(self, args: list[str], stdin: str = "") -> CliResult:
        exe = self.executable()
        # 프로젝트 파일이 답변에 영향을 주지 않도록 빈 임시 폴더에서 실행한다.
        with tempfile.TemporaryDirectory(prefix="ai-selector-", ignore_cleanup_errors=True) as cwd:
            return await run_cli([exe, *args], stdin=stdin, env=self.child_env(), cwd=cwd)

    @abstractmethod
    async def verify_login(self) -> None:
        """구독 계정으로 로그인되어 있지 않으면 AdapterError를 던진다."""

    async def check(self, model: ModelInfo) -> None:
        self._login_ok_until = 0.0
        await self.prepare(model)

    async def prepare(self, model: ModelInfo) -> None:
        self.executable()
        if time.monotonic() < self._login_ok_until:
            return
        await self.verify_login()
        self._login_ok_until = time.monotonic() + LOGIN_CACHE_SEC

    def not_logged_in(self, detail: str = "") -> AdapterError:
        self._login_ok_until = 0.0
        return AdapterError(ErrorCode.NOT_LOGGED_IN, f"{detail or self.display + '에 로그인되어 있지 않습니다.'} {self.login_hint}")


def shorten(text: str, limit: int = 300) -> str:
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit] + "…"
