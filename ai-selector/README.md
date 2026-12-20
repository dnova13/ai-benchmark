# AI 선택 모듈

클라우드와 로컬 AI를 등록하고, 고르고, 같은 방식으로 호출합니다. 이 폴더는 다른 앱의 코드에 의존하지 않습니다.

## 다른 앱에 붙이기

### 백엔드

```bash
pip install -e 경로/ai-selector/backend
```

```python
from fastapi import FastAPI
from ai_selector import AISelectorService, create_router, install_local_guard, local_origins

service = AISelectorService("data/ai_selector.db")
app = FastAPI()
install_local_guard(app, local_origins(8000, 5173))  # 서버 포트, 화면 포트
app.include_router(create_router(service), prefix="/api/ai")
```

- 서버는 반드시 `127.0.0.1`로 여세요. 로그인 기능이 없습니다.
- 서버 프로세스는 하나만 쓰세요. 로컬 AI를 한 번에 하나씩 실행하는 순서는 프로세스 안에서만 지켜집니다.
- Windows에서는 uvicorn의 `--reload`를 쓰지 마세요. CLI를 실행하지 못할 수 있습니다.

HTTP 없이 파이썬에서 바로 부를 수도 있습니다.

```python
from ai_selector.schemas import AskRequest

answer = await service.ask(AskRequest(model_id="claude-main", prompt="안녕"))
print(answer.text if answer.ok else answer.error.message)
```

### 화면

```bash
npm install 경로/ai-selector/frontend
```

```tsx
import { AISelector, createSelectorApi } from "ai-selector";

<AISelector multiple={false} value={selectedIds} onChange={setSelectedIds} />;

const answer = await createSelectorApi().ask({ model_id: selectedIds[0], prompt: "안녕" });
```

- TypeScript 소스를 그대로 제공하므로 Vite 같은 번들러가 필요합니다.
- Vite 설정에 `resolve: { dedupe: ["react", "react-dom"] }`를 넣어 React가 두 번 들어가지 않게 하세요.
- 백엔드 주소가 다르면 `apiBase`로 바꿉니다. 색은 `--ais-accent` 같은 CSS 변수로 바꿉니다.

## 새 어댑터 추가하기

1. `backend/ai_selector/adapters/`에 파일을 만들고 `Adapter`를 상속합니다. CLI는 `CliAdapter`, API는 `ApiAdapter`, 로컬 서버는 `LocalServerAdapter`를 쓰면 공통 처리가 들어 있습니다.
2. `info`를 채우고 `check`와 `ask`를 구현합니다. 실패하면 `AdapterError`를 던지고, 모르는 값은 `None`으로 둡니다.
3. `adapters/__init__.py`의 `default_adapters()`에 한 줄 추가합니다.

화면은 `info`를 읽어 자동으로 표시하므로 고치지 않아도 됩니다. 한 앱에서만 쓸 어댑터는 `AISelectorService(db, adapters=[*default_adapters(), MyAdapter()])`로 넘길 수 있습니다.

## 단독으로 확인하기

상위 폴더에서 서버와 화면을 각각 실행하고 <http://localhost:5185>를 엽니다.

```bash
.venv/bin/python ai-selector/backend/demo_app.py
```

```bash
npm run dev:selector
```

## 알려진 한계

- **구독 모델명:** 연결 테스트는 로그인만 확인합니다. 모델명이 틀리면 첫 질문에서 `MODEL_NOT_FOUND`가 나옵니다.
- **키가 없을 때의 모델 목록:** `adapters/known_models.py`에 적어 둔 2026-12-20 기준 모델입니다. Claude 구독도 이 목록을 씁니다. 키를 설정하면 실제 목록으로 바뀝니다.
- **로컬 서버 종류:** OpenAI 호환 서버는 `adapters/__init__.py`의 `OPENAI_COMPATIBLE`에 한 줄만 더하면 화면에 나옵니다.
- **로컬 답변:** 중간 서버의 시간 제한을 피하려고 조각으로 받아 합칩니다. 앱에는 완성된 답변만 한 번에 줍니다.
- **로컬 서버:** Ollama의 기본 주소는 환경변수 `AI_SELECTOR_OLLAMA_URL`로 바꿀 수 있습니다. OpenAI 호환 서버는 생성 속도를 알려주지 않으면 비워둡니다.
- **Codex 전역 지시문:** 도구와 개인 설정은 끄지만 `~/.codex/AGENTS.md`는 끌 방법을 찾지 못해 답변에 영향을 줄 수 있습니다.
- **Gemini 구독:** 공식 문서를 보고 만들었고 실제 `agy`로는 아직 확인하지 못했습니다. `~/.gemini/GEMINI.md`가 있으면 답변에 영향을 줄 수 있고, 대화 기록이 PC에 남을 수 있습니다.
- **Claude 계정 정보:** CLAUDE.md와 도구는 빠지지만, Claude Code가 로그인한 이메일 주소를 모델에 함께 전달합니다.
- **temperature:** 구독 방식은 지원하지 않아 무시합니다. API는 모델이 거부하면 빼고 다시 보냅니다. 두 경우 모두 `warnings`에 남습니다.
- **Claude API:** 출력은 최대 16,000토큰입니다. `adapters/claude_api.py`의 `MAX_TOKENS`로 바꿉니다.
