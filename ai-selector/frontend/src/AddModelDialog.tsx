import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import type { SelectorApi } from "./api";
import { ACCESS_LABEL, ACCESS_NOTE } from "./labels";
import type { Access, AdapterInfo, ModelInfo } from "./types";

interface Props {
  api: SelectorApi;
  adapters: AdapterInfo[];
  onClose: () => void;
  onAdded: (model: ModelInfo) => void;
}

export function AddModelDialog({ api, adapters, onClose, onAdded }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  const fieldId = useId();
  const accesses = [...new Set(adapters.map((a) => a.access))];
  const [access, setAccess] = useState<Access>(accesses[0]);
  const choices = adapters.filter((a) => a.access === access);
  const [adapterName, setAdapterName] = useState(choices[0].adapter);
  const adapter = choices.find((a) => a.adapter === adapterName) ?? choices[0];

  const [model, setModel] = useState("");
  const [name, setName] = useState("");
  const [options, setOptions] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => dialog.current?.showModal(), []);

  useEffect(() => {
    let ignore = false;
    setModel("");
    setOptions([]);
    setError("");
    setLoading(adapter.can_list_models);
    if (!adapter.can_list_models) return;
    api.adapterModels(adapter.adapter)
      .then((result) => {
        if (ignore) return;
        setOptions(result.models);
        setModel(result.models[0] ?? "");
        if (result.error) setError(result.error.message);
        else if (!result.models.length) setError("고를 수 있는 모델이 없습니다. 로컬이라면 먼저 `ollama pull 모델명`으로 받으세요.");
      })
      .catch((e: Error) => !ignore && setError(e.message))
      .finally(() => !ignore && setLoading(false));
    return () => { ignore = true; };
  }, [api, adapter.adapter, adapter.can_list_models]);

  // 구독은 목록을 못 불러와도 모델명을 직접 쓰거나 비워둘 수 있다.
  const useSelect = adapter.can_list_models && (access !== "subscription" || loading || options.length > 0);

  const suggested = adapter.access === "local"
    ? model || "로컬 모델"
    : `${adapter.provider} ${model || "기본 모델"} (${ACCESS_LABEL[access]})`;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (useSelect && !model) {
      setError((e) => e || "모델을 선택하세요.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      onAdded(await api.addModel({ name: name.trim() || suggested, adapter: adapter.adapter, model: model.trim() || null }));
    } catch (e) {
      setError((e as Error).message);
      setSaving(false);
    }
  }

  return (
    <dialog ref={dialog} className="ais-dialog" aria-labelledby={`${fieldId}-title`} onClose={onClose}>
      <form onSubmit={submit}>
        <h2 id={`${fieldId}-title`}>AI 추가</h2>

        <fieldset>
          <legend>연결 방식</legend>
          <div className="ais-segments">
            {accesses.map((item) => (
              <button type="button" key={item} aria-pressed={item === access} onClick={() => setAccess(item)}>{ACCESS_LABEL[item]}</button>
            ))}
          </div>
          <p className="ais-note">{ACCESS_NOTE[access]}</p>
        </fieldset>

        {access !== "local" && (
          <fieldset>
            <legend>AI</legend>
            <div className="ais-segments">
              {choices.map((item) => (
                <button type="button" key={item.adapter} aria-pressed={item === adapter} onClick={() => setAdapterName(item.adapter)}>{item.provider}</button>
              ))}
            </div>
          </fieldset>
        )}

        <div className="ais-field">
          <label htmlFor={`${fieldId}-model`}>모델</label>
          {useSelect ? (
            <select id={`${fieldId}-model`} value={model} onChange={(e) => setModel(e.target.value)}>
              {!options.length && <option value="">{loading ? "불러오는 중…" : "선택할 모델 없음"}</option>}
              {options.map((item) => <option key={item}>{item}</option>)}
            </select>
          ) : (
            <input id={`${fieldId}-model`} value={model} onChange={(e) => setModel(e.target.value)} placeholder="비워두면 CLI 기본 모델" autoComplete="off" spellCheck={false} />
          )}
        </div>

        <div className="ais-field">
          <label htmlFor={`${fieldId}-name`}>표시 이름</label>
          <input id={`${fieldId}-name`} value={name} maxLength={80} onChange={(e) => setName(e.target.value)} placeholder={suggested} autoComplete="off" />
        </div>

        {error && <p className="ais-error" role="alert">{error}</p>}

        <div className="ais-actions">
          <button type="button" onClick={() => dialog.current?.close()}>취소</button>
          <button type="submit" className="ais-primary" disabled={saving || loading}>{saving ? "저장 중…" : "저장하고 연결 테스트"}</button>
        </div>
      </form>
    </dialog>
  );
}
