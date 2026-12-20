# AI 벤치마크

> AI를 골라 쓰는 기능을 모듈(AI 셀렉터)로 만들어, 글쓰기나 챗봇 같은 다른 앱에서도 재사용한다.
> AI 벤치마크는 이 모듈을 처음으로 붙여 쓴 앱이다.

여러 AI에 같은 질문을 던지고 답변, 점수, 속도를 비교하는 앱입니다. 내 PC에서 혼자 쓰는 용도입니다.

## 기능

- **구독, API, 로컬 AI를 골라서 비교:** 같은 AI의 모델을 여러 개 등록할 수 있습니다. 모델은 `Claude Opus 5.5`처럼 버전이 보이는 목록에서 고릅니다.
- **자동 측정:** 준비된 문항(빠른 측정 6개, 전체 측정 24개, 어려운 측정 18개)으로 실행하고 채점까지 자동으로 합니다. 분류별 점수도 보여줍니다.
- **공개 벤치마크:** MMLU-Pro(영어, 42문항)와 KMMLU(한국어, 45문항)를 풀고 자동으로 채점합니다. 처음 한 번 Hugging Face에서 문항을 받습니다.
- **문항 관리:** 질문, 분류, 정답이나 채점 기준을 등록합니다.
- **일괄 실행:** 진행 상황을 보고 중단할 수 있습니다. AI 하나가 실패해도 나머지는 계속합니다.
- **채점:** 정답이 있으면 자동으로, 없으면 AI 이름을 가린 채 직접 채점합니다.
- **결과 비교:** 점수, 소요 시간, 실패율을 표와 차트로 보고 기록을 남깁니다.

| AI | 구독 | API | 로컬 |
|---|---|---|---|
| Claude | Claude Code CLI | 지원 | |
| GPT | Codex CLI | 지원 | |
| Gemini | Antigravity CLI | 지원 | |
| Qwen, Llama, Gemma 등 | | | Ollama, LM Studio, llama.cpp, vLLM, Jan, GPT4All, KoboldCpp, LocalAI, Text Generation WebUI, SGLang, MLX LM, Docker Model Runner, 그 밖의 OpenAI 호환 서버 |

macOS에서 Claude와 GPT 구독, 외부 서버의 Ollama로 실제 답변을 받았습니다. API, Gemini 구독, Ollama 외의 로컬 서버, Windows는 모의 테스트까지만 했습니다.

## 구조

| 폴더 | 내용 |
|---|---|
| [ai-selector](ai-selector/README.md) | AI를 등록하고, 고르고, 호출하는 **재사용 모듈** |
| benchmark | 모듈을 가져다 쓰는 벤치마크 앱 |
| [docs/AI_SELECTOR.md](docs/AI_SELECTOR.md) | 모듈의 구조와 원리 |
| [docs/WORK_ORDER.md](docs/WORK_ORDER.md) | 작업 지시서와 세부 규격 |

| 부분 | 기술 |
|---|---|
| 백엔드 | Python, FastAPI, httpx, SQLite |
| 화면 | React, TypeScript, Vite |

앱이 모듈을 자기 서버 안에 붙여 쓰므로 실행하는 서버는 하나입니다. 구독 방식은 이 서버가 PC에 설치된 공식 CLI를 질문마다 실행합니다. 로그인 정보는 CLI만 쓰고 앱은 읽지 않습니다.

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
| 로컬 | Ollama, LM Studio, vLLM 같은 서버를 켜고 모델 받아두기 |

로컬 서버는 "AI 추가 → 로컬"에서 종류와 주소를 고릅니다. `192.168.0.5:11434`처럼 다른 PC의 주소를 넣으면 질문이 그 PC로 전송됩니다. API 키가 필요한 서버는 같은 화면에서 키를 입력합니다. 키는 이 PC의 `benchmark/data`에만 저장됩니다.

Gemini CLI(`gemini`)는 개인 계정 지원이 끝나 공식 후속 도구인 Antigravity CLI(`agy`)를 씁니다.

## 쓰는 순서

1. **실행**에서 AI를 추가하고 비교할 AI를 고릅니다.
2. 측정 방법을 고릅니다. **자동**은 준비된 문항을 쓰고, **직접**은 **문항** 탭에서 만든 문항을 씁니다. API가 있으면 요금이 발생하는 호출 횟수를 확인해야 시작됩니다.
3. **결과**에서 직접 채점할 답변에 점수를 주고 AI별로 비교합니다.

질문당 제한 시간은 기본 300초이고 실행 화면에서 바꿉니다. 브라우저를 닫아도 측정은 계속되지만, 서버를 끄면 중단됩니다. 중단해도 이미 받은 결과는 남습니다.

### 실행 순서

| 대상 | 방식 |
|---|---|
| 서로 다른 클라우드 AI | 동시에 실행 |
| 같은 AI의 문항 | 하나씩 |
| 로컬 AI 전체 | 하나씩. 같은 서버에서 함께 돌면 속도를 비교할 수 없기 때문입니다 |

## 결과를 볼 때 주의할 점

- **"채점된 문항"과 실패율을 순위보다 먼저 보세요.** 평균은 채점된 문항만으로 계산하므로, 42문항 중 6문항만 풀어 모두 맞힌 AI가 100점으로 1위에 나올 수 있습니다.
- 공개 벤치마크는 일부 문항만 뽑아 풀기 때문에 공식 점수와 다를 수 있습니다. AI가 이미 학습한 문항일 수도 있습니다.
- 구독 방식의 소요 시간에는 CLI를 켜는 시간이 들어갑니다. 모델 자체의 성능은 같은 방식끼리 비교하세요.
- 실패한 호출은 0점이 아니라 실패율로 따로 셉니다.
- 로컬 모델의 첫 답변에는 모델을 메모리에 올리는 시간이 들어갈 수 있고, 그때는 답변 아래에 표시됩니다.

## 문제 해결

| 증상 | 원인과 해결 |
|---|---|
| `NOT_LOGGED_IN` | 터미널에서 해당 CLI에 다시 로그인합니다 |
| `MODEL_NOT_FOUND` (구독) | 요금제나 CLI 버전이 그 모델을 지원하지 않을 수 있습니다. CLI를 업데이트하거나 다른 모델을 고릅니다 |
| "사용 크레딧이 필요합니다" | 구독과 별도로 크레딧이 필요한 모델입니다. 다른 모델을 고릅니다 |
| 로컬 서버가 `NOT_RUNNING` | 서버가 켜져 있는지, 주소가 맞는지 확인합니다. 다른 PC의 Ollama는 `OLLAMA_HOST=0.0.0.0`으로 켜야 접속할 수 있습니다. 로그인 기능이 없으니 인터넷에는 공개하지 마세요 |
| `TIMEOUT`, HTTP 524 | Cloudflare 같은 중간 서버가 첫 응답을 기다리다 끊은 것입니다. 모델이 다 올라온 뒤 다시 시도하거나, 같은 네트워크라면 `http://서버IP:11434`로 등록합니다 |
| `TIMEOUT`, 제한 시간 초과 | 실행 화면에서 질문당 제한 시간을 늘립니다 |
| 로컬 모델이 너무 느림 | 서버에서 `ollama ps`를 실행합니다. `PROCESSOR`에 CPU가 보이면 모델이 GPU 메모리보다 큰 것이니 더 작은 모델을 씁니다 |
| 로컬 모델의 답이 잘림 | `ollama ps`의 `CONTEXT`를 확인합니다. 길게 생각하는 모델은 4096으로 부족할 수 있으며, 서버의 `OLLAMA_CONTEXT_LENGTH`로 늘립니다. 메모리를 더 씁니다 |

## 테스트

자동 테스트는 가짜 AI만 쓰므로 사용량과 요금이 들지 않습니다.

```bash
.venv/bin/python -m pytest ai-selector/backend
.venv/bin/python -m pytest benchmark/backend
npm run typecheck
```

데이터는 `benchmark/data`에 저장됩니다. 위치는 환경변수 `AI_BENCHMARK_DATA`로 바꿀 수 있습니다.
