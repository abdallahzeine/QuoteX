import { useEffect, useRef, type ReactNode, type RefObject } from 'react'

type ModalProps = {
  open: boolean
  /** Called when the user dismisses the dialog (Escape or backdrop). */
  onClose: () => void
  /** A save is running: the dialog must not be dismissed. */
  busy?: boolean
  labelledBy: string
  /** The control that gets the keyboard on opening; the first one if left out. */
  initialFocus?: RefObject<HTMLElement | null>
  className?: string
  children: ReactNode
}

/** A native modal dialog: the browser traps Tab, closes on Escape and gives
 *  focus back to the control that opened it. */
export function Modal({
  open,
  onClose,
  busy = false,
  labelledBy,
  initialFocus,
  className = 'backdrop-blur-sm',
  children,
}: ModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)

  useEffect(() => {
    const el = dialogRef.current
    if (!el) return
    if (open) {
      if (!el.open) {
        el.showModal()
        initialFocus?.current?.focus()
      }
    } else if (el.open) {
      el.close()
    }
  }, [open, initialFocus])

  return (
    <dialog
      ref={dialogRef}
      className={`modal ${className}`}
      aria-labelledby={labelledBy}
      aria-modal="true"
      // Preventing only `cancel` is not enough: browsers let a second Escape
      // through, so the key itself is stopped while busy.
      onKeyDown={(e) => {
        if (busy && e.key === 'Escape') e.preventDefault()
      }}
      onCancel={(e) => {
        if (busy) e.preventDefault()
      }}
      onClose={() => {
        if (open) onClose()
      }}
    >
      {children}
      <form method="dialog" className="modal-backdrop">
        {/* Clicked, never tabbed to: it is invisible. */}
        <button type="submit" tabIndex={-1} disabled={busy} aria-label="Close dialog">
          close
        </button>
      </form>
    </dialog>
  )
}
