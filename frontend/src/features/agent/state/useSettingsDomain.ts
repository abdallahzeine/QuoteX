import { useCallback, useRef, useState } from "react";
import { parseApiError } from "../../../shared/apiError";
import { useToast } from "../../../components/ui/ToastProvider";
export type Confirmation = {
  title: string;
  work: () => Promise<unknown>;
};
export function useSettingsDomain() {
  const lock = useRef(false),
    toast = useToast();
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [version, setVersion] = useState(0);
  const [confirm, setConfirm] = useState<Confirmation | null>(null);
  const reportError = useCallback((e: unknown) => setError(parseApiError(e, "Could not save changes").message), []);
  const retry = () => {
    setError("");
    setVersion(v => v + 1);
  };
  async function act(work: () => Promise<unknown>, refresh = true) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await work();
      if (refresh) setVersion(v => v + 1);
    } catch (e) {
      reportError(e);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  return {
    notifySaved: () => toast.success("Changes saved"),
    busy,
    error,
    notice,
    setNotice,
    version,
    act,
    confirm,
    setConfirm,
    reportError,
    retry,
    remove: (title: string, work: () => Promise<unknown>) => setConfirm({
      title,
      work
    })
  };
}
