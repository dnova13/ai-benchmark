import { AISelector } from "ai-selector";
import { useEffect, useState } from "react";
import { api, SCORING_LABEL, type Question, type RunInput, type RunPreview, type Suite, type SuiteKey } from "./api";

export function RunView() {
  const [mode, setMode] = useState<"auto" | "manual">("auto");
  const [suites, setSuites] = useState<Suite[]>([]);
  const [suiteKey, setSuiteKey] = useState<SuiteKey>("quick");
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [questionIds, setQuestionIds] = useState<number[]>([]);
  const [modelIds, setModelIds] = useState<string[]>([]);
  const [timeout, setTimeoutSec] = useState("300");
  const [preview, setPreview] = useState<RunPreview | null>(null);
  const [apiConfirmed, setApiConfirmed] = useState(false);
  const [downloading, setDownloading] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    api.suites().then(setSuites).catch((e: Error) => setError(e.message));
    api.questions()
      .then((list) => { setQuestions(list); setQuestionIds(list.map((q) => q.id)); })
      .catch((e: Error) => setError(e.message));
  }, []);

  const suite = mode === "auto" ? suiteKey : null;
  const selected = suites.find((s) => s.key === suite);
  const needsDownload = selected !== undefined && !selected.questions.length;
  const ready = modelIds.length > 0 && (suite !== null ? selected !== undefined && !needsDownload : questionIds.length > 0);
  const seconds = Number(timeout);
  const validTimeout = seconds > 0 && seconds <= 3600;

  // 고른 내용이 바뀌면 호출 횟수를 다시 계산하고, 요금 확인도 다시 받는다.
  useEffect(() => {
    let ignore = false;
    setPreview(null);
    setApiConfirmed(false);
    if (!ready) return;
    const body: RunInput = { suite, question_ids: suite ? [] : questionIds, model_ids: modelIds, timeout_sec: 300, confirmed_api_calls: 0 };
    api.preview(body)
      .then((p) => { if (!ignore) { setPreview(p); setError(""); } })
      .catch((e: Error) => !ignore && setError(e.message));
    return () => { ignore = true; };
  }, [suite, questionIds, modelIds, ready]);

  async function download() {
    if (!suite) return;
    setDownloading(true);
    setError("");
    try {
      const loaded = await api.downloadSuite(suite);
      setSuites((list) => list.map((s) => (s.key === loaded.key ? loaded : s)));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setDownloading(false);
    }
  }

  async function start() {
    if (needsDownload) return setError("먼저 ‘문항 받기’를 누르세요.");
    if (!suite && !questionIds.length) return setError("문항을 1개 이상 고르세요.");
    if (!modelIds.length) return setError("AI를 1개 이상 고르세요.");
    if (!validTimeout) return setError("제한 시간은 1초에서 3600초 사이로 입력하세요.");
    if (!preview) return;
    if (preview.api_calls && !apiConfirmed) return setError("API 요금이 발생하는 호출 횟수를 확인하고 체크하세요.");
    setStarting(true);
    try {
      const { id } = await api.start({
        suite, question_ids: suite ? [] : questionIds, model_ids: modelIds, timeout_sec: seconds, confirmed_api_calls: preview.api_calls,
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
          <h2>측정 방법</h2>
          {mode === "manual" && questions && questions.length > 0 && (
            <button onClick={() => setQuestionIds(questionIds.length === questions.length ? [] : questions.map((q) => q.id))}>
              {questionIds.length === questions.length ? "모두 해제" : "모두 선택"}
            </button>
          )}
        </div>
        <div className="segments" role="group" aria-label="측정 방법">
          <button aria-pressed={mode === "auto"} onClick={() => setMode("auto")}>자동</button>
          <button aria-pressed={mode === "manual"} onClick={() => setMode("manual")}>직접</button>
        </div>
        {mode === "auto" && (
          <>
            <p className="muted small">준비된 문항으로 실행하고 채점까지 자동으로 합니다.</p>
            <ul className="rows">
              {suites.map((s, i) => (
                <li key={s.key}>
                  {s.source && !suites[i - 1]?.source && <h3>공개 벤치마크</h3>}
                  <label className="check">
                    <input type="radio" name="suite" checked={suiteKey === s.key} disabled={downloading} onChange={() => { setSuiteKey(s.key); setError(""); }} />
                    <span>{s.label} ({s.count}문항)<small>{s.description}</small></span>
                  </label>
                </li>
              ))}
            </ul>
            {needsDownload && (
              <div className="download">
                <button disabled={downloading} onClick={() => void download()}>{downloading ? "받는 중…" : `${selected.label} 문항 받기`}</button>
                <p className="muted small">Hugging Face에서 이 PC로 받습니다. 한 번만 받으면 됩니다.</p>
              </div>
            )}
            {selected?.source && (
              <p className="muted small">
                출처 <a href={selected.source} target="_blank" rel="noreferrer">{selected.label}</a> ({selected.license}). 일부만 뽑아 풀기 때문에 공식 점수와 다를 수 있고, AI가 이미 학습한 문항일 수 있습니다.
              </p>
            )}
            {!needsDownload && <details>
              <summary>어떤 문항인지 보기</summary>
              <ul className="rows">
                {selected?.questions.map((q) => (
                  <li key={q.id}>{q.title}<small>{q.category} · 정답 {q.expected.split("|")[0]}</small></li>
                ))}
              </ul>
            </details>}
          </>
        )}
        {mode === "manual" && <p className="muted small">내가 만든 문항으로 실행합니다. 글쓰기처럼 정답이 없는 문항은 직접 채점합니다.</p>}
        {mode === "manual" && questions?.length === 0 && <p className="muted">등록한 문항이 없습니다. <a href="#/questions">문항을 먼저 추가하세요.</a></p>}
        {mode === "manual" && <ul className="rows">
          {questions?.map((q) => (
            <li key={q.id}>
              <label className="check">
                <input type="checkbox" checked={questionIds.includes(q.id)} onChange={() => toggle(q.id)} />
                <span>{q.title}<small>{q.category} · {SCORING_LABEL[q.scoring]}</small></span>
              </label>
            </li>
          ))}
        </ul>}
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
