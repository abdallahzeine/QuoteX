import type { Run } from "../api";
import type { RunState } from "../state/runReducer";
import type { threadModel } from "../state/threadModel";
import MarkdownView from "./MarkdownView";
import ToolCallCard from "./ToolCallCard";
import ApprovalPrompt from "./ApprovalPrompt";
export default function MessageThread({
  display,
  audit,
  loading,
  error,
  busy,
  run,
  stream,
  onDecide,
  onResume
}: ReturnType<typeof threadModel> & {
  loading: boolean;
  error: string;
  busy: boolean;
  run: Run | null;
  stream: RunState;
  onDecide: (id: number, decision: "approve" | "deny", remember: boolean, reason: string) => void;
  onResume: () => void;
}) {
  const status = run?.status;
  return <div className="agent-thread" aria-label="Messages">
          {!loading && !error && !display.length && <div className="agent-empty">
              <h3>What would you like to work on?</h3>
              <p>
                Ask about quotes, customers or products. Actions that need your
                approval appear here.
              </p>
            </div>}
          {display.filter(m => m.text).map(m => <article key={m.seq} className={`agent-message ${m.role}`}>
                <h3>{m.role === "assistant" ? "Agent" : "You"}</h3>
                {m.role === "assistant" ? <MarkdownView content={m.text} /> : <p className="whitespace-pre-wrap">{m.text}</p>}
              </article>)}
          {[...audit.values()].map(call => <div key={call.id}>
              <ToolCallCard call={call} />
              {status === "awaiting_approval" && call.status === "pending_approval" && run?.pending_approvals?.some(p => p.id === call.id) && <ApprovalPrompt call={call} busy={busy} onDecide={(decision, remember, reason) => onDecide(call.id, decision, remember, reason)} />}
            </div>)}
          {run?.error && <p role="alert" className="agent-error">{run.error}</p>}
          {stream.error && stream.error !== run?.error && <p role="alert" className="agent-error">{stream.error}</p>}
          {["failed", "interrupted"].includes(status ?? "") && <button className="btn" disabled={busy} onClick={onResume}>
              Resume
            </button>}
        </div>;
}
