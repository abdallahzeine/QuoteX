import { useRef, useState, type RefObject } from "react";
import { parseApiError } from "../../../shared/apiError";
export function useConversationAction(epoch: RefObject<number>, setError: (error: string) => void) {
  const lock = useRef(false);
  const [busy, setBusy] = useState(false);
  async function act(work: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    const current = epoch.current;
    setBusy(true);
    setError("");
    try {
      await work();
      return true;
    } catch (e) {
      if (current === epoch.current) setError(parseApiError(e, "Could not complete action").message);
      return false;
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return {
    busy,
    act
  };
}
