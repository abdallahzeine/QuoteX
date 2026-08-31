import { useEffect, useRef, type FormEvent } from 'react'
import type { Company } from '../../../api/companies'
import { FormField } from '../../../components/ui/FormField'
import { btnPrimary, btnSecondary, inputClass } from '../../../components/ui/classes'
import { useToast } from '../../../components/ui/ToastProvider'
import type { CompanyFormState } from './companyForm'

type CompanyFormDialogProps = {
  open: boolean
  editing: Company | null
  form: CompanyFormState
  formError: string | null
  saving: boolean
  onClose: () => void
  onSubmit: (e: FormEvent) => void
  onFieldChange: <K extends keyof CompanyFormState>(key: K, value: CompanyFormState[K]) => void
}

const ADDRESS_FIELDS = [
  ['street', 'Street'],
  ['building', 'Building'],
  ['area', 'Area'],
  ['city', 'City'],
  ['post_code', 'Post Code'],
  ['country', 'Country'],
] as const

export function CompanyFormDialog({
  open,
  editing,
  form,
  formError,
  saving,
  onClose,
  onSubmit,
  onFieldChange,
}: CompanyFormDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const toast = useToast()

  useEffect(() => {
    if (!formError) return
    toast.error(formError, { dedupe: false })
  }, [formError, toast])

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
    if (!saving) dialogRef.current?.close()
  }

  return (
    <dialog
      ref={dialogRef}
      className="modal backdrop-blur-sm"
      aria-labelledby="company-form-title"
      onCancel={(e) => {
        if (saving) e.preventDefault()
      }}
      onClose={() => {
        if (open) onClose()
      }}
    >
      <div className="modal-box w-11/12 max-w-5xl max-h-[min(90dvh,100%)] flex flex-col bg-quotex-surface border border-quotex-border shadow-2xl rounded-xl">
        <div className="flex items-center justify-between mb-6 shrink-0">
          <h3 id="company-form-title" className="text-xl font-bold text-quotex-text">
            {editing ? 'Edit Company' : 'Add Company'}
          </h3>
          <button
            type="button"
            className="btn btn-sm btn-circle btn-ghost"
            onClick={requestClose}
            disabled={saving}
            aria-label="Close"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                d="M6 18L18 6M6 6l12 12"
              />
            </svg>
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto">
          <form onSubmit={onSubmit} className="space-y-6" encType="multipart/form-data">
            <div className="card bg-base-100 border border-base-200 shadow-sm">
              <div className="card-body p-6">
                <h4 className="font-semibold text-lg mb-4 text-primary">Basic Information</h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <FormField label="Company Name" htmlFor="company-name" required>
                    <input
                      id="company-name"
                      className={inputClass}
                      required
                      value={form.name}
                      onChange={(e) => onFieldChange('name', e.target.value)}
                    />
                  </FormField>
                  <FormField label="Email" htmlFor="company-email">
                    <input
                      id="company-email"
                      type="email"
                      className={inputClass}
                      value={form.email}
                      onChange={(e) => onFieldChange('email', e.target.value)}
                    />
                  </FormField>
                  <FormField label="Phone" htmlFor="company-phone">
                    <input
                      id="company-phone"
                      className={inputClass}
                      value={form.phone}
                      onChange={(e) => onFieldChange('phone', e.target.value)}
                    />
                  </FormField>
                  <FormField label="Website" htmlFor="company-website">
                    <input
                      id="company-website"
                      type="url"
                      className={inputClass}
                      value={form.website}
                      onChange={(e) => onFieldChange('website', e.target.value)}
                    />
                  </FormField>
                </div>
              </div>
            </div>

            <div className="card bg-base-100 border border-base-200 shadow-sm">
              <div className="card-body p-6">
                <h4 className="font-semibold text-lg mb-4 text-primary">Business Information</h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  <FormField label="Tax Code" htmlFor="company-tax-code">
                    <input
                      id="company-tax-code"
                      className={inputClass}
                      value={form.tax_code}
                      onChange={(e) => onFieldChange('tax_code', e.target.value)}
                    />
                  </FormField>
                  <FormField label="Commercial Registration" htmlFor="company-commercial-registration">
                    <input
                      id="company-commercial-registration"
                      className={inputClass}
                      value={form.commercial_registration}
                      onChange={(e) => onFieldChange('commercial_registration', e.target.value)}
                    />
                  </FormField>
                </div>
              </div>
            </div>

            <div className="card bg-base-100 border border-base-200 shadow-sm">
              <div className="card-body p-6">
                <h4 className="font-semibold text-lg mb-4 text-primary">Address Information</h4>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
                  {ADDRESS_FIELDS.map(([key, label]) => (
                    <FormField key={key} label={label} htmlFor={`company-${key}`}>
                      <input
                        id={`company-${key}`}
                        className={inputClass}
                        value={form[key]}
                        onChange={(e) => onFieldChange(key, e.target.value)}
                      />
                    </FormField>
                  ))}
                  <FormField
                    label="Short Address"
                    htmlFor="company-short-address"
                    className="md:col-span-2 lg:col-span-3"
                  >
                    <input
                      id="company-short-address"
                      className={inputClass}
                      value={form.short_address}
                      onChange={(e) => onFieldChange('short_address', e.target.value)}
                    />
                  </FormField>
                </div>
              </div>
            </div>

            <div className="card bg-base-100 border border-base-200 shadow-sm">
              <div className="card-body p-6">
                <h4 className="font-semibold text-lg mb-4 text-primary">Settings</h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 items-start">
                  <div className="form-control">
                    <label className="label cursor-pointer justify-start gap-3" htmlFor="company-is-active">
                      <input
                        id="company-is-active"
                        type="checkbox"
                        className="checkbox checkbox-primary"
                        checked={form.is_active}
                        onChange={(e) => onFieldChange('is_active', e.target.checked)}
                      />
                      <div>
                        <span className="label-text font-medium">Active Company</span>
                        <div className="label-text-alt text-base-content/60">
                          Enable this company for quotes and transactions
                        </div>
                      </div>
                    </label>
                  </div>
                  <FormField
                    label="Company Logo"
                    htmlFor="company-logo"
                    hint="Recommended: 200x200px or larger, PNG/JPG format"
                  >
                    {editing?.logo && (
                      <div className="mb-3">
                        <div className="text-sm text-base-content/60 mb-2">Current logo:</div>
                        <img
                          src={editing.logo}
                          alt="Current logo"
                          className="w-24 h-24 object-contain border border-base-300 rounded-lg bg-base-50"
                        />
                      </div>
                    )}
                    <input
                      id="company-logo"
                      type="file"
                      accept="image/*"
                      className="file-input file-input-bordered w-full"
                      onChange={(e) => onFieldChange('logo', e.target.files?.[0] ?? null)}
                    />
                  </FormField>
                </div>
              </div>
            </div>

            <div className="modal-action">
              <button
                type="button"
                className={btnSecondary}
                onClick={requestClose}
                disabled={saving}
              >
                Cancel
              </button>
              <button type="submit" className={btnPrimary} disabled={saving} aria-busy={saving}>
                {saving ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : editing ? (
                  'Update Company'
                ) : (
                  'Save Company'
                )}
              </button>
            </div>
          </form>
        </div>
      </div>
      <form method="dialog" className="modal-backdrop">
        <button type="submit" disabled={saving} aria-label="Close dialog">
          close
        </button>
      </form>
    </dialog>
  )
}
