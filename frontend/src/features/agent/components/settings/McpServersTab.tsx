import { useEffect, useState } from "react";
import { agentApi as api, type Providers, type Server } from "../../api";
import { useSettingsDomain } from "../../state/useSettingsDomain";
import DomainFeedback from "./DomainFeedback";
import { type Data, type Editor } from "./fields";
import McpServerForm from "./McpServerForm";
export default function McpServersTab({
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
  const [editor, setEditor] = useState<Editor<Server> | null>(null);
  const [servers, setRows] = useState<Server[]>([]);
  useEffect(() => {
    let stale = false;
    api.listMcpServers().then(data => {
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
      await (e.id ? api.updateMcpServer(e.id, data) : api.createMcpServer(data));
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
 {editor ? <McpServerForm editor={editor} busy={busy} onSave={data => void save(data)} onCancel={() => setEditor(null)} /> : <>
                  <div className="agent-heading">
                    <h2>MCP servers</h2>
                    {staff && <button className="btn btn-primary" onClick={() => edit({
          transport: "stdio",
          approval: "ask",
          args: [],
          disabled_tools: [],
          timeout_s: 30,
          enabled: true
        })}>
                        Add server
                      </button>}
                  </div>
                  {!servers.length && <p>
                      Add an MCP server to make its tools available to the
                      agent.
                    </p>}
                  {servers.map(s => <section className="agent-row" key={s.id}>
                      <div>
                        <h3>{s.name}</h3>
                        <p>
                          {s.transport} · {s.status} · {s.tools_cache.length}{" "}
                          {s.tools_cache.length === 1 ? "tool" : "tools"}
                        </p>
                        <p className="agent-muted">
                          {s.last_error || s.url || s.command}
                        </p>
                      </div>
                      {staff && <div className="agent-actions">
                          <button className="btn btn-sm" aria-label={`Edit ${s.name}`} disabled={busy} onClick={() => edit({
            ...s
          }, s.id)}>
                            Edit
                          </button>
                          <button className="btn btn-sm" aria-label={`Test server ${s.name}`} disabled={busy} onClick={() => void act(async () => {
            const r = await api.testMcpServer(s.id);
            setNotice(`${r.ok ? `${r.tool_count} ${r.tool_count === 1 ? "tool" : "tools"} discovered` : "Server test failed"}${r.error ? " · " + r.error : ""}`);
          })}>
                            Test
                          </button>
                          <button className="btn btn-sm" aria-label={`Delete ${s.name}`} disabled={busy} onClick={() => remove("Delete MCP server?", () => api.deleteMcpServer(s.id))}>
                            Delete
                          </button>
                        </div>}
                    </section>)}
                </>}</>;
}
