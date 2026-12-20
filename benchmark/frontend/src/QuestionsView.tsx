import { useEffect, useRef, useState, type FormEvent } from "react";
import { api, SCORING_LABEL, type Question, type QuestionInput, type Scoring } from "./api";

const EMPTY: QuestionInput = { title: "", prompt: "", category: "기본", scoring: "contains", expected: "", rubric: "" };

export function QuestionsView() {
  const [questions, setQuestions] = useState<Question[] | null>(null);
  const [editing, setEditing] = useState<{ id: number | null; data: QuestionInput } | null>(null);
  const [deleting, setDeleting] = useState<number | null>(null);
  const [error, setError] = useState("");

  const load = () => api.questions().then(setQuestions).catch((e: Error) => setError(e.message));
  useEffect(() => { void load(); }, []);

  async function remove(id: number) {
    try {
      await api.deleteQuestion(id);
      setDeleting(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  if (editing) {
    return (
      <QuestionForm
        key={editing.id ?? "new"}
        id={editing.id}
        initial={editing.data}
        categories={[...new Set(questions?.map((q) => q.category))]}
        onDone={() => { setEditing(null); void load(); }}
        onCancel={() => setEditing(null)}
      />
    );
  }

  return (
    <section>
      <div className="bar">
        <h2>문항</h2>
        <button onClick={() => setEditing({ id: null, data: EMPTY })}>+ 문항 추가</button>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {questions?.length === 0 && <p className="muted">아직 문항이 없습니다. 비교해 보고 싶은 질문을 추가하세요.</p>}
      <ul className="rows">
        {questions?.map((q) => (
          <li key={q.id}>
            <div className="bar">
              <div className="grow">{q.title}<small>{q.category} · {SCORING_LABEL[q.scoring]}</small></div>
              {deleting === q.id ? (
                <div className="buttons"><span>삭제할까요?</span><button onClick={() => void remove(q.id)}>삭제</button><button onClick={() => setDeleting(null)}>취소</button></div>
              ) : (
                <div className="buttons">
                  <button aria-label={`${q.title} 수정`} onClick={() => setEditing({ id: q.id, data: q })}>수정</button>
                  <button aria-label={`${q.title} 삭제`} onClick={() => setDeleting(q.id)}>삭제</button>
                </div>
              )}
            </div>
            <p className="clip muted">{q.prompt}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}

interface FormProps { id: number | null; initial: QuestionInput; categories: string[]; onDone: () => void; onCancel: () => void }

function QuestionForm({ id, initial, categories, onDone, onCancel }: FormProps) {
  const { title, prompt, category, scoring, expected, rubric } = initial;
  const [data, setData] = useState<QuestionInput>({ title, prompt, category, scoring, expected, rubric });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const first = useRef<HTMLInputElement>(null);
  useEffect(() => first.current?.focus(), []);

  const set = (change: Partial<QuestionInput>) => { setData((d) => ({ ...d, ...change })); setError(""); };

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!data.title.trim() || !data.prompt.trim()) return setError("제목과 질문을 입력하세요.");
    if (data.scoring !== "manual" && !data.expected.trim()) return setError("자동 채점에는 정답이 필요합니다.");
    setSaving(true);
    try {
      const body = { ...data, category: data.category.trim() || "기본" };
      await (id === null ? api.addQuestion(body) : api.updateQuestion(id, body));
      onDone();
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }

  return (
    <form className="form" onSubmit={submit}>
      <h2>{id === null ? "문항 추가" : "문항 수정"}</h2>
      <label>제목<input ref={first} value={data.title} maxLength={100} onChange={(e) => set({ title: e.target.value })} /></label>
      <label>분류
        <input value={data.category} maxLength={40} list="categories" onChange={(e) => set({ category: e.target.value })} />
        <datalist id="categories">{categories.map((c) => <option key={c} value={c} />)}</datalist>
      </label>
      <label>질문<textarea rows={6} value={data.prompt} onChange={(e) => set({ prompt: e.target.value })} /></label>
      <label>채점 방식
        <select value={data.scoring} onChange={(e) => set({ scoring: e.target.value as Scoring })}>
          {Object.entries(SCORING_LABEL).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      {data.scoring === "manual" ? (
        <label>채점 기준 (선택)<textarea rows={3} value={data.rubric} onChange={(e) => set({ rubric: e.target.value })} /></label>
      ) : (
        <label>정답<textarea rows={2} value={data.expected} onChange={(e) => set({ expected: e.target.value })} />
          <small>대소문자와 공백 차이는 무시합니다.{data.scoring === "choice" && " 정답은 C처럼 보기의 알파벳(A~J) 하나로 쓰고, 질문에 ‘마지막 줄에 정답: 뒤에 알파벳만 쓰라’고 적어 두세요."}{data.scoring === "answer" && " 답변의 마지막 ‘정답:’ 뒤를 비교하므로, 질문에 ‘마지막 줄에 정답: 뒤에 답만 쓰라’고 적어 두세요. 정답이 여러 표현이면 |로 나눕니다."}{data.scoring === "exact" && " 답변 전체가 정답과 같아야 하므로, 질문에 ‘정답만 쓰라’고 적어 두세요."}</small>
        </label>
      )}
      {error && <p className="error" role="alert">{error}</p>}
      <div className="buttons"><button type="button" onClick={onCancel}>취소</button><button className="primary" disabled={saving}>저장</button></div>
    </form>
  );
}
