import { useEffect, useRef, useState } from "react";
import type { ToolCall } from "../api";
import { inputClass } from "../../../components/ui/classes";
export default function ApprovalPrompt({
  call,
  busy,
  onDecide
}: {
  call: ToolCall;
  busy: boolean;
  onDecide: (decision: "approve" | "deny", remember: boolean, reason: string) => void;
}) {
  const [reason, setReason] = useState(""),
    [remember, setRemember] = useState(false);
  const ref = useRef<HTMLElement>(null);
  useEffect(() => {
    ref.current?.scrollIntoView?.({ block: "nearest" });
  }, []);
  return <section ref={ref} className="agent-approval" aria-labelledby={`approval-${call.id}`}>
      <h3 id={`approval-${call.id}`}>Approval required: {call.name}</h3>
      <p>{call.risk} action. Review the arguments before continuing.</p>
      <label>
        Reason (optional)
        <input className={inputClass} value={reason} onChange={e => setReason(e.target.value)} />
      </label>
      <label className="agent-check">
        <input type="checkbox" checked={remember} onChange={e => setRemember(e.target.checked)} />
        Always allow this tool in this conversation
      </label>
      <div className="agent-actions">
        <button disabled={busy} className="btn btn-primary" onClick={() => onDecide("approve", remember, reason)}>
          Approve
        </button>
        <button disabled={busy} className="btn" onClick={() => onDecide("deny", false, reason)}>
          Deny
        </button>
      </div>
    </section>;
}
