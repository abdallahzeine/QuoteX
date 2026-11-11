import { useContext } from "react";
import type { ToolCall } from "../api";
import { safeUrl } from "../safeUrl";
import { AgentThreadContext, useAgentToolCall } from "./agentThreadContext";
import ApprovalPrompt from "./ApprovalPrompt";

// QuoteX's own details for one audited tool call: where it came from and how risky it is,
// the recorded summary, the error, links to the records it touched and, while the run waits,
// the approval controls. The stock ToolFallback renders this inside its expanded body.
export function ToolCallDetails({
  call,
  awaitingDecision = false,
  busy = false,
  onDecide = () => {}
}: {
  call: ToolCall;
  awaitingDecision?: boolean;
  busy?: boolean;
  onDecide?: (id: number, decision: "approve" | "deny", remember: boolean, reason: string) => void;
}) {
  const external = call.source === "web" || call.source?.startsWith("mcp:");
  const summary = call.result_summary || call.summary;
  return <div className="text-muted-foreground flex flex-col gap-2 text-xs" data-tool-call-id={call.id}>
      <p>
        Source: {call.source} · Risk: {call.risk}{" "}
        {external && <strong className="text-foreground">EXTERNAL</strong>}
      </p>
      {summary ? <p className="text-foreground">{summary}</p> : null}
      {call.error && <p role="alert" className="text-destructive">{call.error}</p>}
      {!!call.refs?.length && <p className="flex flex-wrap gap-x-3">
          {call.refs.map((r, i) => safeUrl(r.url) ? <a key={i} className="text-primary underline underline-offset-2" href={safeUrl(r.url)} {...(/^https?:/i.test(r.url) ? { target: "_blank", rel: "noopener noreferrer" } : {})}>
                {r.label}
              </a> : <span key={i}>{r.label}</span>)}
        </p>}
      {awaitingDecision && <ApprovalPrompt call={call} busy={busy} onDecide={(decision, remember, reason) => onDecide(call.id, decision, remember, reason)} />}
    </div>;
}

// The details of the audited call behind a tool-call part of the thread.
export function AgentToolDetails({ toolCallId }: { toolCallId: string }) {
  const { busy, onDecide } = useContext(AgentThreadContext);
  const found = useAgentToolCall(toolCallId);
  if (!found) return null;
  return <ToolCallDetails call={found.call} awaitingDecision={found.awaitingDecision} busy={busy} onDecide={onDecide} />;
}
