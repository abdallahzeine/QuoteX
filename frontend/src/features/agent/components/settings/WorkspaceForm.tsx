import type { Settings } from "../../api";
import EntityForm from "./EntityForm";
import { text, select, type Data, type Editor } from "./fields";
import type { Field } from "./EntityForm";
export default function WorkspaceForm({
  editor,
  busy,
  onSave,
  onCancel,
  settings
}: {
  editor: Editor;
  busy: boolean;
  onSave: (data: Data) => void;
  onCancel: () => void;
  settings: Settings | null;
}) {
  const fields: Field[] = [select("default_permission_mode", "Default permission mode", ["ask", "auto", "full_auto"]), text("custom_instructions", "Custom instructions", "textarea"), select("search_backend", "Search backend", ["duckduckgo", "brave", "searxng"]), text("search_base_url", "Search base URL"), {
    ...text("search_key", "Search key", "secret"),
    hint: settings?.has_search_key ? "A key is saved. Leave blank to retain it." : "No saved key."
  }, select("memory_write_mode", "Memory write mode", ["auto", "ask", "off"]), text("limits", "Limits (JSON)", "json")];
  return <><h2>{editor.id ? "Edit" : "Configure"} settings</h2><EntityForm initial={editor.data} fields={fields} busy={busy} onSave={onSave} onCancel={onCancel} extra={<></>} /></>;
}
