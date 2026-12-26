import type { ThreadMessageLike } from "@assistant-ui/react";
import type { ToolCall } from "../api";
import type { threadModel } from "./threadModel";

type DisplayMessage = ReturnType<typeof threadModel>["display"][number];

// One recorded user message or model step, with that step's audited tool calls.
// assistant-ui's external message converter joins assistant steps into a visible reply.
export type ThreadEntry = {
  seq: number;
  role: "user" | "assistant";
  text: string;
  calls: ToolCall[];
};

// A call in one of these states has no recorded result yet; every other state is final.
const OPEN_STATUSES = ["pending_approval", "approved", "running", "queued"];
// Final states that did not do what the model asked for.
const FAILED_STATUSES = ["failed", "denied", "cancelled"];

// Attaches every audited tool call to the assistant message it belongs to (message_seq).
// Live stream events carry no message_seq, so they join the latest assistant message.
export function toThreadEntries(display: DisplayMessage[], audit: Map<number, ToolCall>): ThreadEntry[] {
  const entries: ThreadEntry[] = display.map(m => ({
    seq: m.seq,
    role: m.role === "assistant" ? "assistant" : "user",
    text: m.text,
    calls: []
  }));
  const calls = [...audit.values()].sort((a, b) => a.id - b.id);
  for (const call of calls) {
    let target = call.message_seq === undefined
      ? entries.findLast(e => e.role === "assistant")
      : entries.find(e => e.role === "assistant" && e.seq === call.message_seq);
    if (!target) {
      target = { seq: call.message_seq ?? (entries.at(-1)?.seq ?? 0) + 1, role: "assistant", text: "", calls: [] };
      entries.push(target);
      entries.sort((a, b) => a.seq - b.seq);
    }
    target.calls.push(call);
  }
  return entries.filter(e => e.text || e.calls.length);
}

// How a run that is over left its unfinished tool calls: stopped by the user, or ended by an error.
export type RunEnd = "cancelled" | "error";
export const runEnd = (status: string | undefined): RunEnd | undefined =>
  status === "cancelled" ? "cancelled" : status === "failed" || status === "interrupted" ? "error" : undefined;

// A message whose call waits for the user is "requires-action": assistant-ui then opens that call's row
// (and its group) so the approval controls are in view. Otherwise only the run's last message is running.
// Calls left open by a run that has ended show as cancelled or failed instead of waiting forever.
function messageStatus(entry: ThreadEntry, running: boolean, ended: RunEnd | undefined): ThreadMessageLike["status"] {
  if (running) {
    return entry.calls.some(call => call.status === "pending_approval") ? { type: "requires-action", reason: "tool-calls" } : { type: "running" };
  }
  if (ended && entry.calls.some(call => OPEN_STATUSES.includes(call.status))) return { type: "incomplete", reason: ended };
  return { type: "complete", reason: "unknown" };
}

const isObject = (value: unknown): value is Record<string, never> => typeof value === "object" && value !== null && !Array.isArray(value);

// `running` marks the assistant message that the active run is still producing.
export function toThreadMessageLike(entry: ThreadEntry, running: boolean, ended?: RunEnd): ThreadMessageLike {
  if (entry.role === "user") return {
    id: `message-${entry.seq}`,
    role: "user",
    content: [{ type: "text", text: entry.text }]
  };
  return {
    id: `message-${entry.seq}`,
    role: "assistant",
    status: messageStatus(entry, running, ended),
    content: [
      ...(entry.text ? [{ type: "text" as const, text: entry.text }] : []),
      ...entry.calls.map(call => ({
        type: "tool-call" as const,
        toolCallId: String(call.id),
        toolName: call.name,
        args: isObject(call.arguments) ? call.arguments : {},
        isError: FAILED_STATUSES.includes(call.status) || undefined,
        ...(OPEN_STATUSES.includes(call.status) ? {} : { result: call.result ?? "" })
      }))
    ]
  };
}
