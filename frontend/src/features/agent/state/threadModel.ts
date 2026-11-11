import type { Message, Run, ToolCall } from "../api";
import type { RunState } from "./runReducer";
export function threadModel(messages: Message[], stream: RunState, run: Run | null) {
  const canonical = new Set(messages.map(m => m.seq));
  const display = [...messages.map(m => ({
    seq: m.seq,
    role: m.role,
    text: m.content.filter(b => b.type === "text").map(b => b.text ?? "").join(""),
    usage: m.usage
  })), ...stream.messages.filter(m => !canonical.has(m.seq)).map(m => ({
    ...m,
    role: "assistant"
  }))].sort((a, b) => a.seq - b.seq);
  const audit = new Map<number, ToolCall>();
  stream.toolCalls.forEach(t => audit.set(t.id, t));
  messages.forEach(m => m.tool_calls.forEach(t => audit.set(t.id, t)));
  run?.pending_approvals?.forEach(t => audit.set(t.id, t));
  const usage = display.filter(m => m.role === "assistant").reduce((u, m) => ({
    input: u.input + (m.usage?.input_tokens ?? 0),
    output: u.output + (m.usage?.output_tokens ?? 0)
  }), {
    input: 0,
    output: 0
  });
  return {
    display,
    audit,
    usage
  };
}
