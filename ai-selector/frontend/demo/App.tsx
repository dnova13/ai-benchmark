import { useState } from "react";
import { AISelector, createSelectorApi, type AskResponse, type ModelInfo } from "../src";

const api = createSelectorApi();
type Answer = AskResponse | "waiting" | { failed: string };

export function App() {
  const [multiple, setMultiple] = useState(true);
  const [selected, setSelected] = useState<string[]>([]);
  const [models, setModels] = useState<ModelInfo[]>([]);
  const [prompt, setPrompt] = useState("");
  const [asked, setAsked] = useState<ModelInfo[]>([]);
  const [answers, setAnswers] = useState<Record<string, Answer>>({});
  const [error, setError] = useState("");
  const busy = Object.values(answers).includes("waiting");

  function changeMode(next: boolean) {
    setMultiple(next);
    if (!next) setSelected((ids) => ids.slice(0, 1));
  }

  async function run() {
    if (!selected.length) return setError("AI를 고르세요.");
    if (!prompt.trim()) return setError("질문을 입력하세요.");
    setError("");
    setAsked(models.filter((m) => selected.includes(m.id)));
    setAnswers(Object.fromEntries(selected.map((id) => [id, "waiting"])));
    // AI마다 따로 부르므로 하나가 실패해도 나머지 답변은 그대로 나온다.
    await Promise.all(selected.map(async (id) => {
      const answer: Answer = await api.ask({ model_id: id, prompt }).catch((e: Error) => ({ failed: e.message }));
      setAnswers((all) => ({ ...all, [id]: answer }));
    }));
  }

  return (
    <main>
      <h1>AI 선택 모듈 확인</h1>
      <div className="modes" role="group" aria-label="선택 방식">
        <button aria-pressed={!multiple} onClick={() => changeMode(false)}>단독</button>
        <button aria-pressed={multiple} onClick={() => changeMode(true)}>비교</button>
      </div>
      <AISelector multiple={multiple} value={selected} onChange={setSelected} onModelsChange={setModels} />
      <label htmlFor="prompt">질문</label>
      <textarea id="prompt" rows={3} value={prompt} onChange={(e) => setPrompt(e.target.value)} />
      {error && <p role="alert">{error}</p>}
      <button onClick={() => void run()} disabled={busy}>{busy ? "실행 중…" : "실행"}</button>
      <div className="answers">
        {asked.map((model) => {
          const answer = answers[model.id];
          return (
            <article key={model.id}>
              <h2>{model.name}</h2>
              {answer === "waiting" && <p>답변을 기다리는 중…</p>}
              {typeof answer === "object" && "failed" in answer && <p>{answer.failed}</p>}
              {typeof answer === "object" && "ok" in answer && (
                <>
                  <small>{(answer.latency_ms / 1000).toFixed(1)}초{answer.tokens_per_sec !== null && ` · ${answer.tokens_per_sec}토큰/초`}</small>
                  <p className="text">{answer.ok ? answer.text : `${answer.error?.code}: ${answer.error?.message}`}</p>
                  {answer.warnings.map((w) => <small key={w}>{w}</small>)}
                </>
              )}
            </article>
          );
        })}
      </div>
    </main>
  );
}
