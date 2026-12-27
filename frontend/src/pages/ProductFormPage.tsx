import { useEffect, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  createProduct,
  fetchProduct,
  updateProduct,
  type ProductPayload,
} from '../api/products'
import { Panel } from '../components/ui/Panel'
import { AsyncState } from '../components/ui/AsyncState'
import { PageHeader } from '../components/ui/PageHeader'
import { btnPrimary, btnSecondary } from '../components/ui/classes'
import { apiErrorMessage, apiFieldErrors, type FieldErrors } from '../shared/apiError'
import { listPath } from '../shared/listParams'
import { useToast } from '../components/ui/ToastProvider'
import { FormErrors } from '../components/ui/FormErrors'
import { LoadError } from '../components/ui/LoadError'
import { ProductFormFields } from '../features/products/components/ProductFormFields'

const FIELD_LABELS = {
  name: 'Product Name',
  product_type: 'Product Type',
  manfacturer: 'Manufacturer',
  model_number: 'Model Number',
  cost_price: 'Cost Price',
  selling_price: 'Selling Price',
  description: 'Description',
}

function emptyForm(): ProductPayload {
  return {
    name: '',
    description: '',
    product_type: '',
    manfacturer: '',
    model_number: '',
    cost_price: '',
    selling_price: '',
  }
}

export default function ProductFormPage() {
  const { id } = useParams<{ id: string }>()
  const isEdit = Boolean(id)
  const navigate = useNavigate()
  const toast = useToast()
  const [form, setForm] = useState<ProductPayload>(emptyForm())
  const [loading, setLoading] = useState(isEdit)
  const [loaded, setLoaded] = useState(!isEdit)
  const [submitting, setSubmitting] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [formErrors, setFormErrors] = useState<FieldErrors>({})

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setLoaded(false)
      setLoadError(null)
      fetchProduct(Number(id))
        .then((res) => {
          if (cancelled) return
          setForm({
            name: res.data.name,
            description: res.data.description,
            product_type: res.data.product_type,
            manfacturer: res.data.manfacturer,
            model_number: res.data.model_number,
            cost_price: res.data.cost_price,
            selling_price: res.data.selling_price,
          })
          setLoaded(true)
        })
        .catch((err: unknown) => {
          if (!cancelled) {
            setLoadError(apiErrorMessage(err, 'Failed to load product.'))
          }
        })
        .finally(() => {
          if (!cancelled) setLoading(false)
        })
    })
    return () => {
      cancelled = true
    }
  }, [id])

  function setField<K extends keyof ProductPayload>(key: K, value: ProductPayload[K]) {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setFormErrors({})
    try {
      if (isEdit && id) {
        await updateProduct(Number(id), form)
      } else {
        await createProduct(form)
      }
      toast.success(isEdit ? 'Product updated.' : 'Product created.')
      navigate(listPath('/products/'))
    } catch (err) {
      setFormErrors(apiFieldErrors(err, 'Unable to save product. Try again.'))
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return <AsyncState loading>{null}</AsyncState>
  }

  if (isEdit && !loaded) {
    return (
      <LoadError message={loadError ?? 'Failed to load product.'}>
        <Link to={listPath('/products/')} className={btnSecondary}>
          Back to Products
        </Link>
      </LoadError>
    )
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title={isEdit ? 'Edit Product' : 'Add New Product'}
        description={isEdit ? 'Update product details and pricing' : 'Add a new product to your catalog'}
        leading={
          <Link to={listPath('/products/')} className="btn btn-circle btn-ghost hover:bg-quotex-bg" aria-label="Back to products">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 19l-7-7 7-7" />
            </svg>
          </Link>
        }
      />

      <Panel
        header={
          <>
            <h2 className="text-lg font-semibold text-quotex-text">Product Information</h2>
            <p className="text-quotex-text-muted mt-1">
              {isEdit ? 'Update the product details' : 'Fill in the details for your new product'}
            </p>
          </>
        }
        bodyClassName="p-6"
      >
        <form onSubmit={onSubmit} className="space-y-6">
          <ProductFormFields form={form} isEdit={isEdit} errors={formErrors} onChange={setField} />

          {/* Next to the submit button, which is where the eye is. */}
          <FormErrors errors={formErrors} fields={FIELD_LABELS} />

          <div className="flex justify-end space-x-3 pt-4 border-t border-quotex-border">
            <Link to={listPath('/products/')} className={btnSecondary}>
              Cancel
            </Link>
            <button
              type="submit"
              disabled={submitting}
              aria-busy={submitting}
              className={
                isEdit
                  ? 'btn bg-quotex-success text-quotex-surface hover:bg-quotex-success/80 shadow-lg'
                  : btnPrimary
              }
            >
              {submitting ? (
                <span className="loading loading-spinner loading-sm" aria-hidden />
              ) : isEdit ? (
                'Update Product'
              ) : (
                'Add Product'
              )}
            </button>
          </div>
        </form>
      </Panel>
    </div>
  )
}
