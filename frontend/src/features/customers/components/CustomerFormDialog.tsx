import type { FormEvent } from 'react'
import { FormErrors } from '../../../components/ui/FormErrors'
import { FormField } from '../../../components/ui/FormField'
import { Modal } from '../../../components/ui/Modal'
import { btnPrimary, btnSecondary, inputClass } from '../../../components/ui/classes'
import type { FieldErrors } from '../../../shared/apiError'

type CustomerFormDialogProps = {
  open: boolean
  onClose: () => void
  name: string
  phone: string
  onNameChange: (value: string) => void
  onPhoneChange: (value: string) => void
  formErrors: FieldErrors
  saving: boolean
  onSubmit: (e: FormEvent) => void
  mode?: 'create' | 'edit'
}

export function CustomerFormDialog({
  open,
  onClose,
  name,
  phone,
  onNameChange,
  onPhoneChange,
  formErrors,
  saving,
  onSubmit,
  mode = 'create',
}: CustomerFormDialogProps) {
  return (
    <Modal open={open} onClose={onClose} busy={saving} labelledBy="customer-form-title">
      <div className="modal-box max-w-3xl max-h-[min(90dvh,100%)] flex flex-col bg-quotex-surface border border-quotex-border shadow-2xl rounded-xl">
        <div className="flex justify-between items-center mb-6 shrink-0">
          <div>
            <h3 id="customer-form-title" className="text-xl font-bold text-quotex-text">
              {mode === 'edit' ? 'Edit Customer' : 'Add New Customer'}
            </h3>
            <p className="text-quotex-text-muted mt-1">
              {mode === 'edit'
                ? 'Update customer details in your client database'
                : 'Add customer details to your client database'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={saving}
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

        <FormErrors errors={formErrors} fields={{ name: 'Customer Name', phone: 'Phone Number' }} />

        <div className="min-h-0 flex-1 overflow-y-auto">
          <form onSubmit={onSubmit} className="space-y-6">
            <div className="bg-gradient-to-r from-quotex-bg to-quotex-surface border border-quotex-border rounded-lg p-6">
              <div className="flex items-center space-x-3 mb-4">
                <div className="w-10 h-10 bg-primary/10 rounded-lg flex items-center justify-center">
                  <svg
                    className="w-5 h-5 text-primary"
                    fill="none"
                    stroke="currentColor"
                    viewBox="0 0 24 24"
                  >
                    <path
                      strokeLinecap="round"
                      strokeLinejoin="round"
                      strokeWidth="2"
                      d="M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z"
                    />
                  </svg>
                </div>
                <div>
                  <h4 className="text-lg font-semibold text-quotex-text">Customer Information</h4>
                  <p className="text-sm text-quotex-text-muted">
                    Basic contact details for your customer
                  </p>
                </div>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
                <FormField
                  label="Customer Name"
                  htmlFor="cust-name"
                  required
                  error={formErrors.name?.join(' ')}
                >
                  <input
                    id="cust-name"
                    type="text"
                    required
                    value={name}
                    onChange={(e) => onNameChange(e.target.value)}
                    className={inputClass}
                    placeholder="Enter customer full name"
                  />
                </FormField>
                <FormField
                  label="Phone Number"
                  htmlFor="cust-phone"
                  error={formErrors.phone?.join(' ')}
                >
                  <input
                    id="cust-phone"
                    type="tel"
                    maxLength={30}
                    value={phone}
                    onChange={(e) => onPhoneChange(e.target.value)}
                    className={inputClass}
                    placeholder="Enter phone number (optional)"
                  />
                </FormField>
              </div>
            </div>

            <div className="flex justify-end space-x-3">
              <button
                type="button"
                onClick={onClose}
                disabled={saving}
                className={btnSecondary}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                aria-busy={saving}
                className={btnPrimary}
              >
                {saving ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : (
                  <>
                    <svg className="w-4 h-4 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                      <path
                        strokeLinecap="round"
                        strokeLinejoin="round"
                        strokeWidth="2"
                        d="M5 13l4 4L19 7"
                      />
                    </svg>
                    {mode === 'edit' ? 'Save Changes' : 'Save Customer'}
                  </>
                )}
              </button>
            </div>
          </form>
        </div>
      </div>
    </Modal>
  )
}
