import { useEffect, useState } from "react";
import { agentApi as api, type Providers, type Skill, type SkillDetail } from "../../api";
import { useSettingsDomain } from "../../state/useSettingsDomain";
import DomainFeedback from "./DomainFeedback";
import { type Data, type Editor } from "./fields";
import SkillEditor from "./SkillEditor";
export default function SkillsTab({
  providers
}: {
  providers: Providers;
}) {
  const staff = providers.can_manage;
  const {
    notifySaved,
    busy,
    error,
    notice,
    setNotice,
    version,
    act,
    confirm,
    setConfirm,
    remove,
    reportError,
    retry
  } = useSettingsDomain();
  const [editor, setEditor] = useState<Editor<SkillDetail> | null>(null);
  const [skills, setRows] = useState<Skill[]>([]);
  const [refs, setRefs] = useState<SkillDetail["files"]>([]);
  useEffect(() => {
    let stale = false;
    api.listSkills().then(data => {
      if (!stale) {
        setRows(data);
      }
    }).catch(e => {
      if (!stale) reportError(e);
    });
    return () => {
      stale = true;
    };
  }, [version, reportError]);
  function edit(data: Data = {}, id?: number) {
    setNotice("");
    setEditor({
      data,
      id
    });
  }
  async function save(data: Data) {
    if (!editor) return;
    const e = editor;
    await act(async () => {
      await (e.id ? api.updateSkill(e.id, {
        ...data,
        files: refs
      }) : api.createSkill({
        ...data,
        files: refs
      }));
      setEditor(null);
      notifySaved();
    });
  }
  async function exportSkill(id: number, name: string) {
    await act(async () => {
      const blob = await api.exportSkill(id),
        url = URL.createObjectURL(blob),
        a = document.createElement("a");
      a.href = url;
      a.download = name + ".zip";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }, false);
  }
  return <><DomainFeedback {...{
      busy,
      error,
      notice,
      confirm,
      setConfirm,
      act,
      retry
    }} />
 {editor ? <SkillEditor editor={editor} busy={busy} onSave={data => void save(data)} onCancel={() => setEditor(null)} refs={refs} setRefs={setRefs} /> : <>
                  <div className="agent-heading">
                    <h2>Skills</h2>
                    {staff && <div className="agent-actions">
                        <button className="btn btn-primary" disabled={busy} onClick={() => {
            setRefs([]);
            edit({
              enabled: true,
              body: ""
            });
          }}>
                          Add skill
                        </button>
                        <label className="btn">
                          Import skill file
                          <input className="sr-only" disabled={busy} type="file" accept=".md,.zip" onChange={e => {
              const f = e.target.files?.[0];
              if (f) void act(async () => {
                await api.importSkill(f);
                setNotice("Skill imported");
              });
              e.target.value = "";
            }} />
                        </label>
                      </div>}
                  </div>
                  {!skills.length && <p>No skills are installed.</p>}
                  {skills.map(s => <section className="agent-row" key={`${s.source}-${s.name}`}>
                      <div>
                        <h3>{s.name}</h3>
                        <p>{s.description}</p>
                        <p className="agent-muted">
                          {s.source}
                          {s.overrides_builtin ? " · Overrides built-in" : ""} · {s.files.length} reference {s.files.length === 1 ? "file" : "files"}
                        </p>
                      </div>
                      <div className="agent-actions">
                        {staff && <label className="agent-check">
                            <input type="checkbox" aria-label={`Enabled ${s.name}`} checked={s.enabled} disabled={busy} onChange={e => {
              const enabled = e.target.checked;
              void act(async () => {
                if (s.skill_id) await api.updateSkill(s.skill_id, {
                  enabled
                });else await api.setBuiltinSkillEnabled(s.name, enabled);
              });
            }} />
                            Enabled
                          </label>}
                        {s.skill_id && <>
                            <button className="btn btn-sm" aria-label={`Export ${s.name}`} disabled={busy} onClick={() => void exportSkill(s.skill_id!, s.name)}>
                              Export
                            </button>
                            {staff && <>
                                <button className="btn btn-sm" aria-label={`Edit ${s.name}`} disabled={busy} onClick={() => void act(async () => {
                const d = await api.getSkill(s.skill_id!);
                setRefs(d.files);
                edit({
                  ...d
                }, d.id);
              }, false)}>
                                  Edit
                                </button>
                                <button className="btn btn-sm" aria-label={`Delete ${s.name}`} disabled={busy} onClick={() => remove("Delete skill?", () => api.deleteSkill(s.skill_id!))}>
                                  Delete
                                </button>
                              </>}
                          </>}
                      </div>
                    </section>)}
                </>}</>;
}
