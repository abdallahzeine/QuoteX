import { createContext, useContext } from "react";
import type { ToolCall } from "../api";

// What the tool rows inside the assistant-ui thread need from the page: the audited calls,
// which of them wait for a decision, and how to decide. Approvals stay on QuoteX's own
// approvals API instead of assistant-ui tool results.
export type AgentThreadValue = {
  calls: ReadonlyMap<number, ToolCall>;
  pendingIds: ReadonlySet<number>;
  busy: boolean;
  onDecide: (id: number, decision: "approve" | "deny", remember: boolean, reason: string) => void;
};

export const AgentThreadContext = createContext<AgentThreadValue>({
  calls: new Map(),
  pendingIds: new Set(),
  busy: false,
  onDecide: () => {}
});

// The audited call behind a tool-call part, and whether it is waiting for the user to approve or deny it.
export function useAgentToolCall(toolCallId: string) {
  const { calls, pendingIds } = useContext(AgentThreadContext);
  const call = calls.get(Number(toolCallId));
  return call ? { call, awaitingDecision: call.status === "pending_approval" && pendingIds.has(call.id) } : undefined;
}
