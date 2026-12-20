export type Access = "subscription" | "api" | "local";

export type ErrorCode =
  | "NOT_INSTALLED" | "NOT_LOGGED_IN" | "NO_API_KEY" | "NOT_RUNNING"
  | "MODEL_NOT_FOUND" | "RATE_LIMITED" | "TIMEOUT" | "UNKNOWN";

export interface ErrorInfo { code: ErrorCode; message: string }

export interface AdapterInfo {
  adapter: string;
  provider: string;
  access: Access;
  billable: boolean;
  can_list_models: boolean;
}

export interface ModelInfo {
  id: string;
  name: string;
  kind: "cloud" | "local";
  adapter: string;
  model: string | null;
  enabled: boolean;
}

export interface ModelStatus { model_id: string; ready: boolean; error: ErrorInfo | null }

export interface AskRequest {
  model_id: string;
  prompt: string;
  options?: { timeout_sec?: number; temperature?: number | null };
}

export interface AskResponse {
  model_id: string;
  ok: boolean;
  text: string | null;
  latency_ms: number;
  input_tokens: number | null;
  output_tokens: number | null;
  tokens_per_sec: number | null;
  warnings: string[];
  error: ErrorInfo | null;
}
