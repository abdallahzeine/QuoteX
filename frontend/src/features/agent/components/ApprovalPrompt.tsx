import { useEffect, useRef, useState } from "react";
import type { ToolCall } from "../api";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { Input } from "./ui/input";

// The decision controls for a tool call that waits for the user, rendered inside that tool's body.
// Decisions go to QuoteX's approvals API through `onDecide`; they are not assistant-ui tool results.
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
  return <section ref={ref} className="bg-muted/30 flex flex-col gap-2.5 rounded-lg border p-3" aria-labelledby={`approval-${call.id}`}>
      <h3 id={`approval-${call.id}`} className="text-sm font-medium">Approval required: {call.name}</h3>
      <p className="text-muted-foreground text-xs">Risk: {call.risk}. Review the arguments before continuing.</p>
      <Input aria-label="Reason (optional)" placeholder="Reason (optional)" value={reason} onChange={e => setReason(e.target.value)} />
      <label className="flex items-center gap-2 text-xs">
        <Checkbox checked={remember} onCheckedChange={checked => setRemember(checked === true)} />
        Always allow this tool in this conversation
      </label>
      <div className="flex gap-2">
        <Button size="sm" disabled={busy} onClick={() => onDecide("approve", remember, reason)}>
          Approve
        </Button>
        <Button size="sm" variant="outline" disabled={busy} onClick={() => onDecide("deny", false, reason)}>
          Deny
        </Button>
      </div>
    </section>;
}
