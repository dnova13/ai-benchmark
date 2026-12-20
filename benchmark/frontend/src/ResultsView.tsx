import { useCallback, useEffect, useState } from "react";
import { api, dateTime, RUN_LABEL, runKind, type RunDetail, type RunInfo } from "./api";
import { Grading } from "./Grading";
import { Answers, Summary } from "./Report";

export function ResultsView({ runId }: { runId: number | null }) {
  return runId === null ? <RunList /> : <RunReport key={runId} id={runId} />;
}

function RunList() {
  const [runs, setRuns] = useState<RunInfo[] | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [error, setError] = useState("");
  const load = () => api.runs().then(setRuns).catch((e: Error) => setError(e.message));
  useEffect(() => { void load(); }, []);

  async function remove(id: number) {
    try {
      await api.deleteRun(id);
      setDeleting(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <section>
      <h2>실행 기록</h2>
      {error && <p className="error" role="alert">{error}</p>}
      {runs?.length === 0 && <p className="muted">아직 실행한 기록이 없습니다. <a href="#/run">첫 벤치마크를 시작하세요.</a></p>}
      <ul className="rows">
        {runs?.map((run) => (
          <li key={run.id} className="bar">
            <a className="grow" href={`#/results/${run.id}`}>{run.id}번 · {dateTime(run.created_at)}
              <small>
                {runKind(run.suite)} · {RUN_LABEL[run.status]} · {run.finished}/{run.total}회
                {run.failed > 0 && ` · 실패 ${run.failed}회`}{run.to_grade > 0 && ` · 채점 대기 ${run.to_grade}건`}
              </small>
            </a>
            {run.status !== "running" && (deleting === run.id ? (
              <div className="buttons"><span>기록을 영구 삭제할까요?</span><button onClick={() => void remove(run.id)}>삭제</button><button onClick={() => setDeleting(null)}>취소</button></div>
            ) : <button aria-label={`${run.id}번 기록 삭제`} onClick={() => setDeleting(run.id)}>삭제</button>)}
          </li>
        ))}
      </ul>
    </section>
  );
}

function RunReport({ id }: { id: number }) {
  const [run, setRun] = useState<RunDetail | null>(null);
  const [category, setCategory] = useState("");
  const [cancelling, setCancelling] = useState(false);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    try {
      setRun(await api.run(id, category));
      setError("");
    } catch (e) {
      setError((e as Error).message);
    }
  }, [id, category]);

  useEffect(() => { void load(); }, [load]);

  const running = run?.status === "running";
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(() => void load(), 1000);
    return () => clearInterval(timer);
  }, [running, load]);

  async function cancel() {
    setCancelling(true);
    await api.cancel(id).catch((e: Error) => setError(e.message));
    await load();
    setCancelling(false);
  }

  if (!run) return error ? <p className="error" role="alert">{error} <a href="#/results">기록 목록으로</a></p> : <p className="muted">불러오는 중…</p>;

  return (
    <>
      <section>
        <p><a href="#/results">← 실행 기록</a></p>
        <div className="bar">
          <h2>{run.id}번 결과 <small>{runKind(run.suite)} · {dateTime(run.created_at)} · {RUN_LABEL[run.status]}</small></h2>
          {run.categories.length > 1 && (
            <label className="inline" htmlFor="category">분류
              <select id="category" value={category} onChange={(e) => setCategory(e.target.value)}>
                <option value="">전체</option>
                {run.categories.map((c) => <option key={c}>{c}</option>)}
              </select>
            </label>
          )}
        </div>
        {error && <p className="error" role="alert">{error}</p>}
        {running && (
          <div className="bar progress">
            <progress max={run.total} value={run.finished} aria-label="진행 상황" />
            <span>{run.finished}/{run.total}회</span>
            <button onClick={() => void cancel()} disabled={cancelling}>{cancelling ? "중단하는 중…" : "중단"}</button>
          </div>
        )}
      </section>
      {!running && run.to_grade > 0 && <Grading runId={id} onGraded={load} />}
      <Summary items={run.summary} running={running} />
      <Answers results={run.results} />
    </>
  );
}
