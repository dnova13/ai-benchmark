import { ACCESS_LABEL } from "ai-selector";
import { seconds, type ModelSummary, type Result } from "./api";

const points = (value: number | null) => (value === null ? "-" : `${value}점`);

export function Summary({ items, running }: { items: ModelSummary[]; running: boolean }) {
  const anyProvisional = items.some((s) => s.provisional);
  const hasSubscription = items.some((s) => s.model.access === "subscription");
  const categories = Object.keys(items[0]?.category_scores ?? {});
  const hasSpeed = items.some((s) => s.avg_tokens_per_sec !== null);
  return (
    <section>
      <h2>AI별 비교</h2>
      {anyProvisional && (
        <p className="notice">{running ? "실행 중이라 순위가 바뀔 수 있습니다." : "채점하지 않았거나 실패한 문항이 있어 순위가 확정이 아닙니다. 채점된 문항 수를 함께 보세요."}</p>
      )}
      <div className="charts">
        <Bars title="평균 점수" note="100점 만점, 높을수록 좋음" items={items} value={(s) => s.score} max={100} format={points} />
        <Bars title="평균 소요 시간" note="성공한 답변만, 짧을수록 좋음" items={items} value={(s) => s.avg_latency_ms} format={seconds} />
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr><th>순위</th><th>AI</th><th>방식</th><th>평균 점수</th><th>자동</th><th>직접</th><th>채점된 문항</th><th>소요 시간</th>{hasSpeed && <th>생성 속도</th>}<th>실패율</th></tr>
          </thead>
          <tbody>
            {items.map((s) => (
              <tr key={s.model.id}>
                <td>{s.rank ?? "-"}</td>
                <th scope="row">{s.model.name}</th>
                <td>{ACCESS_LABEL[s.model.access]}</td>
                <td>{points(s.score)}</td>
                <td>{points(s.auto_score)}</td>
                <td>{points(s.manual_score)}</td>
                <td>{s.scored}/{s.total}</td>
                <td>{seconds(s.avg_latency_ms)}</td>
                {hasSpeed && <td>{s.avg_tokens_per_sec === null ? "-" : `${s.avg_tokens_per_sec}토큰/초`}</td>}
                <td>{s.failure_rate === null ? "-" : `${s.failure_rate}%`}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {categories.length > 1 && (
        <>
          <h3>분류별 평균 점수</h3>
          <div className="scroll">
            <table className="by-category">
              <thead><tr><th>AI</th>{categories.map((c) => <th key={c}>{c}</th>)}</tr></thead>
              <tbody>
                {items.map((s) => (
                  <tr key={s.model.id}><th scope="row">{s.model.name}</th>{categories.map((c) => <td key={c}>{points(s.category_scores[c])}</td>)}</tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
      {hasSubscription && <p className="muted small">구독의 소요 시간에는 CLI를 켜는 시간이 들어가고, 답변에는 CLI 기본 지시문이 영향을 줄 수 있습니다. 모델 자체의 성능은 같은 방식끼리 비교하세요.</p>}
    </section>
  );
}

interface BarsProps {
  title: string;
  note: string;
  items: ModelSummary[];
  value: (s: ModelSummary) => number | null;
  format: (value: number | null) => string;
  max?: number;
}

function Bars({ title, note, items, value, format, max }: BarsProps) {
  const top = max ?? Math.max(...items.map((s) => value(s) ?? 0), 1);
  return (
    <figure>
      <figcaption>{title}<small>{note}</small></figcaption>
      {items.map((s) => {
        const v = value(s);
        return (
          <div key={s.model.id} className="bar-row" title={`${s.model.name} (${ACCESS_LABEL[s.model.access]}): ${v === null ? "값 없음" : format(v)}`}>
            <span className="bar-label">{s.model.name}</span>
            <span className="bar-track">{v !== null && <span className="bar-fill" style={{ width: `${(v / top) * 100}%` }} />}</span>
            <span className="bar-value">{format(v)}</span>
          </div>
        );
      })}
    </figure>
  );
}

const STATUS = { pending: "대기 중", running: "실행 중…", done: "", failed: "실패", cancelled: "중단함" };

export function Answers({ results }: { results: Result[] }) {
  const groups = new Map<number, Result[]>();
  for (const r of results) groups.set(r.question.id, [...(groups.get(r.question.id) ?? []), r]);
  return (
    <section>
      <h2>문항별 답변</h2>
      {[...groups.values()].map((items) => {
        const { question } = items[0];
        return (
          <article key={question.id} className="question">
            <h3>{question.title} <small>{question.category}</small></h3>
            <p className="pre muted">{question.prompt}</p>
            {question.scoring !== "manual" && <p className="pre"><strong>정답</strong> {question.expected.replaceAll("|", " 또는 ")}</p>}
            <div className="answers">
              {items.map((r) => (
                <div key={r.id} className="answer">
                  <h4>{r.model.name} <small>{ACCESS_LABEL[r.model.access]}</small></h4>
                  {r.text_hidden ? (
                    <p className="muted">{r.status === "done" ? "채점이 끝나면 공개됩니다." : STATUS[r.status]}</p>
                  ) : (
                    <>
                      <p className="muted small">
                        {[
                          STATUS[r.status],
                          r.score !== null && points(r.score),
                          r.status === "done" && seconds(r.latency_ms),
                          r.output_tokens !== null && `출력 ${r.output_tokens.toLocaleString()}토큰`,
                        ].filter(Boolean).join(" · ")}
                      </p>
                      {r.text && <p className="pre">{r.text}</p>}
                      {r.error && <p className="error"><code>{r.error.code}</code> {r.error.message}</p>}
                      {r.warnings.map((w) => <p key={w} className="muted small">{w}</p>)}
                    </>
                  )}
                </div>
              ))}
            </div>
          </article>
        );
      })}
    </section>
  );
}
