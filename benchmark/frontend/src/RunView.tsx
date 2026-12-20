import { AISelector } from "ai-selector";
import { useEffect, useState } from "react";
import { api, SCORING_LABEL, type Question, type RunInput, type RunPreview } from "./api";

export function RunView() {
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [questionIds, setQuestionIds] = useState<number[]>([]);
  const [modelIds, setModelIds] = useState<string[]>([]);
  const [timeout, setTimeoutSec] = useState("300");
  const [preview, setPreview] = useState<RunPreview | null>(null);
  const [apiConfirmed, setApiConfirmed] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.questions()
      .then((list) => { setQuestions(list); setQuestionIds(list.map((q) => q.id)); })
      .catch((e: Error) => setError(e.message));
  }, []);

  const seconds = Number(timeout);
  const validTimeout = seconds > 0 && seconds <= 3600;

  // 고른 내용이 바뀌면 호출 횟수를 다시 계산하고, 요금 확인도 다시 받는다.
  useEffect(() => {
    let ignore = false;
    setPreview(null);
    setApiConfirmed(false);
    if (!questionIds.length || !modelIds.length) return;
    const body: RunInput = { question_ids: questionIds, model_ids: modelIds, timeout_sec: 300, confirmed_api_calls: 0 };
    api.preview(body)
      .then((p) => { if (!ignore) { setPreview(p); setError(""); } })
      .catch((e: Error) => !ignore && setError(e.message));
    return () => { ignore = true; };
  }, [questionIds, modelIds]);

  async function start() {
    if (!questionIds.length) return setError("문항을 1개 이상 고르세요.");
    if (!modelIds.length) return setError("AI를 1개 이상 고르세요.");
    if (!validTimeout) return setError("제한 시간은 1초에서 3600초 사이로 입력하세요.");
    if (!preview) return;
    if (preview.api_calls && !apiConfirmed) return setError("API 요금이 발생하는 호출 횟수를 확인하고 체크하세요.");
    setStarting(true);
    try {
      const { id } = await api.start({
        question_ids: questionIds, model_ids: modelIds, timeout_sec: seconds, confirmed_api_calls: preview.api_calls,
      });
      location.hash = `#/results/${id}`;
    } catch (e) {
      setError((e as Error).message);
      setStarting(false);
    }
  }

  const toggle = (id: number) => setQuestionIds((ids) => (ids.includes(id) ? ids.filter((i) => i !== id) : [...ids, id]));

  return (
    <div className="run">
      <section>
        <h2>비교할 AI</h2>
        <AISelector multiple value={modelIds} onChange={setModelIds} />
      </section>

      <section>
        <div className="bar">
          <h2>문항</h2>
          {questions && questions.length > 0 && (
            <button onClick={() => setQuestionIds(questionIds.length === questions.length ? [] : questions.map((q) => q.id))}>
              {questionIds.length === questions.length ? "모두 해제" : "모두 선택"}
            </button>
          )}
        </div>
        {questions?.length === 0 && <p className="muted">등록한 문항이 없습니다. <a href="#/questions">문항을 먼저 추가하세요.</a></p>}
        <ul className="rows">
          {questions?.map((q) => (
            <li key={q.id}>
              <label className="check">
                <input type="checkbox" checked={questionIds.includes(q.id)} onChange={() => toggle(q.id)} />
                <span>{q.title}<small>{q.category} · {SCORING_LABEL[q.scoring]}</small></span>
              </label>
            </li>
          ))}
        </ul>
      </section>

      <section className="launch">
        <label className="inline" htmlFor="timeout">질문당 제한 시간(초)
          <input id="timeout" type="number" min={1} max={3600} value={timeout} onChange={(e) => setTimeoutSec(e.target.value)} />
        </label>
        {preview && (
          <p>
            모두 <strong>{preview.total_calls}회</strong> 호출합니다.
            <span className="muted"> 구독 {preview.subscription_calls}회 · API {preview.api_calls}회 · 로컬 {preview.local_calls}회</span>
          </p>
        )}
        {preview && preview.api_calls > 0 && (
          <label className="check warn">
            <input type="checkbox" checked={apiConfirmed} onChange={(e) => { setApiConfirmed(e.target.checked); setError(""); }} />
            <span>API 호출 {preview.api_calls}회에 요금이 발생하는 것을 확인했습니다.</span>
          </label>
        )}
        {error && <p className="error" role="alert">{error}</p>}
        <button className="primary" disabled={starting} onClick={() => void start()}>{starting ? "시작하는 중…" : "벤치마크 시작"}</button>
      </section>
    </div>
  );
}
