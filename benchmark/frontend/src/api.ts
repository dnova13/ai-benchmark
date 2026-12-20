import { requestJson, type Access, type ErrorInfo } from "ai-selector";

export type Scoring = "answer" | "choice" | "exact" | "contains" | "manual";
export type RunStatus = "running" | "done" | "cancelled" | "interrupted";

export interface QuestionInput { title: string; prompt: string; category: string; scoring: Scoring; expected: string; rubric: string }
export interface Question extends QuestionInput { id: number }
export type SuiteKey = "quick" | "full" | "hard" | "mmlu_pro" | "kmmlu";
export interface Suite { key: SuiteKey; label: string; description: string; questions: Question[]; count: number; source: string | null; license: string | null }
export interface RunInput { suite: SuiteKey | null; question_ids: number[]; model_ids: string[]; timeout_sec: number; confirmed_api_calls: number }
export interface RunPreview { total_calls: number; api_calls: number; subscription_calls: number; local_calls: number }
export interface ModelSnapshot { id: string; name: string; provider: string; access: Access; model: string | null }

export interface Result {
  id: number;
  question: Question;
  model: ModelSnapshot;
  status: "pending" | "running" | "done" | "failed" | "cancelled";
  text: string | null;
  latency_ms: number | null;
  input_tokens: number | null;
  output_tokens: number | null;
  tokens_per_sec: number | null;
  warnings: string[];
  error: ErrorInfo | null;
  score: number | null;
  text_hidden: boolean;
}

export interface ModelSummary {
  model: ModelSnapshot;
  rank: number | null;
  score: number | null;
  auto_score: number | null;
  manual_score: number | null;
  scored: number;
  total: number;
  failed: number;
  failure_rate: number | null;
  category_scores: Record<string, number | null>;
  avg_latency_ms: number | null;
  avg_tokens_per_sec: number | null;
  provisional: boolean;
}

export interface RunInfo {
  id: number; suite: SuiteKey | null; status: RunStatus; created_at: string; finished_at: string | null;
  total: number; finished: number; failed: number; to_grade: number;
}
export interface RunDetail extends RunInfo { categories: string[]; summary: ModelSummary[]; results: Result[] }
export interface GradingQuestion { question: Question; items: { result_id: number; text: string; points: number | null }[] }

const base = "/api/benchmark";

export const api = {
  suites: () => requestJson<Suite[]>(`${base}/suites`),
  downloadSuite: (key: SuiteKey) => requestJson<Suite>(`${base}/suites/${key}/download`, "POST"),
  questions: () => requestJson<Question[]>(`${base}/questions`),
  addQuestion: (data: QuestionInput) => requestJson<Question>(`${base}/questions`, "POST", data),
  updateQuestion: (id: number, data: QuestionInput) => requestJson<Question>(`${base}/questions/${id}`, "PUT", data),
  deleteQuestion: (id: number) => requestJson<void>(`${base}/questions/${id}`, "DELETE"),
  runs: () => requestJson<RunInfo[]>(`${base}/runs`),
  preview: (data: RunInput) => requestJson<RunPreview>(`${base}/runs/preview`, "POST", data),
  start: (data: RunInput) => requestJson<{ id: number }>(`${base}/runs`, "POST", data),
  run: (id: number, category: string) =>
    requestJson<RunDetail>(`${base}/runs/${id}${category ? `?category=${encodeURIComponent(category)}` : ""}`),
  cancel: (id: number) => requestJson<void>(`${base}/runs/${id}/cancel`, "POST"),
  deleteRun: (id: number) => requestJson<void>(`${base}/runs/${id}`, "DELETE"),
  grading: (id: number) => requestJson<GradingQuestion[]>(`${base}/runs/${id}/grading`),
  grade: (resultId: number, points: number) => requestJson<void>(`${base}/results/${resultId}/score`, "PUT", { points }),
};

export const SCORING_LABEL: Record<Scoring, string> = { answer: "자동: 최종 답 비교", choice: "자동: 객관식", exact: "자동: 정확히 일치", contains: "자동: 정답 포함", manual: "직접 채점" };
export const RUN_LABEL: Record<RunStatus, string> = { running: "실행 중", done: "완료", cancelled: "중단함", interrupted: "중단됨 (서버 종료)" };

export const runKind = (suite: SuiteKey | null) => (suite ? { quick: "자동, 빠른 측정", full: "자동, 전체 측정", hard: "자동, 어려운 측정", mmlu_pro: "공개 벤치마크, MMLU-Pro", kmmlu: "공개 벤치마크, KMMLU" }[suite] : "직접");

export const seconds = (ms: number | null) => (ms === null ? "-" : `${(ms / 1000).toFixed(1)}초`);
export const dateTime = (iso: string) => new Date(iso).toLocaleString("ko-KR", { dateStyle: "medium", timeStyle: "short" });
