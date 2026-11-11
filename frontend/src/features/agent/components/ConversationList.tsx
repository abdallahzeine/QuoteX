import { useState } from "react";
import { Link } from "react-router-dom";
import type { useConversationDiscovery } from "../state/useConversationDiscovery";
import { inputClass } from "../../../components/ui/classes";
export default function ConversationList({
  discovery,
  selected,
  busy,
  loading,
  onCreate
}: {
  discovery: ReturnType<typeof useConversationDiscovery>;
  selected: number | null;
  busy: boolean;
  loading: boolean;
  onCreate: () => void;
}) {
  const {
    conversations,
    search,
    setSearch,
    archived,
    setArchived,
    page,
    setPage,
    more
  } = discovery;
  const [toggled, setToggled] = useState<{
    for: number | null;
    open: boolean;
  } | null>(null);
  const open = toggled && toggled.for === selected ? toggled.open : selected === null;
  return <aside className="agent-rail">
        <div className="agent-heading">
          <h1>Agent</h1>
          <Link to="/agent/settings/">Settings</Link>
        </div>
        <button className="btn btn-primary w-full" disabled={busy} onClick={onCreate}>
          New conversation
        </button>
        <button type="button" className="agent-rail-toggle" aria-expanded={open} aria-controls="agent-rail-list" onClick={() => setToggled({ for: selected, open: !open })}>
          Conversations
        </button>
        <div id="agent-rail-list" className="agent-rail-list" data-open={open}>
        <label>
          Search conversations
          <input className={inputClass} value={search} onChange={e => {
        setSearch(e.target.value);
        setPage(1);
      }} />
        </label>
        <label className="agent-check">
          <input type="checkbox" checked={archived} onChange={e => {
        setArchived(e.target.checked);
        setPage(1);
      }} />
          Archived conversations
        </label>
        <nav aria-label="Conversations">
          {conversations.map(c => <Link key={c.id} className={selected === c.id ? "selected" : ""} to={`/agent/c/${c.id}/`} onClick={e => {
        if (busy) e.preventDefault();
      }}>
              {c.title || "Untitled conversation"}
            </Link>)}
        </nav>
        {!conversations.length && !loading && <p className="agent-muted">
            Start a conversation to ask about your workspace.
          </p>}
        {(page > 1 || more) && <div className="agent-actions">
          <button className="btn btn-sm" disabled={page === 1} onClick={() => setPage(p => p - 1)}>
            Previous
          </button>
          <button className="btn btn-sm" disabled={!more} onClick={() => setPage(p => p + 1)}>
            Next
          </button>
        </div>}
        </div>
      </aside>;
}
