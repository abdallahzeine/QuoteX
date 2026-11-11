import type { EventPage, ToolCall, Usage } from "../api";
export const initialRunState = (runId: number | null) => ({
  runId,
  cursor: 0,
  boundary: 0,
  received: false,
  status: "queued",
  messages: [] as { seq: number; text: string; usage?: Usage }[],
  toolCalls: [] as ToolCall[],
  error: null as string | null,
  compactedUptoSeq: null as number | null,
  currentSeq: null as number | null,
});
export type RunState = ReturnType<typeof initialRunState>;
export function runReducer(
  state: RunState,
  action:
    | { type: "reset"; runId: number | null }
    | ({ type: "batch"; runId: number } & EventPage),
): RunState {
  if (action.type === "reset") return initialRunState(action.runId);
  if (action.runId !== state.runId) return state;
  const s = {
    ...state,
    messages: state.messages.map((m) => ({ ...m })),
    toolCalls: state.toolCalls.map((t) => ({ ...t })),
    status: action.status,
    received: true,
  };
  for (const e of [...action.events].sort((a, b) => a.seq - b.seq)) {
    if (e.seq <= s.cursor) continue;
    s.cursor = e.seq;
    const p = e.payload;
    if (p?.v === 1 && (e.type === "message.end" || e.type.startsWith("tool.") || e.type === "context.compacted")) s.boundary = e.seq;
    if (p?.v !== 1) continue;
    if (
      e.type === "message.start" &&
      typeof p.seq === "number" &&
      p.role === "assistant"
    ) {
      s.error = null;
      s.currentSeq = p.seq;
      s.messages = s.messages.filter((m) => m.seq !== p.seq);
      s.messages.push({ seq: p.seq, text: "" });
    }
    if (e.type === "text.delta" && typeof p.text === "string") {
      const m = s.messages.find((m) => m.seq === s.currentSeq);
      if (m) m.text += p.text;
    }
    if (e.type === "message.end") {
      const m = s.messages.find((m) => m.seq === p.seq);
      if (m) m.usage = p.usage as Usage;
      s.currentSeq = null;
    }
    if (e.type.startsWith("tool.") && typeof p.tool_call_id === "number") {
      const prev = s.toolCalls.find((t) => t.id === p.tool_call_id);
      const call = {
        ...prev,
        ...p,
        id: p.tool_call_id,
        name: typeof p.name === "string" ? p.name : (prev?.name ?? "Tool"),
        status:
          e.type === "tool.approval_required"
            ? "pending_approval"
            : e.type === "tool.start"
              ? "running"
              : String(p.status ?? prev?.status ?? "running"),
      } as ToolCall;
      s.toolCalls = s.toolCalls.filter((t) => t.id !== call.id).concat(call);
    }
    if (e.type === "run.error" && typeof p.message === "string")
      s.error = p.message;
    if (e.type === "context.compacted" && typeof p.upto_seq === "number")
      s.compactedUptoSeq = p.upto_seq;
  }
  s.cursor = Math.max(s.cursor, action.next_seq);
  return s;
}
