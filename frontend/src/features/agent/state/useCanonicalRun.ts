import { useEffect, useRef, useCallback, type Dispatch, type SetStateAction, type RefObject } from "react";
import { agentApi, type Message, type Run } from "../api";
import type { RunState } from "./runReducer";
import { parseApiError } from "../../../shared/apiError";
type Options = {
  selected: number | null;
  run: Run | null;
  stream: RunState;
  messages: Message[];
  epoch: RefObject<number>;
  setMessages: Dispatch<SetStateAction<Message[]>>;
  setRun: Dispatch<SetStateAction<Run | null>>;
  setError: (error: string) => void;
};
export async function readHistory(cid: number, after = 0, signal?: AbortSignal) {
  const all: Message[] = [];
  for (;;) {
    const p = await agentApi.listMessages(cid, {
      after,
      limit: 200
    }, {
      signal
    });
    all.push(...p.results);
    if (!p.has_more) return all;
    if (p.next_seq <= after) throw new Error("History cursor did not advance");
    after = p.next_seq;
  }
}
// One queue per conversation/run. Boundaries coalesce; ordinary text never queues reads.
export function useCanonicalRun(o: Options) {
  const latest = useRef(o);
  useEffect(() => {
    latest.current = o;
  });
  const queue = useRef<ReturnType<typeof createQueue> | null>(null);
  const runId = o.run?.id;
  useEffect(() => {
    if (!o.selected || !runId) return;
    const current = latest.current;
    // Re-read the active assistant prefix: audit rows can change without a new seq.
    const assistant = current.messages.filter(m => m.role === "assistant").at(-1);
    const after = Math.max(0, (assistant?.seq ?? current.messages.at(-1)?.seq ?? 1) - 1);
    const q = createQueue(o.selected, runId, after, () => latest.current);
    queue.current = q;
    return () => {
      q.dispose();
      if (queue.current === q) queue.current = null;
    };
  }, [o.selected, runId]);
  useEffect(() => {
    if (o.stream.received) queue.current?.request();
  }, [o.stream.boundary, o.stream.status, o.stream.received]);
  return useCallback(async (work: () => Promise<Run>) => {
    const before = latest.current;
    const epoch = before.epoch.current;
    const q = queue.current;
    q?.pause();
    try {
      const result = await work();
      if (epoch !== before.epoch.current) return;
      q?.invalidate();
      before.setRun(result);
      return result;
    } finally {
      q?.resume();
    }
  }, []);
}
function createQueue(cid: number, runId: number, after: number, get: () => Options) {
  let disposed = false,
    busy = false,
    dirty = false,
    paused = false,
    revision = 0;
  let controller: AbortController | undefined;
  const epoch = get().epoch.current;
  const valid = (version: number) => !disposed && version === revision && epoch === get().epoch.current;
  async function drain() {
    if (disposed || busy || paused || !dirty) return;
    busy = true;
    dirty = false;
    const version = revision;
    controller = new AbortController();
    try {
      const [messages, run] = await Promise.all([readHistory(cid, after, controller.signal), agentApi.getRun(runId, {
        signal: controller.signal
      })]);
      if (valid(version)) {
        get().setMessages(old => [...old.filter(m => m.seq <= after), ...messages]);
        get().setRun(run);
      }
    } catch (e) {
      if (valid(version) && !controller.signal.aborted) get().setError(parseApiError(e, "Could not refresh recorded results").message);
    } finally {
      busy = false;
      if (dirty) void drain();
    }
  }
  return {
    request() {
      dirty = true;
      void drain();
    },
    invalidate() {
      revision++;
      controller?.abort();
    },
    pause() {
      paused = true;
      revision++;
      controller?.abort();
    },
    resume() {
      paused = false;
      dirty = true;
      void drain();
    },
    dispose() {
      disposed = true;
      controller?.abort();
    }
  };
}
