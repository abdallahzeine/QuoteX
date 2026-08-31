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
import { parseApiError } from '../shared/apiError'
import { useToast } from '../components/ui/ToastProvider'
import { ProductFormFields } from '../features/products/components/ProductFormFields'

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
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setLoaded(false)
      setError(null)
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
            const message = parseApiError(err, 'Failed to load product.').message
            setError(message)
            toast.error(message)
          }
        })
        .finally(() => {
          if (!cancelled) setLoading(false)
        })
    })
    return () => {
      cancelled = true
    }
  }, [id, toast])

  function setField<K extends keyof ProductPayload>(key: K, value: ProductPayload[K]) {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      if (isEdit && id) {
        await updateProduct(Number(id), form)
      } else {
        await createProduct(form)
      }
      toast.success(isEdit ? 'Product updated.' : 'Product created.')
      navigate('/products/')
    } catch (err) {
      const parsed = parseApiError(err, 'Unable to save product. Try again.')
      const fieldList = [
        ...(parsed.fields.__all__ ?? []),
        ...Object.entries(parsed.fields)
          .filter(([k]) => k !== '__all__')
          .flatMap(([k, errs]) => errs.map((e) => `${k}: ${e}`)),
      ]
      const message = fieldList.length
        ? ['Please correct the errors below:', ...fieldList].join('\n')
        : parsed.message
      setError(message)
      toast.error(message)
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return <AsyncState loading>{null}</AsyncState>
  }

  if (isEdit && !loaded) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{error ?? 'Failed to load product.'}</p>
        <Link to="/products/" className={btnSecondary}>
          Back to Products
        </Link>
      </div>
    )
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title={isEdit ? 'Edit Product' : 'Add New Product'}
        description={isEdit ? 'Update product details and pricing' : 'Add a new product to your catalog'}
        leading={
          <Link to="/products/" className="btn btn-circle btn-ghost hover:bg-quotex-bg" aria-label="Back to products">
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
          <ProductFormFields form={form} isEdit={isEdit} onChange={setField} />

          <div className="flex justify-end space-x-3 pt-4 border-t border-quotex-border">
            <Link to="/products/" className={btnSecondary}>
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
