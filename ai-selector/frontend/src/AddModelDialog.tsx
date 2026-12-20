import { useEffect, useId, useRef, useState, type FormEvent } from "react";
import type { SelectorApi } from "./api";
import { ACCESS_LABEL, ACCESS_NOTE, modelLabel, modelOption } from "./labels";
import type { Access, AdapterInfo, ModelInfo } from "./types";

const CUSTOM = "__custom__";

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
  const [manual, setManual] = useState(false);
  const [name, setName] = useState("");
  const [options, setOptions] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => dialog.current?.showModal(), []);

  // 주소 입력칸의 값과, 실제로 모델 목록을 불러온 주소를 따로 둔다.
  const [address, setAddress] = useState(adapter.default_url ?? "");
  const [target, setTarget] = useState({ url: adapter.default_url ?? "", key: "", attempt: 0 });
  const [apiKey, setApiKey] = useState("");
  const customUrl = (url: string) => (url.trim() && url.trim() !== adapter.default_url ? url.trim() : null);

  useEffect(() => {
    const url = adapter.default_url ?? "";
    setAddress(url);
    setApiKey("");
    setTarget((t) => ({ url, key: "", attempt: t.attempt + 1 }));
  }, [adapter.adapter, adapter.default_url]);

  useEffect(() => {
    let ignore = false;
    setModel("");
    setManual(false);
    setOptions([]);
    setError("");
    setLoading(adapter.can_list_models);
    if (!adapter.can_list_models) return;
    api.adapterModels(adapter.adapter, adapter.default_url && target.url !== adapter.default_url ? target.url : null, target.key || null)
      .then((result) => {
        if (ignore) return;
        setOptions(result.models);
        setModel(result.models[0] ?? "");
        if (result.error) setError(result.error.message);
        else if (!result.models.length) setError("서버에 고를 수 있는 모델이 없습니다. 서버에서 모델을 먼저 받으세요.");
      })
      .catch((e: Error) => !ignore && setError(e.message))
      .finally(() => !ignore && setLoading(false));
    return () => { ignore = true; };
  }, [api, adapter.adapter, adapter.can_list_models, adapter.default_url, target]);

  function changeAddress(value: string) {
    setAddress(value);
    // 다른 서버의 모델이 남아 있지 않게 비운다.
    setOptions([]);
    setModel("");
    setError("");
  }

  const loadModels = () => setTarget((t) => ({ url: address.trim() || adapter.default_url || "", key: apiKey.trim(), attempt: t.attempt + 1 }));

  // 클라우드는 목록을 못 불러오거나 원하는 모델이 없으면 직접 입력할 수 있다.
  const useSelect = access === "local" || loading || (options.length > 0 && !manual);

  const suggested = adapter.access === "local"
    ? model || "로컬 모델"
    : `${model ? (modelLabel(model) === model ? `${adapter.provider} ${model}` : modelLabel(model)) : `${adapter.provider} 기본 모델`} (${ACCESS_LABEL[access]})`;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (access !== "subscription" && !model.trim()) {
      setError((e) => e || (adapter.default_url ? "‘모델 불러오기’를 누른 뒤 모델을 선택하세요." : "모델을 선택하세요."));
      return;
    }
    setSaving(true);
    setError("");
    try {
      onAdded(await api.addModel({ name: name.trim() || suggested, adapter: adapter.adapter, model: model.trim() || null, base_url: adapter.default_url ? customUrl(address) : null, api_key: adapter.default_url ? apiKey.trim() || null : null }));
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

        {choices.length > 1 && (
          <fieldset>
            <legend>{access === "local" ? "서버 종류" : "AI"}</legend>
            <div className="ais-segments">
              {choices.map((item) => (
                <button type="button" key={item.adapter} aria-pressed={item === adapter} onClick={() => setAdapterName(item.adapter)}>{access === "local" ? item.label : item.provider}</button>
              ))}
            </div>
          </fieldset>
        )}

        {adapter.default_url && (
          <div className="ais-field">
            <label htmlFor={`${fieldId}-url`}>서버 주소</label>
            <div className="ais-inline">
              <input
                id={`${fieldId}-url`} value={address} placeholder={adapter.default_url} autoComplete="off" spellCheck={false} inputMode="url"
                onChange={(e) => changeAddress(e.target.value)}
                onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); loadModels(); } }}
              />
              <button type="button" onClick={loadModels} disabled={loading}>모델 불러오기</button>
            </div>
            {adapter.adapter === "openai_compatible" && <p className="ais-note">위에 없는 서버도 OpenAI 호환 API를 제공하면 쓸 수 있습니다.</p>}
          </div>
        )}

        {adapter.default_url && (
          <div className="ais-field">
            <label htmlFor={`${fieldId}-key`}>API 키 (필요한 서버만)</label>
            <input
              id={`${fieldId}-key`} type="password" value={apiKey} autoComplete="off" spellCheck={false} placeholder="없으면 비워두세요"
              onChange={(e) => { setApiKey(e.target.value); setError(""); }}
              onKeyDown={(e) => { if (e.key === "Enter") { e.preventDefault(); loadModels(); } }}
            />
            {apiKey && <p className="ais-note">키는 이 PC에만 저장하고 위 주소로만 보냅니다. 입력한 뒤 ‘모델 불러오기’를 누르세요.{/^https:/i.test(address.trim()) || /^(https?:\/\/)?(localhost|127\.0\.0\.1|\[::1\])(:|\/|$)/i.test(address.trim()) ? "" : " http 주소라서 키가 암호화되지 않고 전송됩니다."}</p>}
          </div>
        )}

        <div className="ais-field">
          <label htmlFor={`${fieldId}-model`}>모델</label>
          {useSelect ? (
            <select
              id={`${fieldId}-model`} value={model}
              onChange={(e) => {
                const custom = e.target.value === CUSTOM;
                setManual(custom);
                setModel(custom ? "" : e.target.value);
              }}
            >
              {!options.length && <option value="">{loading ? "불러오는 중…" : "불러온 모델 없음"}</option>}
              {options.map((item) => <option key={item} value={item}>{modelOption(item)}</option>)}
              {options.length > 0 && access === "subscription" && <option value="">CLI 기본 모델 (버전은 CLI가 정함)</option>}
              {options.length > 0 && access !== "local" && <option value={CUSTOM}>직접 입력…</option>}
            </select>
          ) : (
            <div className="ais-inline">
              <input
                id={`${fieldId}-model`} value={model} onChange={(e) => setModel(e.target.value)} autoFocus={manual} autoComplete="off" spellCheck={false}
                placeholder={access === "subscription" ? "비워두면 CLI 기본 모델" : "모델명 입력"}
              />
              {options.length > 0 && <button type="button" onClick={() => { setManual(false); setModel(options[0]); }}>목록에서 고르기</button>}
            </div>
          )}
          {access === "subscription" && <p className="ais-note">
            {model.startsWith("claude-fable") ? "Fable은 요금제에 따라 사용 크레딧이 따로 필요할 수 있습니다." : "쓸 수 있는 모델은 요금제와 CLI 버전에 따라 다릅니다."}
          </p>}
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
