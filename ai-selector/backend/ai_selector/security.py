"""내 PC에서만 쓰기 위한 요청 검사."""

from collections.abc import Sequence

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def local_origins(*ports: int) -> list[str]:
    return [f"http://{host}:{port}" for port in ports for host in ("127.0.0.1", "localhost")]


def install_local_guard(app: FastAPI, allowed_origins: Sequence[str]) -> None:
    """다른 웹사이트가 브라우저를 통해 AI를 몰래 호출하지 못하게 막는다."""
    allowed = set(allowed_origins)

    @app.middleware("http")
    async def check_origin(request: Request, call_next):
        origin = request.headers.get("origin")
        if request.method not in SAFE_METHODS and origin is not None and origin not in allowed:
            return JSONResponse({"detail": "허용되지 않은 주소에서 보낸 요청입니다."}, status_code=403)
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=list(allowed), allow_methods=["*"], allow_headers=["content-type"])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])
