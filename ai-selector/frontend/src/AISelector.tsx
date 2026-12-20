import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { AddModelDialog } from "./AddModelDialog";
import "./ai-selector.css";
import { createSelectorApi } from "./api";
import { ACCESS_LABEL } from "./labels";
import type { Access, AdapterInfo, ModelInfo, ModelStatus } from "./types";

export interface AISelectorProps {
  /** false면 1개, true면 여러 개를 고른다. */
  multiple?: boolean;
  /** 고른 AI의 id. 1개만 고를 때도 배열이다. */
  value: string[];
  onChange: (ids: string[]) => void;
  /** 백엔드 라우터를 붙인 주소 */
  apiBase?: string;
  /** AI 목록이 바뀔 때마다 부른다. */
  onModelsChange?: (models: ModelInfo[]) => void;
}

type Check = ModelStatus | "testing";

const QUICK: { label: string; access: Access }[] = [
  { label: "구독만", access: "subscription" },
  { label: "API만", access: "api" },
  { label: "로컬만", access: "local" },
];

export function AISelector({ multiple = false, value, onChange, apiBase = "/api/ai", onModelsChange }: AISelectorProps) {
  const api = useMemo(() => createSelectorApi(apiBase), [apiBase]);
  const groupName = useId();
  const [adapters, setAdapters] = useState<AdapterInfo[]>([]);
  const [models, setModels] = useState<ModelInfo[] | null>(null);
  const [checks, setChecks] = useState<Record<string, Check>>({});
  const [adding, setAdding] = useState(false);
  const [deleting, setDeleting] = useState<string | null>(null);
  const [error, setError] = useState("");

  // 비동기 작업이 끝났을 때 최신 값을 쓰기 위한 참조
  const latest = useRef({ value, onChange, onModelsChange });
  latest.current = { value, onChange, onModelsChange };

  const load = useCallback(async () => {
    try {
      const [nextAdapters, nextModels] = await Promise.all([api.adapters(), api.models()]);
      setAdapters(nextAdapters);
      setModels(nextModels);
      setError("");
      const { value, onChange, onModelsChange } = latest.current;
      onModelsChange?.(nextModels);
      const usable = new Set(nextModels.filter((m) => m.enabled).map((m) => m.id));
      const kept = value.filter((id) => usable.has(id));
      if (kept.length !== value.length) onChange(kept);
    } catch (e) {
      setError((e as Error).message);
    }
  }, [api]);

  useEffect(() => { void load(); }, [load]);

  async function test(id: string) {
    setChecks((c) => ({ ...c, [id]: "testing" }));
    try {
      const status = await api.testModel(id);
      setChecks((c) => ({ ...c, [id]: status }));
    } catch (e) {
      setChecks((c) => ({ ...c, [id]: { model_id: id, ready: false, error: { code: "UNKNOWN", message: (e as Error).message } } }));
    }
  }

  async function added(model: ModelInfo) {
    setAdding(false);
    await load();
    const { value, onChange } = latest.current;
    onChange(multiple ? [...value, model.id] : [model.id]);
    await test(model.id);
  }

  async function remove(id: string) {
    try {
      await api.deleteModel(id);
      setDeleting(null);
      await load();
    } catch (e) {
      setError((e as Error).message);
    }
  }

  function toggle(id: string) {
    if (!multiple) onChange([id]);
    else onChange(value.includes(id) ? value.filter((v) => v !== id) : [...value, id]);
  }

  const infoOf = (model: ModelInfo) => adapters.find((a) => a.adapter === model.adapter);
  const providers = [...new Set(adapters.map((a) => a.provider))];

  return (
    <div className="ais-root">
      <div className="ais-bar">
        {multiple && models && models.length > 0 ? (
          <div className="ais-quick" role="group" aria-label="빠른 선택">
            {QUICK.map(({ label, access }) => {
              const ids = models.filter((m) => m.enabled && infoOf(m)?.access === access).map((m) => m.id);
              return ids.length > 0 && <button type="button" key={access} onClick={() => onChange(ids)}>{label}</button>;
            })}
            {value.length > 0 && <button type="button" onClick={() => onChange([])}>선택 해제</button>}
          </div>
        ) : <span />}
        <button type="button" onClick={() => setAdding(true)} disabled={!adapters.length}>+ AI 추가</button>
      </div>

      {error && <p className="ais-error" role="alert">{error} <button type="button" onClick={() => void load()}>다시 시도</button></p>}
      {!models && !error && <p className="ais-note">AI 목록을 불러오는 중…</p>}
      {models?.length === 0 && <p className="ais-empty">등록한 AI가 없습니다. ‘AI 추가’를 눌러 첫 AI를 등록하세요.</p>}

      {providers.map((provider) => {
        const items = models?.filter((m) => infoOf(m)?.provider === provider) ?? [];
        if (!items.length) return null;
        return (
          <section key={provider} className="ais-group" aria-label={provider}>
            <h3>{provider}</h3>
            <ul>
              {items.map((model) => {
                const info = infoOf(model)!;
                const check = checks[model.id];
                const testing = check === "testing";
                const status = !check ? "unknown" : check === "testing" ? "testing" : check.ready ? "ready" : "problem";
                return (
                  <li key={model.id} className="ais-item">
                    <div className="ais-row">
                      <label>
                        <input
                          type={multiple ? "checkbox" : "radio"}
                          name={groupName}
                          checked={value.includes(model.id)}
                          disabled={!model.enabled}
                          onChange={() => toggle(model.id)}
                        />
                        <span className="ais-name">{model.name}<small>{model.enabled ? [model.model ?? "CLI 기본 모델", info.default_url && info.label, model.base_url, model.has_api_key && "API 키 사용"].filter(Boolean).join(" · ") : "사용 안 함"}</small></span>
                      </label>
                      <span className={`ais-tag${info.billable ? " ais-billable" : ""}`}>{ACCESS_LABEL[info.access]}{info.billable && " · 요금 발생"}</span>
                      <span className={`ais-status ais-${status}`} role="status">
                        {{ unknown: "미확인", testing: "확인 중…", ready: "사용 가능", problem: "확인 필요" }[status]}
                      </span>
                      <span className="ais-buttons">
                        <button type="button" disabled={testing} onClick={() => void test(model.id)} aria-label={`${model.name} 연결 테스트`}>테스트</button>
                        <button type="button" onClick={() => setDeleting(model.id)} aria-label={`${model.name} 삭제`}>삭제</button>
                      </span>
                    </div>
                    {deleting === model.id && (
                      <p className="ais-confirm">목록에서 삭제할까요?
                        <button type="button" onClick={() => void remove(model.id)}>삭제</button>
                        <button type="button" onClick={() => setDeleting(null)}>취소</button>
                      </p>
                    )}
                    {check && check !== "testing" && check.error && <p className="ais-error"><code>{check.error.code}</code> {check.error.message}</p>}
                  </li>
                );
              })}
            </ul>
          </section>
        );
      })}

      {adding && <AddModelDialog api={api} adapters={adapters} onClose={() => setAdding(false)} onAdded={(m) => void added(m)} />}
    </div>
  );
}
