# AI 선택 모듈과 벤치마크 앱 작업 지시서

- 버전: v2 (2026-12-20)
- 상태: 1차 구현 완료. 남은 확인은 12장의 체크하지 않은 항목 참고

## 1. 목적

- **실제 목적:** AI를 등록하고, 고르고, 같은 방식으로 호출하는 기능을 모듈로 만들어 여러 앱에서 재사용한다.
- **지금 할 일:** 그 모듈을 붙인 첫 앱으로 AI 벤치마크를 만든다.
- 내 PC에서 나 혼자 쓰는 용도다.

가장 중요한 원칙은 **모듈이 벤치마크를 모르게 하는 것**이다. 앱은 모듈을 가져다 쓰지만, 모듈은 어떤 앱의 코드도 import하지 않는다.

## 2. 범위

### 만드는 것

| 구분 | 내용 |
|---|---|
| AI 선택 모듈 | AI 등록·수정·삭제, 단독/비교 선택, 연결 테스트, 질문 1건 호출, 확인용 화면 1개 |
| 벤치마크 앱 | 문항 관리, 일괄 실행, 채점, 결과 비교, 기록 보관 |

### 만들지 않는 것

- 글쓰기 앱, 챗봇
- 스트리밍, 대화 이어가기
- 로그인, 회원 관리, 외부 배포
- AI가 다른 AI의 답변을 채점하는 기능
- 화면에서 로컬 모델을 다운로드하는 기능

범위 밖 기능이 필요해 보이면 구현하지 말고 제안만 한다.

## 3. 기술 스택

- 백엔드: Python 3.11+, FastAPI, Pydantic, httpx, pytest
- 프론트: React, TypeScript, Vite
- 저장: SQLite. 모듈과 벤치마크 앱은 DB 파일을 따로 쓴다.
- Windows와 macOS에서 모두 동작할 것

## 4. 폴더 구조

```
ai-benchmarking/
  docs/WORK_ORDER.md
  ai-selector/                  # 재사용 모듈. 이 폴더만 가져가도 동작한다
    backend/
      pyproject.toml            # 다른 앱이 설치해서 쓸 수 있는 패키지
      ai_selector/
        schemas.py              # 요청/응답 형식
        registry.py             # AI 목록 저장, 조회
        service.py              # ask, check 공통 진입점
        router.py               # FastAPI 라우터
        security.py             # CORS, Origin, Host 검사
        adapters/               # base, CLI, API, Ollama 어댑터
      demo_app.py               # 확인용 실행 앱
      tests/
    frontend/
      package.json              # 다른 앱이 설치해서 쓸 수 있는 패키지
      src/                      # AISelector, AI 추가 창, API 호출, 타입
      demo/                     # 확인용 화면
    README.md
  benchmark/                    # 벤치마크 앱. ai-selector를 설치해서 쓴다
    backend/
    frontend/
  README.md
```

벤치마크 앱은 모듈 코드를 복사하지 않고 로컬 패키지로 설치한다.

## 5. 모듈: 데이터 형식

이 형식이 모듈의 핵심 계약이다. 바꿔야 하면 먼저 이유를 설명하고 확인받는다. 모르는 값은 추정하지 말고 null로 둔다.

### AI 정보 (ModelInfo)

| 필드 | 타입 | 설명 |
|---|---|---|
| id | string | 고유 ID. 예: `claude-opus-sub`. 등록 후 바꾸지 않는다 |
| name | string | 화면 표시 이름. 중복 불가 |
| kind | `cloud` / `local` | 클라우드, 로컬 구분 |
| adapter | string | 6장의 어댑터 이름 |
| model | string / null | 실제 모델명. null이면 CLI 기본값. API와 로컬은 필수 |
| enabled | boolean | 사용 여부 |

같은 AI라도 모델이나 연결 방식이 다르면 따로 등록한다.

### 어댑터 정보 (AdapterInfo)

화면이 어댑터 이름을 직접 해석하지 않도록 백엔드가 알려준다.

| 필드 | 타입 | 설명 |
|---|---|---|
| adapter | string | 어댑터 이름 |
| provider | string | 화면에서 묶는 기준. `Claude`, `GPT`, `Gemini`, `로컬` |
| access | `subscription` / `api` / `local` | 연결 방식 |
| billable | boolean | 호출할 때 API 요금이 발생하는지 |
| can_list_models | boolean | 모델 목록을 불러올 수 있는지 |

### 요청 (AskRequest)

| 필드 | 타입 | 설명 |
|---|---|---|
| model_id | string | ModelInfo의 id |
| prompt | string | 질문. 빈 문자열 불가 |
| options.timeout_sec | number | 기본 300 |
| options.temperature | number / null | 지원하는 경우에만 적용 |

### 응답 (AskResponse)

| 필드 | 타입 | 설명 |
|---|---|---|
| model_id | string | 요청한 AI |
| ok | boolean | 성공 여부 |
| text | string / null | 답변 |
| latency_ms | number | 실제 실행 시간. 순서를 기다린 시간은 뺀다 |
| input_tokens | number / null | 입력 토큰 수 |
| output_tokens | number / null | 출력 토큰 수 |
| tokens_per_sec | number / null | 로컬 생성 속도 |
| warnings | string[] | 무시한 옵션, 길이 제한으로 잘린 답변 등 |
| error | object / null | `{ code, message }` |

`timeout_sec`도 기다린 시간을 빼고 실행을 시작한 때부터 잰다.

### 상태 (ModelStatus)

`{ model_id, ready, error }`

### 오류 코드

| 코드 | 뜻 |
|---|---|
| `NOT_INSTALLED` | CLI가 설치되지 않음 |
| `NOT_LOGGED_IN` | CLI에 로그인되지 않음 |
| `NO_API_KEY` | API 키가 없거나 거부됨. 어느 쪽인지 message로 구분 |
| `NOT_RUNNING` | Ollama가 꺼져 있음 |
| `MODEL_NOT_FOUND` | 모델이 없거나 사용할 수 없음 |
| `RATE_LIMITED` | 사용 한도 초과 |
| `TIMEOUT` | 제한 시간 초과 |
| `UNKNOWN` | 그 밖의 오류 |

## 6. 모듈: 어댑터

| 어댑터 | AI | 방식 | 모델 고르기 |
|---|---|---|---|
| `claude_cli` | Claude | 구독, Claude Code CLI | 직접 입력 또는 기본값 |
| `codex_cli` | GPT | 구독, Codex CLI | 직접 입력 또는 기본값 |
| `antigravity_cli` | Gemini | 구독, Antigravity CLI | 목록에서 선택. 목록을 못 읽으면 직접 입력 |
| `claude_api` | Claude | API | 목록에서 선택 |
| `openai_api` | GPT | API | 목록에서 선택 |
| `gemini_api` | Gemini | API | 목록에서 선택 |
| `ollama` | 로컬 모델 | Ollama HTTP API | 받아둔 모델에서 선택 |

공통 인터페이스는 `check(model)`과 `ask(model, request)`이고, 시간을 재기 전에 할 준비(로그인 확인 등)는 `prepare(model)`에 둔다. 목록을 지원하는 어댑터만 `list_models()`를 추가로 구현한다. 새 AI는 어댑터 파일 추가와 등록만으로 붙일 수 있어야 한다.

자동 재시도는 하지 않는다. 사용량과 소요 시간이 달라지기 때문이다.

### 구독 CLI 공통

- 구현 전에 각 CLI의 도움말과 공식 문서로 현재 옵션, 로그인 방식, 이용 조건을 확인한다. 계정 로그인으로 쓸 수 없는 CLI가 있으면 멈추고 알린다.
- 질문은 stdin으로, UTF-8로 전달한다.
- JSON 출력, 모델 지정, 도구 사용 끄기는 지원하는 옵션이 있을 때 적용한다. 도구를 완전히 끌 수 없으면 읽기 전용 등 가장 제한된 방식을 쓰고 한계를 README에 적는다.
- 호출마다 빈 임시 폴더에서 새 세션으로 실행한다. 사용자 전역 설정이나 지시문이 답변에 섞이는지 확인하고, 막을 수 있으면 막는다.
- 자식 프로세스의 환경변수에서 해당 회사의 API 인증 변수를 제거한다.
  - Claude: `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN`
  - GPT: `OPENAI_API_KEY`, `CODEX_API_KEY`
  - Gemini: `GEMINI_API_KEY`, `GOOGLE_API_KEY`, `AGY_ADC_AUTH`
- CLI 자체가 API 키로 로그인되어 있는지 공식 상태 명령으로 확인할 수 있으면, 그 경우 구독으로 표시하지 않고 오류로 알린다.
- 실행 파일은 `shutil.which`로 찾는다.
- 제한 시간을 넘기거나 사용자가 중단하면 자식 프로세스까지 모두 종료한다.
- 지원하지 않는 옵션은 무시하고 warnings에 남긴다.

### Gemini 구독: Antigravity CLI

2026-12-20에 공식 문서로 확인한 내용이다.

- Gemini CLI는 2026-06-18부터 개인 무료 계정과 Google AI Pro/Ultra를 지원하지 않는다. 공식 후속 도구인 Antigravity CLI(`agy`)를 쓴다.
- 약관은 수정하지 않은 공식 CLI를 비대화식으로 실행하는 것을 허용하고, 외부 에이전트나 추론 서버의 중계용으로 바꿔 쓰는 것을 금지한다. 개인 벤치마크는 따로 언급하지 않는다. 내 계정으로 내 PC에서만 쓰고, 로그인 정보를 꺼내 쓰지 않는다.
- 질문은 `--input-format stream-json`으로 stdin에 전달하고, 파일·명령·웹·MCP 도구는 `--settings`로 이번 실행에서만 모두 거부한다.

### API 공통

- 구현 전에 각 회사의 공식 문서로 현재 API 형식을 확인한다.
- 키는 환경변수 `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY`에서만 읽는다.
- 키를 응답, 로그, 오류 메시지, DB에 남기지 않는다.
- 연결 테스트는 가능하면 요금이 들지 않는 모델 조회로 한다.
- 모델이 temperature를 거부하면(400) 그 옵션만 빼고 한 번 다시 보내고 warnings에 남긴다. 거부된 요청은 답변을 만들지 않으므로 자동 재시도 금지의 예외로 둔다.

### Ollama

- 기본 주소는 `http://127.0.0.1:11434`이고 서버 설정으로 바꿀 수 있다.
- HTTP API를 `stream: false`로 호출한다.
- 생성 토큰 수와 생성 시간으로 tokens_per_sec를 계산한다.
- 모델을 메모리에 올리는 시간이 소요 시간에 포함되면 warnings에 남긴다.
- 원격에서 실행되는 모델은 로컬 목록에서 제외한다.
- 속도 측정이 섞이지 않도록 로컬 AI는 백엔드 전체에서 한 번에 하나씩만 실행한다.

## 7. 모듈: HTTP API

| 메서드 | 경로 | 기능 |
|---|---|---|
| GET | `/adapters` | 어댑터 정보 목록 |
| GET | `/adapters/{adapter}/models` | 고를 수 있는 모델 목록 |
| GET | `/models` | 등록한 AI 목록 |
| POST | `/models` | AI 등록 |
| PATCH | `/models/{id}` | 수정 |
| DELETE | `/models/{id}` | 삭제 |
| POST | `/models/{id}/test` | 연결 확인, ModelStatus 반환 |
| POST | `/ask` | 질문 1건, AskResponse 반환 |

- AI 호출 실패는 HTTP 200에 `ok: false`로 반환한다. 없는 model_id는 404, 잘못된 요청은 422로 처리한다.
- 비교할 때는 호출하는 쪽에서 AI마다 한 번씩 부른다.
- 다른 앱의 백엔드는 HTTP를 거치지 않고 `service.py`를 직접 불러 쓸 수 있다.

## 8. 모듈: 화면

```tsx
<AISelector
  multiple={false}
  value={selectedIds}
  onChange={setSelectedIds}
/>
```

- `multiple={false}`는 1개, `true`는 여러 개 선택이다. value는 항상 string 배열이다.
- 등록한 모델을 Claude, GPT, Gemini, 로컬로 묶어 보여준다.
- 모델마다 이름, 연결 방식(구독, API, 로컬), 상태(사용 가능, 확인 필요, 미확인)를 표시한다. API에는 "요금 발생"을 함께 표시한다.
- 비교 모드에는 빠른 선택(구독만, API만, 로컬만, 선택 해제)을 둔다.
- 연결 테스트 버튼과 실패 시 해결 방법을 보여준다. 테스트가 구독 사용량이나 요금을 쓰면 미리 표시한다.
- **AI 추가 창:** 연결 방식 → AI → 모델 → 표시 이름 → 저장 순서이고, 저장하면 바로 연결을 테스트한다. 로컬은 AI 단계를 건너뛴다.
- API 키 입력칸은 두지 않고 환경변수 설정 방법을 안내한다.
- 화면 문구는 한국어로 쓴다.

확인용 화면에는 단독/비교 전환, 질문 입력창, 실행 버튼, AI별 답변과 소요 시간만 둔다. 모듈이 벤치마크 앱 없이도 동작하는지 확인하는 용도다.

## 9. 벤치마크 앱

### 문항

- 제목, 질문, 분류, 채점 방식, 정답 또는 채점 기준을 등록·수정·삭제한다.

### 실행

- 문항과 AI를 골라 일괄 실행한다.
- 시작 전에 전체 호출 횟수와 API 호출 횟수를 보여준다. API 호출이 있으면 확인을 받아야 시작하고, 서버에서도 확인 여부를 검사한다.
- 서로 다른 클라우드 AI는 동시에 실행할 수 있고, 같은 AI에는 한 번에 하나씩 보낸다. 로컬은 전체에서 하나씩 실행한다.
- 진행 상황을 표시하고 중단할 수 있다. 중단해도 끝난 결과는 남긴다.
- AI 하나가 실패해도 나머지는 계속한다.
- 서버가 꺼져 끝나지 못한 실행은 "중단됨"으로 표시하고 자동으로 다시 실행하지 않는다.

### 채점

| 방식 | 쓰는 경우 | 점수 |
|---|---|---|
| 자동: 정확히 일치 | 정답이 하나일 때 | 0 또는 100 |
| 자동: 정답 포함 | 답변에 특정 단어가 있어야 할 때 | 0 또는 100 |
| 직접 | 글쓰기처럼 정답이 없을 때 | 1~5점을 0~100으로 환산 |

- 직접 채점할 때는 AI 이름을 가리고 답변 순서를 섞는다. 채점을 마치면 이름을 공개한다.
- 실패한 호출은 0점으로 넣지 않고 실패율로 따로 보여준다.

### 결과

- AI별 평균 점수, 소요 시간, 실패율을 표와 차트로 비교하고 분류별로 걸러 본다.
- 자동 점수와 직접 채점 점수를 구분해서 보여준다.
- 순위 옆에 채점된 문항 수를 표시한다. 일부만 채점했거나 실패가 있으면 순위가 확정이 아님을 알린다.
- 구독, API, 로컬을 구분해 표시한다. 구독의 소요 시간에는 CLI를 켜는 시간과 CLI 기본 지시문의 영향이 들어간다고 안내한다.
- 실행 당시의 문항과 AI 정보를 함께 저장해, 나중에 수정하거나 삭제해도 과거 기록이 바뀌지 않게 한다.

## 10. 보안

- 서버는 `127.0.0.1`에만 연다.
- CORS는 로컬 프론트 주소만 허용한다. 상태를 바꾸거나 AI를 호출하는 요청은 서버에서 Origin도 확인해, 다른 웹사이트가 몰래 호출하지 못하게 한다.
- `shell=True`를 쓰지 않는다. 명령어는 리스트로 전달한다.
- 화면에서 등록할 수 있는 것은 정해진 어댑터와 모델명뿐이다. 모델명이 명령 옵션으로 해석되지 않게 검사한다.
- 비밀번호, 토큰, 로그인 파일을 읽거나 저장하지 않는다. API 키는 환경변수에서 읽어 호출에만 쓴다.
- 구독이 실패해도 API로 자동 전환하지 않는다.
- AI 답변은 HTML로 실행되지 않게 표시한다.

## 11. 작업 순서

각 단계가 끝나면 테스트를 실행하고 결과를 짧게 보고한다.

1. PC 환경 확인 (13장)
2. 모듈 뼈대: 데이터 형식, 어댑터 인터페이스, 테스트용 가짜 어댑터
3. Ollama 어댑터
4. 구독 어댑터: Claude → GPT → Gemini
5. API 어댑터: Claude → GPT → Gemini
6. AI 목록 저장과 HTTP API
7. 선택 화면, AI 추가 창, 확인용 화면 → **모듈 완성**
8. 벤치마크: 문항 관리와 일괄 실행
9. 벤치마크: 채점
10. 벤치마크: 결과 비교
11. README: 설치, 실행, 다른 앱에 붙이는 법, 새 어댑터 추가법

## 12. 완료 기준

### 모듈

- [x] AI 1개만 골라 답변을 받는다.
- [ ] 구독, API, 로컬을 함께 골라 답변을 나란히 본다.
- [x] 같은 AI의 모델을 여러 개 등록하고 각각 고를 수 있다.
- [x] Ollama를 끄면 앱이 멈추지 않고 `NOT_RUNNING`과 해결 방법이 나온다.
- [x] API 키가 없으면 `NO_API_KEY`와 설정 방법이 나온다.
- [x] 제한 시간을 넘기면 `TIMEOUT`이 나오고 프로세스가 남지 않는다.
- [x] 구독으로 실행할 때 API 인증 변수가 자식 프로세스에 전달되지 않는다.
- [ ] 한글 질문과 답변이 Windows에서 깨지지 않는다. (Windows PC에서 따로 확인)
- [x] `ai-selector`가 `benchmark` 코드에 의존하지 않고 단독으로 실행된다.

### 벤치마크 앱

- [x] 여러 문항을 여러 AI로 한 번에 실행하고, 중단해도 끝난 결과가 남는다.
- [x] API 호출은 확인 없이는 시작되지 않는다.
- [x] 자동 채점과 이름을 가린 직접 채점이 된다.
- [x] 점수, 소요 시간, 실패율을 표와 차트로 비교한다.
- [x] AI나 문항을 삭제해도 과거 결과가 그대로 보인다.

### 공통

- [x] 자동 테스트는 가짜 어댑터와 모의 응답을 써서 구독 사용량과 API 요금을 쓰지 않는다.

실제 호출 미확인(2026-12-20): Gemini 구독(`agy`가 설치되어 있지 않아 공식 문서와 가짜 CLI로만 확인), Claude API, OpenAI API, Gemini API(잘못된 키가 거부되는 것까지만 확인), Ollama(이 PC에는 설치하지 않고 연결 통로만 두기로 결정. 가짜 서버로 주소 설정, 모델 목록, 답변까지 확인).

계정이나 키가 없어 실제로 확인하지 못한 어댑터는 완료로 표시하지 않고 "실제 호출 미확인"으로 보고한다.

## 13. 시작 전에 확인할 것

1. 운영체제, 메모리, Python, Node 버전
2. `claude`, `codex`, `agy` CLI 설치와 로그인 여부
3. API 키 환경변수가 설정되어 있는지 (값은 출력하지 않는다)
4. Ollama 설치 여부와 받아둔 모델

- 없는 것이 있으면 설치하기 전에 먼저 물어본다.
- 받아둔 로컬 모델이 없으면 PC 메모리에 맞는 모델을 추천하고, 다운로드 전에 용량을 알린다.
- Ollama 대신 LM Studio를 쓰고 있다면 로컬 어댑터를 그쪽에 맞추자고 제안한다.
- 요금이 발생하는 실제 API 호출은 횟수를 알리고 확인받은 뒤에 한다.
