import { useState } from "react";
import type { Providers } from "../../api";
import EntityForm from "./EntityForm";
import { text, select, type Data, type Editor } from "./fields";
import type { Field } from "./EntityForm";
import { selectClass } from "../../../../components/ui/classes";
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
  const [preset, setPreset] = useState("");
  const fields: Field[] = [text("name", "Name"), select("provider", "Provider", providers?.kinds ?? []), text("base_url", "Base URL"), text("default_model", "Default model"), {
    ...text("api_key", "API key", "secret"),
    hint: "Leave blank to keep the saved key."
  }, text("params", "Provider parameters (JSON)", "json"), text("enabled", "Enabled", "check"), text("is_default", "Workspace default", "check")];
  return <><h2>{editor.id ? "Edit" : "Configure"} connection</h2><EntityForm initial={editor.data} fields={fields} busy={busy} onSave={onSave} onCancel={onCancel} key={preset} extra={<>                      <>
                        <p className="agent-muted">
                          Conversation content and tool results are sent to this provider.
                        </p>
                        <label>
                          Preset
                          <select className={selectClass} value={preset} onChange={ev => {
            const p = providers?.presets.find(p => p.name === ev.target.value);
            setPreset(ev.target.value);
            if (p) setEditor(e => e ? {
              ...e,
              data: {
                ...e.data,
                name: p.name,
                provider: p.kind,
                base_url: p.base_url,
                default_model: p.example_model
              }
            } : e);
          }}>
                            <option value="">Custom connection</option>
                            {providers?.presets.map(p => <option key={p.name}>{p.name}</option>)}
                          </select>
                        </label>
                        {Boolean(editor.data.has_api_key) && <p className="agent-muted">
                            Saved key: {String(editor.data.api_key_hint)}
                          </p>}
                      </></>} /></>;
}
