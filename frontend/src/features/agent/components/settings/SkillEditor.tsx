import type { SkillDetail } from "../../api";
import EntityForm from "./EntityForm";
import { text, type Data, type Editor } from "./fields";
import type { Field } from "./EntityForm";
import { inputClass, textareaClass } from "../../../../components/ui/classes";
export default function SkillEditor({
  editor,
  busy,
  onSave,
  onCancel,
  refs,
  setRefs
}: {
  editor: Editor;
  busy: boolean;
  onSave: (data: Data) => void;
  onCancel: () => void;
  refs: SkillDetail["files"];
  setRefs: React.Dispatch<React.SetStateAction<SkillDetail["files"]>>;
}) {
  const fields: Field[] = [text("name", "Name"), text("description", "Description"), text("body", "Body / instructions", "textarea"), text("enabled", "Enabled", "check")];
  return <><h2>{editor.id ? "Edit" : "Configure"} skill</h2><EntityForm initial={editor.data} fields={fields} busy={busy} onSave={onSave} onCancel={onCancel} extra={<>                      <section>
                        <h3>Reference files</h3>
                        {refs.map((f, i) => <div key={i} className="agent-reference">
                            <label>
                              File path
                              <input className={inputClass} value={f.path} onChange={e => setRefs(r => r.map((x, j) => j === i ? {
              ...x,
              path: e.target.value
            } : x))} />
                            </label>
                            <label>
                              {f.path || "File content"}
                              <textarea className={textareaClass} rows={4} value={f.content} onChange={e => setRefs(r => r.map((x, j) => j === i ? {
              ...x,
              content: e.target.value
            } : x))} />
                            </label>
                            <button type="button" className="btn btn-sm" onClick={() => setRefs(r => r.filter((_, j) => i !== j))}>
                              Remove file {f.path}
                            </button>
                          </div>)}
                        <button type="button" className="btn" onClick={() => setRefs(r => [...r, {
          path: "",
          content: ""
        }])}>
                          Add reference file
                        </button>
                        <p className="agent-muted">
                          Name and description form the skill frontmatter. Body
                          contains its Markdown instructions.
                        </p>
                      </section></>} /></>;
}
