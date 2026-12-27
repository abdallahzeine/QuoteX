import type { ReactNode } from 'react'
import { btnDanger, btnSecondary } from './classes'
import { Modal } from './Modal'

type ConfirmDialogProps = {
  open: boolean
  title: string
  children: ReactNode
  confirmLabel?: string
  cancelLabel?: string
  busy?: boolean
  error?: string | null
  onConfirm: () => void
  onCancel: () => void
}

export function ConfirmDialog({
  open,
  title,
  children,
  confirmLabel = 'Delete',
  cancelLabel = 'Cancel',
  busy = false,
  error,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  return (
    <Modal open={open} onClose={onCancel} busy={busy} labelledBy="confirm-dialog-title">
      <div className="modal-box max-h-[min(90dvh,100%)] overflow-y-auto bg-quotex-surface border border-quotex-border shadow-2xl rounded-xl">
        <div className="text-center space-y-4">
          <h3 id="confirm-dialog-title" className="text-xl font-bold text-quotex-text">
            {title}
          </h3>
          <div className="text-quotex-text-muted">{children}</div>
          {error ? (
            <p role="alert" className="text-sm text-quotex-error break-words">
              {error}
            </p>
          ) : null}
          <div className="modal-action justify-center">
            <button type="button" disabled={busy} onClick={onCancel} className={btnSecondary}>
              {cancelLabel}
            </button>
            <button type="button" disabled={busy} onClick={onConfirm} className={btnDanger}>
              {busy ? (
                <span className="loading loading-spinner loading-sm" aria-hidden />
              ) : (
                confirmLabel
              )}
            </button>
          </div>
        </div>
      </div>
    </Modal>
  )
}
