import { useEffect, useState } from "react";
import { agentApi as api, type Providers, type Connection } from "../../api";
import { useSettingsDomain } from "../../state/useSettingsDomain";
import DomainFeedback from "./DomainFeedback";
import { type Data, type Editor } from "./fields";
import ConnectionForm from "./ConnectionForm";
export default function ConnectionsTab({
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
  const [editor, setEditor] = useState<Editor<Connection> | null>(null);
  const [connections, setRows] = useState<Connection[]>([]);
  useEffect(() => {
    let stale = false;
    api.listConnections().then(data => {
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
      await (e.id ? api.updateConnection(e.id, data) : api.createConnection(data));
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
 {editor ? <ConnectionForm editor={editor} busy={busy} providers={providers} staff={staff} onSave={data => void save(data)} onCancel={() => setEditor(null)} setEditor={setEditor} /> : <>
                  <div className="agent-heading">
                    <h2>Connections</h2>
                    {staff && <button className="btn btn-primary" disabled={busy} onClick={() => edit({
          name: providers.presets[0]?.name ?? "",
          provider: providers.presets[0]?.kind ?? providers.kinds[0],
          base_url: providers.presets[0]?.base_url ?? providers.default_base_url,
          default_model: "",
          params: {},
          enabled: true,
          is_default: false
        })}>
                        Add connection
                      </button>}
                  </div>
                  {!connections.length && <p>
                      No connections yet.{" "}
                      {staff ? "Add a compatible model endpoint." : "Ask an administrator to add one."}
                    </p>}
                  {connections.map(c => <section className="agent-row" key={c.id}>
                      <div>
                        <h3>
                          {c.name}
                          {c.is_default ? " · Default" : ""}
                        </h3>
                        <p>
                          {providers.kind_labels?.[c.provider] ?? c.provider} ·{" "}
                          {c.default_model || "First listed model"} ·{" "}
                          {c.enabled ? "Enabled" : "Disabled"}
                        </p>
                        <p className="agent-muted">{c.base_url}</p>
                        <p className="agent-muted">
                          {c.has_api_key ? "Key saved " + c.api_key_hint : "No API key"}
                          {c.last_check_message ? " · " + c.last_check_message : ""}
                        </p>
                        {c.models_cache.length > 0 && <p className="agent-muted">
                            {c.models_cache.length} {c.models_cache.length === 1 ? "model" : "models"} available
                          </p>}
                      </div>
                      {staff && <div className="agent-actions">
                          <button className="btn btn-sm" aria-label={`Edit ${c.name}`} disabled={busy} onClick={() => edit({
            ...c
          }, c.id)}>
                            Edit
                          </button>
                          <button className="btn btn-sm" aria-label={`Test connection ${c.name}`} disabled={busy} onClick={() => void act(async () => {
            const r = await api.testConnection(c.id);
            setNotice(r.message + (r.supports_tools === false ? " · Tool calling unavailable" : ""));
          })}>
                            Test connection
                          </button>
                          <button className="btn btn-sm" disabled={busy} onClick={() => void act(async () => {
            const r = await api.refreshModels(c.id);
            setRows(cs => cs.map(x => x.id === c.id ? {
              ...x,
              models_cache: r
            } : x));
            setNotice(`Refreshed ${r.length} ${r.length === 1 ? "model" : "models"}`);
          }, false)}>
                            Refresh models
                          </button>
                          <button className="btn btn-sm" aria-label={`Delete ${c.name}`} disabled={busy} onClick={() => remove("Delete connection?", () => api.deleteConnection(c.id))}>
                            Delete
                          </button>
                        </div>}
                    </section>)}
                </>}</>;
}
