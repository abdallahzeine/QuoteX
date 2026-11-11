import { Link } from "react-router-dom";
import type { useConversationDiscovery } from "../state/useConversationDiscovery";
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
  return <aside className="agent-rail">
        <div className="agent-heading">
          <h1>Agent</h1>
          <Link to="/agent/settings/">Settings</Link>
        </div>
        <button className="btn btn-primary w-full" disabled={busy} onClick={onCreate}>
          New conversation
        </button>
        <label>
          Search conversations
          <input className="input w-full" value={search} onChange={e => {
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
        <div className="agent-actions">
          <button className="btn btn-sm" disabled={page === 1} onClick={() => setPage(p => p - 1)}>
            Previous
          </button>
          <button className="btn btn-sm" disabled={!more} onClick={() => setPage(p => p + 1)}>
            Next
          </button>
        </div>
      </aside>;
}
