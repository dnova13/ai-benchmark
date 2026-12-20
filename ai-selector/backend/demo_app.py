"""모듈만 단독으로 확인하는 앱. 실행: python demo_app.py"""

from pathlib import Path

import uvicorn
from fastapi import FastAPI

from ai_selector import AISelectorService, create_router, install_local_guard, local_origins

PORT = 8020
service = AISelectorService(Path(__file__).parent / "data" / "ai_selector.db")
app = FastAPI(title="AI 선택 모듈 확인용")
install_local_guard(app, local_origins(PORT, 5185))
app.include_router(create_router(service), prefix="/api/ai")

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=PORT)
