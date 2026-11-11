import { useEffect, useRef, useState, useCallback } from "react";
import { agentApi } from "../api";
import { initialRunState, runReducer } from "./runReducer";
import { parseApiError } from "../../../shared/apiError";
export function useRunStream(
  runId: number | null,
  options?: { after?: number },
) {
  const [state, setState] = useState(() => initialRunState(runId));
  const [error, setError] = useState<string | null>(null);
  const retryRef = useRef<() => void>(() => {});
  const after = options?.after ?? 0;
  useEffect(() => {
    let stopped = false,
      busy = false,
      cursor = after,
      failures = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const controller = new AbortController();
    queueMicrotask(() => { if (!stopped) { setState({ ...initialRunState(runId), cursor: after }); setError(null); } });
    async function poll() {
      if (stopped || busy || runId === null) return;
      clearTimeout(timer);
      busy = true;
      try {
        const batch = await agentApi.getRunEvents(runId, cursor, {
          signal: controller.signal,
        });
        if (stopped) return;
        cursor = Math.max(cursor, batch.next_seq);
        failures = 0;
        setError(null);
        setState((s) => runReducer(s, { type: "batch", runId, ...batch }));
        if (batch.has_more) timer = setTimeout(poll, 0);
        else if (
          ["queued", "running", "awaiting_approval"].includes(batch.status)
        )
          timer = setTimeout(
            poll,
            batch.status === "awaiting_approval" ? 1500 : 400,
          );
      } catch (e) {
        if (!stopped) {
          setError(parseApiError(e, "Could not load run updates").message);
          timer = setTimeout(poll, Math.min(30000, 1000 * 2 ** failures++));
        }
      } finally {
        busy = false;
      }
    }
    retryRef.current = () => {
      if (!busy) {
        clearTimeout(timer);
        void poll();
      }
    };
    void poll();
    return () => {
      stopped = true;
      clearTimeout(timer);
      controller.abort();
      retryRef.current = () => {};
    };
  }, [runId, after]);
  return {
    state: state.runId === runId ? state : initialRunState(runId),
    error,
    retry: useCallback(() => retryRef.current(), []),
  };
}
