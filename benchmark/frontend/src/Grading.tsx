import { useCallback, useEffect, useState } from "react";
import { api, type GradingQuestion } from "./api";

const POINTS = [1, 2, 3, 4, 5];

/** AI 이름을 가리고 직접 채점한다. 한 문항을 모두 채점하면 이름이 공개된다. */
export function Grading({ runId, onGraded }: { runId: number; onGraded: () => Promise<void> }) {
  const [questions, setQuestions] = useState<GradingQuestion[]>([]);
  const [error, setError] = useState("");

  const load = useCallback(() => api.grading(runId).then(setQuestions).catch((e: Error) => setError(e.message)), [runId]);
  useEffect(() => { void load(); }, [load]);

  async function grade(resultId: number, points: number) {
    try {
      await api.grade(resultId, points);
      setError("");
      await load();
      await onGraded();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <section>
      <h2>직접 채점</h2>
      <p className="muted">어느 AI의 답변인지 가렸습니다. 한 문항의 답변을 모두 채점하면 이름이 공개되고, 그 뒤에는 점수를 바꿀 수 없습니다.</p>
      {error && <p className="error" role="alert">{error}</p>}
      {questions.map(({ question, items }) => (
        <article key={question.id} className="question">
          <h3>{question.title}</h3>
          <p className="pre muted">{question.prompt}</p>
          {question.rubric && <p className="pre"><strong>채점 기준</strong> {question.rubric}</p>}
          <div className="answers">
            {items.map((item, index) => (
              <div key={item.result_id} className="answer">
                <h4>답변 {index + 1}</h4>
                <p className="pre">{item.text}</p>
                <div className="points" role="group" aria-label={`답변 ${index + 1} 점수`}>
                  {POINTS.map((p) => (
                    <button key={p} aria-pressed={item.points === p} aria-label={`${p}점`} onClick={() => void grade(item.result_id, p)}>{p}</button>
                  ))}
                  <small>1 나쁨, 5 좋음</small>
                </div>
              </div>
            ))}
          </div>
        </article>
      ))}
    </section>
  );
}
