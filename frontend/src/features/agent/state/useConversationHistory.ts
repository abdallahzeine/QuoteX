import { useEffect, useRef, useState } from "react";
import { agentApi, type Conversation, type Message, type Run } from "../api";
import { parseApiError } from "../../../shared/apiError";
import { readHistory } from "./useCanonicalRun";
export function useConversationHistory(selected: number | null, reload: number) {
  const [conversation, setConversation] = useState<Conversation | null>(null),
    [messages, setMessages] = useState<Message[]>([]),
    [run, setRun] = useState<Run | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  const epoch = useRef(0);
  useEffect(() => {
    const current = ++epoch.current;
    const controller = new AbortController();
    queueMicrotask(() => {
      if (!controller.signal.aborted) {
        setConversation(null);
        setRun(null);
        setMessages([]);
        setError("");
        setLoading(!!selected);
      }
    });
    if (!selected) return;
    Promise.all([agentApi.getConversation(selected), readHistory(selected, 0, controller.signal)]).then(([c, m]) => {
      if (!controller.signal.aborted && current === epoch.current) {
        setConversation(c);
        setRun(c.latest_run ?? null);
        setMessages(m);
      }
    }).catch(e => {
      if (!controller.signal.aborted) setError(parseApiError(e, "Could not load conversation").message);
    }).finally(() => {
      if (!controller.signal.aborted && current === epoch.current) setLoading(false);
    });
    return () => {
      controller.abort();
      epoch.current = current + 1;
    };
  }, [selected, reload]);
  return {
    conversation,
    setConversation,
    messages,
    setMessages,
    run,
    setRun,
    error,
    setError,
    loading,
    setLoading,
    epoch
  };
}
