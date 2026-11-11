import { useEffect, useState } from "react";
import { agentApi as api, type Providers, type Settings, type Tool } from "../../api";
import { useSettingsDomain } from "../../state/useSettingsDomain";
import DomainFeedback from "./DomainFeedback";
import { type Data, type Editor } from "./fields";
import WorkspaceForm from "./WorkspaceForm";
import { selectClass } from "../../../../components/ui/classes";
export default function ToolPolicyTable({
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
    reportError,
    retry
  } = useSettingsDomain();
  const [editor, setEditor] = useState<Editor<Settings> | null>(null);
  const [tools, setRows] = useState<Tool[]>([]);
  const [settings, setSettings] = useState<Settings | null>(null);
  useEffect(() => {
    let stale = false;
    Promise.all([api.listTools(), api.getSettings()]).then(data => {
      if (!stale) {
        setRows(data[0]);
        setSettings(data[1]);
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
    await act(async () => {
      await api.updateSettings(data);
      setEditor(null);
      notifySaved();
    });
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
 {editor ? <WorkspaceForm editor={editor} busy={busy} onSave={data => void save(data)} onCancel={() => setEditor(null)} settings={settings} /> : <>
                  <div className="agent-heading">
                    <h2>Tools and permissions</h2>
                    {staff && <button className="btn" onClick={() => edit({
          ...settings
        })}>
                        Edit workspace settings
                      </button>}
                  </div>
                  <p className="agent-muted">
                    Allow runs automatically, request approval, or deny
                    individual tools.
                  </p>
                  {tools.map(t => <div className="agent-row" key={t.name}>
                      <div>
                        <h3>{t.name}</h3>
                        <p>{t.description}</p>
                        <p className="agent-muted">
                          {t.source} / {t.risk} /{" "}
                          {t.available ? "Available" : t.reason || "Unavailable"}
                        </p>
                      </div>
                      {staff ? <label>
                          Policy for {t.name}
                          <select className={selectClass} disabled={busy} value={t.policy ?? ""} onChange={e => {
            const rule = e.target.value;
            void act(async () => {
              await api.setToolPolicies([{
                tool_name: t.name,
                rule
              }]);
              setRows(await api.listTools());
            }, false);
          }}>
                            <option value="" disabled>Mode default</option>
                            {["allow", "ask", "deny"].map(r => <option key={r}>{r}</option>)}
                          </select>
                        </label> : <p>{t.policy ?? "Mode default"}</p>}
                    </div>)}
                  {!tools.length && <p>No tools are available.</p>}
                </>}</>;
}
