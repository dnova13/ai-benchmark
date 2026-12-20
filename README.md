# AI 벤치마크

여러 AI에 같은 질문을 던지고 답변, 점수, 속도를 비교하는 앱입니다. 내 PC에서 혼자 쓰는 용도입니다.

## 기능

- **구독, API, 로컬 AI를 골라서 비교:** 같은 AI의 모델을 여러 개 등록할 수 있습니다.
- **문항 관리:** 질문, 분류, 정답이나 채점 기준을 등록합니다.
- **일괄 실행:** 진행 상황을 보고 중단할 수 있습니다. AI 하나가 실패해도 나머지는 계속합니다.
- **채점:** 정답이 있으면 자동으로, 없으면 AI 이름을 가린 채 직접 채점합니다.
- **결과 비교:** 점수, 소요 시간, 실패율을 표와 차트로 보고 기록을 남깁니다.

| AI | 구독 | API | 로컬 |
|---|---|---|---|
| Claude | Claude Code CLI | 지원 | |
| GPT | Codex CLI | 지원 | |
| Gemini | Antigravity CLI | 지원 | |
| Qwen, Llama, Gemma 등 | | | Ollama |

Claude와 GPT 구독은 macOS에서 실제 호출로 확인했습니다. 나머지 연결과 Windows는 모의 테스트까지만 했습니다.

## 구조

| 폴더 | 내용 |
|---|---|
| [ai-selector](ai-selector/README.md) | AI를 등록하고, 고르고, 호출하는 **재사용 모듈** |
| benchmark | 모듈을 가져다 쓰는 벤치마크 앱 |
| [docs/WORK_ORDER.md](docs/WORK_ORDER.md) | 작업 지시서 |

## 설치

Python 3.11 이상과 Node.js 22 이상이 필요합니다. 이 폴더에서 실행하세요.

macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e "ai-selector/backend[dev]"
.venv/bin/python -m pip install -e "benchmark/backend[dev]"
npm install
npm run build
```

Windows PowerShell에서는 `python3`를 `python`으로, `.venv/bin/python`을 `.venv\Scripts\python`으로 바꿔 실행합니다.

## 실행

```bash
.venv/bin/python -m ai_benchmark.app
```

브라우저에서 <http://127.0.0.1:8030>을 엽니다. 화면 코드를 고칠 때는 서버를 켠 채로 `npm run dev`를 실행하고 <http://localhost:5190>을 엽니다.

## AI 준비

| 방식 | 준비할 것 |
|---|---|
| Claude 구독 | Claude Code 설치 후 `claude auth login` |
| GPT 구독 | Codex CLI 설치 후 `codex login` |
| Gemini 구독 | [Antigravity CLI](https://antigravity.google/download) 설치 후 `agy login` |
| API | `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `GEMINI_API_KEY` 중 쓸 것을 환경변수로 설정하고 서버를 다시 시작 |
| 로컬 | Ollama를 실행하고 `ollama pull 모델명`으로 모델 받기 |

다른 PC의 Ollama를 쓰려면 환경변수 `AI_SELECTOR_OLLAMA_URL`에 주소를 넣습니다. 이때 질문은 그 PC로 전송됩니다.

Gemini CLI(`gemini`)는 개인 계정 지원이 끝나 공식 후속 도구인 Antigravity CLI(`agy`)를 씁니다.

## 쓰는 순서

1. **문항**에서 질문과 채점 방식을 등록합니다.
2. **실행**에서 AI를 추가하고 비교할 AI와 문항을 고릅니다. API가 있으면 요금이 발생하는 호출 횟수를 확인해야 시작됩니다.
3. **결과**에서 직접 채점할 답변에 점수를 주고 AI별로 비교합니다.

## 결과를 볼 때 주의할 점

- 구독 방식의 소요 시간에는 CLI를 켜는 시간이 들어갑니다. 모델 자체의 성능은 같은 방식끼리 비교하세요.
- 실패한 호출은 0점이 아니라 실패율로 따로 셉니다.
- 로컬 모델의 첫 답변에는 모델을 메모리에 올리는 시간이 들어갈 수 있고, 그때는 답변 아래에 표시됩니다.

## 테스트

자동 테스트는 가짜 AI만 쓰므로 사용량과 요금이 들지 않습니다.

```bash
.venv/bin/python -m pytest ai-selector/backend
.venv/bin/python -m pytest benchmark/backend
npm run typecheck
```

데이터는 `benchmark/data`에 저장됩니다. 위치는 환경변수 `AI_BENCHMARK_DATA`로 바꿀 수 있습니다.
