import { useState, type FormEvent } from 'react'
import { createProduct, type Product, type ProductPayload } from '../../../api/products'
import { FormErrors } from '../../../components/ui/FormErrors'
import { Modal } from '../../../components/ui/Modal'
import { btnPrimary, btnSecondary } from '../../../components/ui/classes'
import { useToast } from '../../../components/ui/ToastProvider'
import { apiFieldErrors, type FieldErrors } from '../../../shared/apiError'
import { ProductFormFields } from './ProductFormFields'
import { emptyProductForm, PRODUCT_FIELD_LABELS } from './productForm'

type Props = {
  open: boolean
  onClose: () => void
  onCreated: (product: Product) => void
}

/** Add a product without leaving the page. Each opening starts empty. */
export function ProductFormDialog({ open, onClose, onCreated }: Props) {
  const [submitting, setSubmitting] = useState(false)

  return (
    <Modal open={open} onClose={onClose} busy={submitting} labelledBy="product-form-title">
      {open ? (
        <ProductFormDialogBody
          submitting={submitting}
          setSubmitting={setSubmitting}
          onClose={onClose}
          onCreated={onCreated}
        />
      ) : null}
    </Modal>
  )
}

function ProductFormDialogBody({
  submitting,
  setSubmitting,
  onClose,
  onCreated,
}: {
  submitting: boolean
  setSubmitting: (value: boolean) => void
  onClose: () => void
  onCreated: (product: Product) => void
}) {
  const toast = useToast()
  const [form, setForm] = useState<ProductPayload>(emptyProductForm)
  const [formErrors, setFormErrors] = useState<FieldErrors>({})

  function setField<K extends keyof ProductPayload>(key: K, value: ProductPayload[K]) {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setFormErrors({})
    try {
      const res = await createProduct(form)
      toast.success('Product created.')
      onCreated(res.data)
    } catch (err) {
      setFormErrors(apiFieldErrors(err, 'Unable to save product. Try again.'))
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="modal-box max-w-3xl max-h-[min(90dvh,100%)] flex flex-col bg-quotex-surface border border-quotex-border shadow-2xl rounded-xl">
      <div className="flex justify-between items-center mb-6 shrink-0">
        <h3 id="product-form-title" className="text-xl font-bold text-quotex-text">
          Add New Product
        </h3>
        <button
          type="button"
          onClick={onClose}
          disabled={submitting}
          className="btn btn-circle btn-ghost btn-sm"
          aria-label="Close"
        >
          ✕
        </button>
      </div>
      <form onSubmit={onSubmit} className="space-y-6 min-h-0 flex-1 overflow-y-auto pr-1">
        <ProductFormFields form={form} isEdit={false} errors={formErrors} onChange={setField} />
        <FormErrors errors={formErrors} fields={PRODUCT_FIELD_LABELS} />
        <div className="flex justify-end space-x-3">
          <button type="button" onClick={onClose} disabled={submitting} className={btnSecondary}>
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
              'Add Product'
            )}
          </button>
        </div>
      </form>
    </div>
  )
}
