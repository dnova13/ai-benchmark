# AI 셀렉터 모듈

여러 AI를 등록하고, 고르고, 같은 방식으로 호출하는 재사용 모듈이다. Claude, GPT, Gemini는 구독과 API로, 로컬 AI는 Ollama 같은 서버로 연결한다.

| 항목 | 내용 |
|---|---|
| 현재 상태 | 벤치마크 앱에 붙여 사용 중 |
| 백엔드 | Python 3.11, FastAPI, httpx, SQLite |
| 화면 | React, TypeScript, Vite |
| 위치 | `ai-selector/` |
| 기준일 | 2026-12-20 |

이 문서는 구조와 원리를 설명한다. 붙이는 방법만 필요하면 `ai-selector/README.md`를, 세부 규격은 `docs/WORK_ORDER.md`를 본다.

## 1. 한눈에 보기

글쓰기, 챗봇, 벤치마크처럼 AI를 쓰는 앱마다 연결 코드를 새로 만들지 않으려고 만들었다. 앱은 AI를 고르고 질문만 보내면 된다. 구독인지 API인지 로컬인지는 몰라도 된다.

```mermaid
flowchart TD
  A["앱 (벤치마크, 글쓰기, 챗봇)"] -->|"이 AI에게 질문해줘"| B["AI 셀렉터"]
  B --> C["구독: claude, codex, agy 명령 실행"]
  B --> D["API: 각 회사 서버에 HTTP 요청"]
  B --> E["로컬: Ollama 등 서버에 HTTP 요청"]
```

셀렉터는 독립된 서버가 아니라 **앱이 가져다 쓰는 부품**이다. 벤치마크 앱도 셀렉터를 자기 서버 안에 붙여서, 실행되는 서버는 하나다. 셀렉터는 자기를 쓰는 앱을 모르며, 이 규칙은 `tests/test_independence.py`가 검사한다.

## 2. 역할 범위

셀렉터는 **AI를 고르고, 질문 하나를 보내 답변 하나를 받는 것**까지 맡는다.

| 셀렉터가 하는 일 | 앱이 하는 일 |
|---|---|
| AI 등록, 수정, 삭제 | 질문 내용 만들기 |
| 모델 목록 불러오기 | 질문을 언제, 몇 개, 어떤 순서로 보낼지 정하기 |
| 설치, 로그인, 연결 확인 | 답변을 채점하거나 화면에 보여주기 |
| 구독, API, 로컬 호출 | 질문과 답변 기록 저장 |
| 답변 시간과 토큰 수 측정 | 이전 대화 관리 |
| 제한 시간 적용, 오류 형식 통일 | 사용자 로그인과 권한 |
| AI 선택 화면 | 나머지 화면 |

## 3. 폴더 구조

```text
ai-selector/
├─ backend/
│  ├─ ai_selector/
│  │  ├─ router.py        HTTP 경로
│  │  ├─ service.py       호출 총괄: 시간 측정, 제한 시간, 로컬 순서
│  │  ├─ registry.py      등록한 AI를 SQLite에 저장
│  │  ├─ schemas.py       요청과 응답 형식
│  │  ├─ security.py      이 PC에서 보낸 요청만 허용
│  │  └─ adapters/        AI별 호출 방법
│  ├─ demo_app.py         모듈만 켜 보는 확인용 서버
│  └─ tests/
├─ frontend/
│  ├─ src/
│  │  ├─ AISelector.tsx       AI 목록과 선택
│  │  ├─ AddModelDialog.tsx   AI 추가 창
│  │  ├─ labels.ts            모델 이름을 읽기 쉽게 표시
│  │  └─ api.ts, types.ts     백엔드 호출과 타입
│  └─ demo/               확인용 화면
└─ README.md
```

**어댑터**는 AI마다 다른 호출 방법을 같은 형식으로 맞추는 코드다.

| 종류 | 공통 코드 | 어댑터 |
|---|---|---|
| 구독 | `cli_common.py` | `claude_cli.py`, `codex_cli.py`, `antigravity_cli.py` |
| API | `api_common.py` | `claude_api.py`, `openai_api.py`, `gemini_api.py` |
| 로컬 | `local_common.py` | `ollama.py`, `openai_compatible.py` |

`base.py`는 모든 어댑터의 공통 틀이고, `known_models.py`는 버전별 모델 이름 목록이다.

## 4. 연결 방식 3가지

| | 구독 | API | 로컬 |
|---|---|---|---|
| 호출 방법 | 공식 CLI 실행 | HTTP 요청 | HTTP 요청 |
| 필요한 것 | CLI 설치와 로그인 | API 키 | 켜져 있는 AI 서버 |
| 비용 | 구독 사용량에서 차감 | 쓴 만큼 요금 발생 | API 요금 없음 |
| 측정 시간 | CLI가 켜지는 시간 포함 | 요청부터 답변까지 | 모델을 올리는 시간이 포함될 수 있음 |
| 알맞은 곳 | 혼자 쓰는 PC | 공개 서비스 | 자체 서버 |

**지원하는 AI**

| AI | 구독 | API |
|---|---|---|
| Claude | Claude Code (`claude`) | Anthropic |
| GPT | Codex (`codex`) | OpenAI |
| Gemini | Antigravity (`agy`) | Google |

- **로컬 서버:** Ollama, LM Studio, llama.cpp, vLLM, Jan, GPT4All, KoboldCpp, LocalAI, Text Generation WebUI, SGLang, MLX LM, Docker Model Runner, 그 밖의 OpenAI 호환 서버
- 로컬 서버는 다른 PC에 있어도 된다. 주소와 API 키를 AI마다 따로 저장한다.

**모델 목록을 가져오는 곳**

| 방식 | 목록 출처 |
|---|---|
| Claude 구독 | `known_models.py` (CLI에 목록 명령이 없음) |
| GPT, Gemini 구독 | CLI가 알려주는 목록 |
| API | 각 회사 서버. 키가 없으면 `known_models.py` |
| 로컬 | 연결한 서버 |

목록에 있어도 요금제나 CLI 버전에 따라 쓰지 못할 수 있다. 예를 들어 개발 PC에서 Claude Fable은 별도 사용 크레딧을 요구했고, GPT-6 계열은 ChatGPT 계정에서 거부됐다.

## 5. 구독 방식의 원리

백엔드가 질문마다 공식 CLI를 한 번씩 실행한다. 사람이 터미널에서 명령을 치는 것과 같다.

```mermaid
sequenceDiagram
  participant B as 백엔드
  participant C as CLI
  participant S as AI 회사 서버
  B->>C: 로그인 상태 확인
  C-->>B: 구독으로 로그인됨
  B->>C: 새로 실행하고 질문 전달
  C->>S: 저장된 로그인으로 요청
  S-->>C: 답변
  C-->>B: 답변과 토큰 수
  Note over B,C: CLI 종료
```

### 로그인은 누구의 것인가

CLI가 설치된 컴퓨터에 **미리 로그인해 둔 계정**을 쓴다. 로그인 정보를 꺼내 쓰는 것은 CLI이고, 셀렉터는 질문을 넣고 답변만 받는다. 로그인 파일을 읽는 코드는 없다.

| AI | 확인 명령 | 구독으로 보는 기준 |
|---|---|---|
| Claude | `claude auth status` | 로그인되어 있고 구독 종류가 나옴 |
| GPT | `codex login status` | ChatGPT 계정으로 로그인됨 |
| Gemini | `agy login --status` | 명령이 성공함 |

확인에 성공하면 5분 동안은 다시 확인하지 않는다.

### API 요금이 나가지 않게 막는 방법

- CLI를 실행할 때 `ANTHROPIC_`, `OPENAI_`, `GEMINI_` 등으로 시작하는 환경변수를 뺀다.
- Claude와 GPT가 API 키로 로그인되어 있으면 오류로 알린다.
- 구독이 실패해도 API로 자동 전환하지 않는다.

### 답변에 다른 것이 섞이지 않게 하는 방법

- 매번 빈 임시 폴더에서 새 대화로 실행한다.
- 파일, 명령, 웹 같은 도구는 끄거나 거부한다.
- 제한 시간을 넘기거나 중단하면 CLI가 띄운 프로세스까지 종료한다.

## 6. 질문 하나의 흐름

1. 앱이 `model_id`와 질문을 보낸다.
2. 로컬 AI면 앞의 질문이 끝날 때까지 기다린다.
3. 로그인이나 모델이 있는지 확인한다. **여기까지는 답변 시간에 넣지 않는다.**
4. 시간을 재기 시작하고 어댑터가 AI를 호출한다.
5. 결과를 같은 형식으로 돌려준다.

```json
{
  "model_id": "claude-main",
  "prompt": "17 × 23은?",
  "options": { "timeout_sec": 300 }
}
```

```json
{
  "model_id": "claude-main",
  "ok": true,
  "text": "391",
  "latency_ms": 8300,
  "input_tokens": 120,
  "output_tokens": 5,
  "tokens_per_sec": null,
  "warnings": [],
  "error": null
}
```

위 숫자는 예시다. 알 수 없는 값은 추정하지 않고 `null`로 둔다. AI 호출이 실패하면 예외 대신 `ok: false`와 오류를 돌려주므로, 하나가 실패해도 앱은 계속할 수 있다. 자동 재시도는 하지 않는다.

| 오류 코드 | 뜻 |
|---|---|
| `NOT_INSTALLED` | CLI가 설치되지 않음 |
| `NOT_LOGGED_IN` | 구독 계정으로 로그인되지 않음 |
| `NO_API_KEY` | API 키가 없거나 거부됨 |
| `NOT_RUNNING` | 로컬 서버에 연결할 수 없음 |
| `MODEL_NOT_FOUND` | 모델이 없거나 쓸 수 없음 |
| `RATE_LIMITED` | 사용 한도 초과 또는 크레딧 필요 |
| `TIMEOUT` | 제한 시간 초과 |
| `UNKNOWN` | 그 밖의 오류 |

## 7. 실행 순서: 병렬과 직렬

| 대상 | 방식 | 정하는 곳 |
|---|---|---|
| 로컬 AI 전체 | 한 번에 질문 하나씩 | 셀렉터 |
| 클라우드 AI | 제한 없음. 앱이 동시에 부르면 동시에 실행 | 앱 |

로컬을 하나씩 실행하는 이유는 같은 서버에서 여러 모델이 함께 돌면 서로 느려져 속도를 비교할 수 없기 때문이다. 이 순서는 서버 프로세스 안에서만 지켜지므로 프로세스는 하나만 쓴다.

벤치마크 앱은 클라우드 AI끼리는 동시에 실행하고, 같은 AI의 문항은 하나씩 보낸다.

## 8. 다른 앱에 붙이기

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

HTTP 없이 파이썬에서 바로 부를 수도 있다.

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
import { AISelector } from "ai-selector";

<AISelector multiple={false} value={selectedIds} onChange={setSelectedIds} />;
```

`multiple`이 `false`면 하나만, `true`면 여러 개를 고른다. 화면은 백엔드가 있어야 동작한다. React가 아닌 앱은 백엔드만 쓰고 화면을 직접 만든다.

### 새 AI 추가하기

- **OpenAI 호환 서버:** `adapters/__init__.py`의 `OPENAI_COMPATIBLE`에 한 줄을 더한다.
- **그 밖의 AI:** `adapters/`에 어댑터를 만들고 `default_adapters()`에 등록한다. 화면은 자동으로 표시한다.

## 9. 어디서 돌릴까

구독 방식은 **백엔드가 도는 컴퓨터**의 CLI와 로그인을 쓴다. 백엔드를 옮기면 CLI와 로그인도 그곳에 있어야 한다.

| 방법 | CLI가 실행되는 곳 | 알맞은 경우 |
|---|---|---|
| 내 PC에서 백엔드 실행 (현재) | 내 PC | 혼자 쓰기 |
| 서버로 옮기기 | 서버. 설치와 로그인 필요 | API 중심의 웹 서비스 |
| 서버 + 내 PC의 도우미 프로그램 | 각자의 PC | 웹에서 각자 구독 쓰기 |
| 데스크톱 앱(Electron 등) | 각자의 PC | 여러 사람에게 배포 |

- **웹페이지만으로는 CLI를 실행할 수 없다.** 브라우저가 막기 때문에 내 PC에서 도는 프로그램이 필요하다.
- 구독이 로그인된 서버를 공개하면 접속한 사람이 모두 그 구독을 쓰게 된다. 약관에 어긋날 수 있으니 공개 서비스에는 API를 쓴다.
- 현재 코드는 내 PC에서 쓰는 것만 지원한다. 나머지는 접속 허용 설정과 로그인 기능 등을 더 만들어야 한다.

## 10. 보안

- 서버는 `127.0.0.1`에만 연다. 로그인 기능이 없기 때문이다.
- 허용한 주소의 화면에서 보낸 요청만 받아, 다른 웹사이트가 몰래 AI를 부르지 못하게 한다.
- 화면에서 실행할 명령을 바꿀 수 없다. 정할 수 있는 것은 정해진 연결 방식, 모델명, 로컬 서버 주소와 키뿐이다.
- 모델명은 허용한 문자만 받고, 명령은 셸을 거치지 않고 실행한다.

| 키 | 보관 방법 |
|---|---|
| 클라우드 API 키 | 환경변수 `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`에서만 읽는다. 저장하지 않는다 |
| 로컬 서버 API 키 | 이 PC의 DB에 **암호화하지 않고** 저장한다. DB 파일은 본인 계정만 읽을 수 있고, 키는 등록한 주소로만 보낸다 |

로컬 서버의 키는 화면이나 응답에 다시 나오지 않고, 서버 주소를 바꾸면 지워진다. 다른 PC의 `http://` 주소로 보내는 키는 암호화되지 않는다.

## 11. 한계와 다음 할 일

### 알려진 문제

**Cloudflare를 거치는 로컬 서버는 약 2분 안에 첫 응답이 없으면 `HTTP 524`로 실패한다.** 이를 피하려고 로컬 어댑터는 답변을 만들어지는 대로 조각으로 받아 합친다. 모델을 메모리에 올리는 데만 2분이 넘으면 여전히 끊길 수 있고, 이때는 `TIMEOUT`으로 표시한다. 흉내 낸 서버로만 확인했고, 실제 Cloudflare 주소에서는 아직 확인하지 못했다.

### 아직 없는 기능

- **앱으로 스트리밍:** 셀렉터는 로컬 답변을 조각으로 받지만, 앱에는 완성된 답변만 한 번에 준다.
- **대화 기억:** 질문을 하나씩 따로 보낸다. 챗봇은 앱이 이전 대화를 질문에 합쳐 보내야 한다.
- **파일과 이미지:** 글만 보낼 수 있다.

### 확인 상태

| 대상 | 상태 |
|---|---|
| Claude, GPT 구독 | 실제 답변 확인 |
| Ollama | 외부 서버로 실제 답변 확인. 스트리밍으로 바꾼 뒤에는 미확인 |
| Gemini 구독 | 미확인. `agy`가 설치되지 않음 |
| API 3종 | 정상 답변 미확인. 키가 없음 |
| Ollama 외 로컬 서버 | 가짜 서버로만 확인 |
| Windows | 미확인 |

### 다음 순서

1. 실제 Cloudflare 주소에서 2분을 넘는 답변을 확인한다.
2. 앱에도 답변을 조금씩 전달하는 스트리밍을 추가한다.
3. 챗봇에 붙일 때 대화 기능을 추가한다.
