import { useEffect, useRef, type ReactNode } from 'react'
import { btnDanger, btnSecondary } from './classes'
import { useToast } from './ToastProvider'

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
  const dialogRef = useRef<HTMLDialogElement>(null)
  const toast = useToast()

  useEffect(() => {
    if (!error) return
    toast.error(error, { dedupe: false })
  }, [error, toast])

  useEffect(() => {
    const el = dialogRef.current
    if (!el) return
    if (open) {
      if (!el.open) el.showModal()
    } else if (el.open) {
      el.close()
    }
  }, [open])

  function requestClose() {
    dialogRef.current?.close()
  }

  return (
    <dialog
      ref={dialogRef}
      className="modal backdrop-blur-sm"
      aria-labelledby="confirm-dialog-title"
      aria-modal="true"
      onCancel={(e) => {
        if (busy) e.preventDefault()
      }}
      onClose={() => {
        if (open) onCancel()
      }}
    >
      <div className="modal-box max-h-[min(90dvh,100%)] overflow-y-auto bg-quotex-surface border border-quotex-border shadow-2xl rounded-xl">
        <div className="text-center space-y-4">
          <h3 id="confirm-dialog-title" className="text-xl font-bold text-quotex-text">
            {title}
          </h3>
          <div className="text-quotex-text-muted">{children}</div>
          <div className="modal-action justify-center">
            <button
              type="button"
              disabled={busy}
              onClick={requestClose}
              className={btnSecondary}
            >
              {cancelLabel}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={onConfirm}
              className={btnDanger}
            >
              {busy ? (
                <span className="loading loading-spinner loading-sm" aria-hidden />
              ) : (
                confirmLabel
              )}
            </button>
          </div>
        </div>
      </div>
      <form method="dialog" className="modal-backdrop">
        <button type="submit" disabled={busy} aria-label="Close dialog">
          close
        </button>
      </form>
    </dialog>
  )
}
