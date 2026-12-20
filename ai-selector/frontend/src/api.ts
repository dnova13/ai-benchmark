import type { AdapterInfo, AskRequest, AskResponse, ErrorInfo, ModelInfo, ModelStatus } from "./types";

/** 서버가 보낸 오류를 화면에 바로 보여줄 수 있는 문장으로 바꿔 던진다. */
export async function requestJson<T>(url: string, method = "GET", body?: unknown): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers: body === undefined ? undefined : { "content-type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new Error("서버에 연결할 수 없습니다. 서버가 켜져 있는지 확인하세요.");
  }
  if (response.status === 204) return undefined as T;
  const data = await response.json().catch(() => null);
  if (response.ok) return data as T;
  if (typeof data?.detail === "string") throw new Error(data.detail);
  const reason = data?.detail?.[0]?.msg;
  if (typeof reason === "string" && /[가-힣]/.test(reason)) throw new Error(reason.replace(/^Value error, /, ""));
  if (response.status === 422) throw new Error("입력한 값을 확인하세요.");
  throw new Error(`요청을 처리하지 못했습니다. 서버가 켜져 있는지 확인하세요. (${response.status})`);
}

export function createSelectorApi(base = "/api/ai") {
  const id = encodeURIComponent;
  return {
    adapters: () => requestJson<AdapterInfo[]>(`${base}/adapters`),
    adapterModels: (adapter: string, baseUrl: string | null = null, apiKey: string | null = null) =>
      requestJson<{ models: string[]; error: ErrorInfo | null }>(`${base}/adapters/${id(adapter)}/models`, "POST", { base_url: baseUrl, api_key: apiKey }),
    models: () => requestJson<ModelInfo[]>(`${base}/models`),
    addModel: (data: { name: string; adapter: string; model: string | null; base_url?: string | null; api_key?: string | null }) =>
      requestJson<ModelInfo>(`${base}/models`, "POST", data),
    updateModel: (modelId: string, data: Partial<Pick<ModelInfo, "name" | "model" | "base_url" | "enabled">> & { api_key?: string | null }) =>
      requestJson<ModelInfo>(`${base}/models/${id(modelId)}`, "PATCH", data),
    deleteModel: (modelId: string) => requestJson<void>(`${base}/models/${id(modelId)}`, "DELETE"),
    testModel: (modelId: string) => requestJson<ModelStatus>(`${base}/models/${id(modelId)}/test`, "POST"),
    ask: (data: AskRequest) => requestJson<AskResponse>(`${base}/ask`, "POST", data),
  };
}

export type SelectorApi = ReturnType<typeof createSelectorApi>;
