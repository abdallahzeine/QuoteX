import type { Conversation, Connection, Run } from "../api";
import { selectClass, textareaClass } from "../../../components/ui/classes";
export default function Composer({
  conversation,
  connections,
  draft,
  busy,
  active,
  run,
  patch,
  onDraft,
  onSend,
  onStop
}: {
  conversation: Conversation | null;
  connections: Connection[];
  draft: string;
  busy: boolean;
  active: boolean;
  run: Run | null;
  patch: (patch: Record<string, unknown>) => Promise<unknown>;
  onDraft: (draft: string) => void;
  onSend: () => void;
  onStop: () => void;
}) {
  const chosen = connections.find(c => c.id === conversation?.connection);
  return <form className="agent-composer" onSubmit={e => {
    e.preventDefault();
    onSend();
  }}>
          <label>
            Message
            <textarea className={textareaClass} rows={3} value={draft} disabled={!conversation || busy} onChange={e => onDraft(e.target.value)} />
          </label>
          <div className="agent-composer-options">
            <label>
              Connection
              <select className={selectClass} disabled={busy || active || !conversation} value={conversation?.connection ?? ""} onChange={e => {
          const c = connections.find(c => c.enabled && (e.target.value === "__default" ? c.is_default : c.id === Number(e.target.value)));
          if (!c) return;
          void patch({
            connection: c.id,
            model: c.default_model
          });
        }}>
                <option value="" disabled>
                  {conversation?.connection ? "Connection unavailable" : "Connection removed"}
                </option>
                <option value="__default" disabled={!connections.some(c => c.enabled && c.is_default)}>
                  Workspace default
                </option>
                {connections.filter(c => c.enabled).map(c => <option key={c.id} value={c.id}>
                      {c.name}
                    </option>)}
              </select>
            </label>
            <label>
              Model
              <select className={selectClass} disabled={busy || active || !conversation} value={conversation?.model || chosen?.default_model || ""} onChange={e => void patch({
          model: e.target.value
        })}>
                {[...new Set([conversation?.model || chosen?.default_model || "", ...(chosen?.models_cache ?? []).map(m => m.id)])].map(m => <option key={m} value={m}>
                    {m || "Default model"}
                  </option>)}
              </select>
            </label>
            <label>
              Permission mode
              <select className={selectClass} disabled={busy || active || !conversation} value={conversation?.permission_mode ?? "auto"} onChange={e => void patch({
          permission_mode: e.target.value
        })}>
                {["ask", "auto", "full_auto"].map(m => <option key={m} value={m}>
                    {m.replaceAll("_", " ")}
                  </option>)}
              </select>
            </label>
            <label className="agent-check">
              <input type="checkbox" disabled={busy || active || !conversation} checked={conversation?.use_memory ?? true} onChange={e => void patch({
          use_memory: e.target.checked
        })} />
              Memory
            </label>
            <div className="agent-actions">
              {active && <button type="button" className="btn" disabled={busy || run?.cancel_requested} onClick={onStop}>
                  Stop
                </button>}
              <button className="btn btn-primary" disabled={busy || active || !draft.trim() || !conversation || !chosen?.enabled}>
                Send
              </button>
            </div>
          </div>
          {active && <p className="agent-muted mt-2">
              Settings are locked while a run is active.
            </p>}
        </form>;
}
