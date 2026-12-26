import { useState } from "react";
import type { ModelInfo, Providers } from "../../api";
import EntityForm from "./EntityForm";
import { text, type Data, type Editor } from "./fields";
import type { Field } from "./EntityForm";
import { selectClass } from "../../../../components/ui/classes";

const CUSTOM = "custom:";

// The connection editor. The provider is picked from presets grouped by API type
// (OpenAI-compatible, Anthropic-compatible, Google API); a new connection starts on OpenRouter.
// The model is optional and never typed: it is chosen from the models the server lists,
// which are fetched when the connection is saved.
export default function ConnectionForm({
  editor,
  busy,
  onSave,
  onCancel,
  providers,
  setEditor
}: {
  editor: Editor;
  busy: boolean;
  onSave: (data: Data) => void;
  onCancel: () => void;
  staff: boolean;
  providers: Providers;
  setEditor: React.Dispatch<React.SetStateAction<Editor | null>>;
}) {
  const data = editor.data;
  const kind = String(data.provider || providers.kinds[0]);
  const initialPreset = providers.presets.find(p => p.kind === kind && p.base_url === data.base_url)?.name ?? CUSTOM + kind;
  const [preset, setPreset] = useState(initialPreset);
  const models = (data.models_cache as ModelInfo[] | undefined) ?? [];
  const ids = models.map(m => m.id);
  const current = String(data.default_model ?? "");
  const modelChoices = ["", ...(current && !ids.includes(current) ? [current] : []), ...ids];
  const fields: Field[] = [text("name", "Name"), text("base_url", "Base URL"), {
    key: "default_model",
    label: "Default model (optional)",
    searchable: true,
    options: modelChoices,
    optionLabels: {
      "": "First listed model",
      ...Object.fromEntries(models.map(m => [m.id, m.label || m.id]))
    },
    hint: ids.length ? "Each conversation can pick any listed model." : "Models are fetched from the server when you save."
  }, {
    ...text("api_key", "API key", "secret"),
    hint: "Leave blank to keep the saved key."
  }, text("params", "Provider parameters (JSON)", "json"), text("enabled", "Enabled", "check"), text("is_default", "Workspace default", "check")];
  function choose(value: string) {
    setPreset(value);
    const p = providers.presets.find(p => p.name === value);
    const nextKind = p?.kind ?? value.slice(CUSTOM.length);
    setEditor(e => e ? {
      ...e,
      data: {
        ...e.data,
        provider: nextKind,
        ...(p ? {
          name: e.id ? e.data.name : p.name,
          base_url: p.base_url
        } : {}),
        // Another server lists other models.
        default_model: "",
        models_cache: []
      }
    } : e);
  }
  return <><h2>{editor.id ? "Edit" : "Configure"} connection</h2><EntityForm initial={data} fields={fields} busy={busy} onSave={d => onSave({
      ...d,
      provider: kind
    })} onCancel={onCancel} key={preset} extra={<>
                        <p className="agent-muted">
                          Conversation content and tool results are sent to this provider.
                        </p>
                        <label>
                          Provider
                          <select className={selectClass} value={preset} onChange={ev => choose(ev.target.value)}>
                            {providers.kinds.map(k => <optgroup key={k} label={providers.kind_labels?.[k] ?? k}>
                                {providers.presets.filter(p => p.kind === k).map(p => <option key={p.name} value={p.name}>{p.name}</option>)}
                                <option value={CUSTOM + k}>Other {providers.kind_labels?.[k] ?? k} server</option>
                              </optgroup>)}
                          </select>
                        </label>
                        {Boolean(data.has_api_key) && <p className="agent-muted">
                            Saved key: {String(data.api_key_hint)}
                          </p>}
                      </>} /></>;
}
