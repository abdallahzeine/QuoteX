import MemoryFilters from "./MemoryFilters";
import { useEffect, useState } from "react";
import { agentApi as api, type Providers, type Memory } from "../../api";
import { useSettingsDomain } from "../../state/useSettingsDomain";
import DomainFeedback from "./DomainFeedback";
import { type Data, type Editor } from "./fields";
import MemoryForm from "./MemoryForm";
export default function MemoryTable({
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
  const [editor, setEditor] = useState<Editor<Memory> | null>(null);
  const [memory, setRows] = useState<Memory[]>([]);
  const [search, setSearch] = useState(""),
    [scope, setScope] = useState(""),
    [kind, setKind] = useState(""),
    [source, setSource] = useState(""),
    [page, setPage] = useState(1),
    [hasNext, setHasNext] = useState(false);
  useEffect(() => {
    let stale = false;
    api.listMemory({
      ...(search ? {
        search
      } : {}),
      ...(scope ? {
        scope
      } : {}),
      ...(kind ? {
        kind
      } : {}),
      ...(source ? {
        source
      } : {}),
      page
    }).then(p => {
      if (!stale) {
        setRows(p.results);
        setHasNext(p.has_next);
      }
    }).catch(e => {
      if (!stale) reportError(e);
    });
    return () => {
      stale = true;
    };
  }, [search, scope, kind, source, page, version, reportError]);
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
      if (e.id) delete data.scope;
      await (e.id ? api.updateMemory(e.id, data) : api.createMemory(data));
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
 {editor ? <MemoryForm editor={editor} busy={busy} staff={staff} onSave={data => void save(data)} onCancel={() => setEditor(null)} /> : <>
                  <div className="agent-heading">
                    <h2>Memory</h2>
                    <div className="agent-actions">
                      <button className="btn btn-primary" disabled={busy} onClick={() => edit({
            scope: "user",
            kind: "fact",
            enabled: true,
            pinned: false
          })}>
                        Add memory
                      </button>
                      <button className="btn" disabled={busy} onClick={() => remove("Clear my memory?", () => api.clearOwnMemory())}>
                        Clear my memory
                      </button>
                    </div>
                  </div>
<MemoryFilters {...{
        search,
        setSearch,
        scope,
        setScope,
        kind,
        setKind,
        source,
        setSource,
        setPage
      }} />
                  {!memory.length && <p>
                      No matching memory. Add a fact or preference to reuse in
                      conversations.
                    </p>}
                  {memory.map(m => <section className="agent-row" key={m.id}>
                      <div>
                        <h3>{m.title}</h3>
                        <p className="whitespace-pre-wrap">{m.content}</p>
                        <p className="agent-muted">
                          Scope: {m.scope} · Kind: {m.kind} · Source: {m.source}
                        </p>
                      </div>
                      {(staff || m.scope === "user") && <div className="agent-actions">
                          <label className="agent-check">
                            <input type="checkbox" aria-label={`Pinned ${m.title}`} checked={m.pinned} disabled={busy} onChange={e => {
              const pinned = e.target.checked;
              void act(() => api.updateMemory(m.id, {
                pinned
              }));
            }} />
                            Pinned
                          </label>
                          <label className="agent-check">
                            <input type="checkbox" aria-label={`Enabled ${m.title}`} checked={m.enabled} disabled={busy} onChange={e => {
              const enabled = e.target.checked;
              void act(() => api.updateMemory(m.id, {
                enabled
              }));
            }} />
                            Enabled
                          </label>
                          <button className="btn btn-sm" aria-label={`Edit ${m.title}`} disabled={busy} onClick={() => edit({
            ...m
          }, m.id)}>
                            Edit
                          </button>
                          <button className="btn btn-sm" aria-label={`Delete ${m.title}`} disabled={busy} onClick={() => remove("Delete memory?", () => api.deleteMemory(m.id))}>
                            Delete
                          </button>
                        </div>}
                    </section>)}
                  {(page > 1 || hasNext) && <div className="agent-actions">
                    <button className="btn btn-sm" disabled={page === 1} onClick={() => setPage(p => p - 1)}>
                      Previous
                    </button>
                    <span className="agent-muted">Page {page}</span>
                    <button className="btn btn-sm" disabled={!hasNext} onClick={() => setPage(p => p + 1)}>
                      Next
                    </button>
                  </div>}
                </>}</>;
}
