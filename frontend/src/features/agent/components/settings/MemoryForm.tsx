import type {} from "../../api";
import EntityForm from "./EntityForm";
import { text, select, type Data, type Editor } from "./fields";
import type { Field } from "./EntityForm";
export default function MemoryForm({
  editor,
  busy,
  onSave,
  onCancel,
  staff
}: {
  editor: Editor;
  busy: boolean;
  onSave: (data: Data) => void;
  onCancel: () => void;
  staff: boolean;
}) {
  const fields: Field[] = [{
    ...select("scope", "Scope", staff ? ["user", "workspace"] : ["user"]),
    disabled: Boolean(editor?.id),
    hint: editor?.id ? "The scope of an existing memory cannot change." : undefined
  }, select("kind", "Kind", ["preference", "fact", "instruction"]), text("title", "Title"), text("content", "Content", "textarea"), text("pinned", "Pinned", "check"), text("enabled", "Enabled", "check")];
  return <><h2>{editor.id ? "Edit" : "Configure"} memory</h2><EntityForm initial={editor.data} fields={fields} busy={busy} onSave={onSave} onCancel={onCancel} extra={<></>} /></>;
}
