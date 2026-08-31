import { useEffect, useRef, type FormEvent } from 'react'
import type { TaxFieldErrors, TaxPayload } from '../../../api/taxes'
import { btnPrimary, btnSecondary } from '../../../components/ui/classes'
import { TaxFormFields } from './TaxFormFields'

type TaxFormDialogProps = {
  open: boolean
  mode: 'add' | 'edit'
  form: TaxPayload
  setForm: (form: TaxPayload) => void
  formErrors: TaxFieldErrors
  submitting: boolean
  onSubmit: (e: FormEvent) => void
  onClose: () => void
}

export function TaxFormDialog({
  open,
  mode,
  form,
  setForm,
  formErrors,
  submitting,
  onSubmit,
  onClose,
}: TaxFormDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)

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
    if (!submitting) dialogRef.current?.close()
  }

  const isAdd = mode === 'add'
  const titleId = `tax-form-title-${mode}`

  return (
    <dialog
      ref={dialogRef}
      className="modal backdrop-blur-sm"
      aria-labelledby={titleId}
      onCancel={(e) => {
        if (submitting) e.preventDefault()
      }}
      onClose={() => {
        if (open) onClose()
      }}
    >
      <div className="modal-box max-w-3xl max-h-[min(90dvh,100%)] flex flex-col bg-quotex-surface border border-quotex-border shadow-2xl rounded-xl">
        <div className="flex justify-between items-center mb-6 shrink-0">
          <div>
            <h3 id={titleId} className="text-xl font-bold text-quotex-text">
              {isAdd ? 'Add Tax Profile' : 'Edit Tax Profile'}
            </h3>
            <p className="text-quotex-text-muted mt-1">
              {isAdd
                ? 'Configure a new tax rate for your business'
                : 'Update tax configuration and settings'}
            </p>
          </div>
          <button
            type="button"
            onClick={requestClose}
            disabled={submitting}
            className="btn btn-circle btn-ghost hover:bg-quotex-bg"
            aria-label="Close"
          >
            <svg className="w-6 h-6" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                d="M6 18L18 6M6 6l12 12"
              />
            </svg>
          </button>
        </div>

        <form onSubmit={onSubmit} className="space-y-6 min-h-0 flex-1 overflow-y-auto">
          <TaxFormFields
            form={form}
            setForm={setForm}
            formErrors={formErrors}
            idPrefix={mode}
          />
          {isAdd ? (
            <div className="modal-action">
              <button
                type="submit"
                disabled={submitting}
                aria-busy={submitting}
                className={btnPrimary}
              >
                {submitting ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : (
                  'Save Tax Profile'
                )}
              </button>
            </div>
          ) : (
            <div className="flex justify-end space-x-3">
              <button
                type="button"
                onClick={requestClose}
                disabled={submitting}
                className={btnSecondary}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={submitting}
                aria-busy={submitting}
                className={btnPrimary}
              >
                {submitting ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : (
                  'Update Tax Profile'
                )}
              </button>
            </div>
          )}
        </form>
      </div>
      <form method="dialog" className="modal-backdrop">
        <button type="submit" disabled={submitting} aria-label="Close dialog">
          close
        </button>
      </form>
    </dialog>
  )
}
