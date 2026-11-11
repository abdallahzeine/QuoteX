import type {} from "../../api";
import EntityForm from "./EntityForm";
import { text, select, type Data, type Editor } from "./fields";
import type { Field } from "./EntityForm";
export default function McpServerForm({
  editor,
  busy,
  onSave,
  onCancel
}: {
  editor: Editor;
  busy: boolean;
  onSave: (data: Data) => void;
  onCancel: () => void;
}) {
  const fields: Field[] = [text("name", "Name"), text("slug", "Slug"), select("transport", "Transport", ["stdio", "streamable_http"]), text("command", "Command"), text("args", "Arguments (one per line)", "lines"), text("url", "URL"), {
    ...text("env", "Environment (JSON)", "secret"),
    hint: "Leave blank to retain saved environment variables."
  }, {
    ...text("headers", "Headers (JSON)", "secret"),
    hint: "Leave blank to retain saved headers."
  }, select("approval", "Approval", ["ask", "auto"]), text("disabled_tools", "Disabled tools (one per line)", "lines"), text("timeout_s", "Timeout (seconds)", "number"), text("enabled", "Enabled", "check")];
  return <><h2>{editor.id ? "Edit" : "Configure"} server</h2><EntityForm initial={editor.data} fields={fields} busy={busy} onSave={onSave} onCancel={onCancel} extra={<>                      <p className="agent-muted">
                        Saved environment:{" "}
                        {Object.entries((editor.data.env_hint ?? {}) as Data).map(([k, v]) => `${k}: ${v}`).join(", ") || "none"}
                        . Saved headers:{" "}
                        {Object.entries((editor.data.headers_hint ?? {}) as Data).map(([k, v]) => `${k}: ${v}`).join(", ") || "none"}
                        .
                      </p></>} /></>;
}
