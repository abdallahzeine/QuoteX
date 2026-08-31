import { useEffect, useState } from 'react'
import { isAxiosError } from 'axios'
import { Link, useParams } from 'react-router-dom'
import { fetchProduct, type Product } from '../api/products'
import { Panel } from '../components/ui/Panel'
import { AsyncState } from '../components/ui/AsyncState'
import { PageHeader } from '../components/ui/PageHeader'
import { btnSecondary } from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
import { apiErrorMessage } from '../shared/apiError'
import { ProductDetailView } from '../features/products/components/ProductDetailView'

function productLoadError(err: unknown) {
  if (isAxiosError(err) && err.response?.status === 404) return 'Product not found.'
  return apiErrorMessage(err, 'Failed to load product.')
}

export default function ProductDetailPage() {
  const { id } = useParams<{ id: string }>()
  const toast = useToast()
  const [product, setProduct] = useState<Product | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setError(null)
      fetchProduct(Number(id))
        .then((res) => {
          if (!cancelled) setProduct(res.data)
        })
        .catch((err: unknown) => {
          if (!cancelled) {
            const message = productLoadError(err)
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

  if (loading) {
    return <AsyncState loading>{null}</AsyncState>
  }

  if (error || !product) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{error ?? 'Product not found.'}</p>
        <Link to="/products/" className={btnSecondary}>
          Back to Products
        </Link>
      </div>
    )
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title="Product Details"
        description={`View information for ${product.name}`}
        leading={
          <Link to="/products/" className="btn btn-circle btn-ghost hover:bg-quotex-bg" aria-label="Back to products">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 19l-7-7 7-7" />
            </svg>
          </Link>
        }
      >
        <Link
          to={`/products/${product.id}/edit/`}
          className="btn bg-quotex-success text-quotex-surface hover:bg-quotex-success/80 shadow-lg flex items-center space-x-2"
        >
          <span>Edit Product</span>
        </Link>
      </PageHeader>

      <Panel
        header={
          <>
            <h2 className="text-lg font-semibold text-quotex-text">Product Information</h2>
            <p className="text-quotex-text-muted mt-1">Complete details for {product.name}</p>
          </>
        }
      >
        <ProductDetailView product={product} />
      </Panel>
    </div>
  )
}
