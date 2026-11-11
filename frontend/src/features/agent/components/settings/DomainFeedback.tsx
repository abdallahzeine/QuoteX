import { ConfirmDialog } from "../../../../components/ui/ConfirmDialog";
import type { useSettingsDomain } from "../../state/useSettingsDomain";
type Props = Pick<ReturnType<typeof useSettingsDomain>, "busy" | "error" | "notice" | "confirm" | "setConfirm" | "act" | "retry">;
export default function DomainFeedback({
  busy,
  error,
  notice,
  confirm,
  setConfirm,
  act,
  retry
}: Props) {
  return <>{error && <div className="agent-error" role="alert">{error}<button className="btn btn-sm" onClick={retry}>Retry</button></div>}
 {notice && <div className="agent-notice" role="status">{notice}</div>}
 <ConfirmDialog open={!!confirm} error={confirm ? error : null} title={confirm?.title ?? "Confirm deletion"} confirmLabel={confirm?.title.startsWith("Clear") ? "Clear" : "Delete"} busy={busy} onCancel={() => setConfirm(null)} onConfirm={() => void act(async () => {
      await confirm?.work();
      setConfirm(null);
    })}>This action permanently removes the selected data.</ConfirmDialog></>;
}
