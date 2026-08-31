import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { isAxiosError } from 'axios'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { createCompany } from '../api/companies'
import { createCustomer } from '../api/customers'
import {
  createQuote,
  fetchQuote,
  fetchQuoteFormOptions,
  updateQuote,
  type QuoteCustomer,
  type QuoteFormOptions,
  type QuoteProduct,
  type QuoteWritePayload,
} from '../api/quotes'
import { createTax, type TaxFieldErrors, type TaxPayload } from '../api/taxes'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { Panel } from '../components/ui/Panel'
import { PageHeader } from '../components/ui/PageHeader'
import { btnPrimary, btnSecondary } from '../components/ui/classes'
import { CompanyFormDialog } from '../features/companies/components/CompanyFormDialog'
import { useToast } from '../components/ui/ToastProvider'
import {
  companyFormToPayload,
  emptyCompanyForm,
  type CompanyFormState,
} from '../features/companies/components/companyForm'
import { CustomerFormDialog } from '../features/customers/components/CustomerFormDialog'
import CustomerSelectModal from '../features/quotes/components/CustomerSelectModal'
import ProductSelectModal from '../features/quotes/components/ProductSelectModal'
import { QuoteFormMeta } from '../features/quotes/components/QuoteFormMeta'
import { QuoteItemsEditor } from '../features/quotes/components/QuoteItemsEditor'
import { newQuoteLine, type QuoteLineItem } from '../features/quotes/components/quoteLineItem'
import { TaxFormDialog } from '../features/taxes/components/TaxFormDialog'
import { apiErrorMessage, parseApiError } from '../shared/apiError'

const emptyTaxForm: TaxPayload = {
  name: '',
  rate: '',
  description: '',
  is_active: true,
}

// ponytail: items field messages omit key prefix (matches prior form UX)
function parseErrors(err: unknown): string[] {
  if (!isAxiosError(err) || !err.response?.data || typeof err.response.data !== 'object') {
    return ['Unable to save quote. Try again.']
  }
  const data = err.response.data as Record<string, unknown>
  if (typeof data.detail === 'string') return [data.detail]
  const msgs: string[] = []
  for (const [k, v] of Object.entries(data)) {
    if (Array.isArray(v))
      msgs.push(...v.map((e) => (k === 'items' || k === 'detail' ? String(e) : `${k}: ${e}`)))
    else if (typeof v === 'string') msgs.push(k === 'detail' ? v : `${k}: ${v}`)
  }
  return msgs.length ? msgs : ['Unable to save quote. Try again.']
}

export default function QuoteFormPage() {
  const { id } = useParams<{ id: string }>()
  const isEdit = Boolean(id)
  const navigate = useNavigate()

  const [options, setOptions] = useState<QuoteFormOptions | null>(null)
  const [customer, setCustomer] = useState<QuoteCustomer | null>(null)
  const [companyId, setCompanyId] = useState('')
  const [taxProfileId, setTaxProfileId] = useState('')
  const [companyFallback, setCompanyFallback] = useState<{
    id: number
    name: string
    city: string
  } | null>(null)
  const [taxFallback, setTaxFallback] = useState<{
    id: number
    name: string
    rate: string
    percentage: number
  } | null>(null)
  const [items, setItems] = useState<QuoteLineItem[]>([newQuoteLine()])
  const [loading, setLoading] = useState(true)
  const [loaded, setLoaded] = useState(!isEdit)
  const [submitting, setSubmitting] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const toast = useToast()
  const [customerModal, setCustomerModal] = useState(false)
  const [productModalFor, setProductModalFor] = useState<string | null>(null)
  const [removeKey, setRemoveKey] = useState<string | null>(null)

  // inline create (reuse management dialogs)
  const [customerCreateOpen, setCustomerCreateOpen] = useState(false)
  const [customerName, setCustomerName] = useState('')
  const [customerPhone, setCustomerPhone] = useState('')
  const [customerFormError, setCustomerFormError] = useState<string | null>(null)
  const [customerSaving, setCustomerSaving] = useState(false)

  const [companyCreateOpen, setCompanyCreateOpen] = useState(false)
  const [companyForm, setCompanyForm] = useState<CompanyFormState>(emptyCompanyForm)
  const [companyFormError, setCompanyFormError] = useState<string | null>(null)
  const [companySaving, setCompanySaving] = useState(false)

  const [taxCreateOpen, setTaxCreateOpen] = useState(false)
  const [taxForm, setTaxForm] = useState<TaxPayload>(emptyTaxForm)
  const [taxFormErrors, setTaxFormErrors] = useState<TaxFieldErrors>({})
  const [taxSaving, setTaxSaving] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function boot() {
      setLoading(true)
      setLoaded(!id)
      setLoadError(null)
      try {
        const optRes = await fetchQuoteFormOptions()
        if (cancelled) return
        setOptions(optRes.data)
        if (id) {
          const qRes = await fetchQuote(Number(id))
          if (cancelled) return
          const q = qRes.data
          setCustomer(q.customer)
          setCompanyId(q.company ? String(q.company.id) : '')
          setTaxProfileId(q.tax_profile ? String(q.tax_profile.id) : '')
          setCompanyFallback(
            q.company ? { id: q.company.id, name: q.company.name, city: q.company.city } : null,
          )
          setTaxFallback(
            q.tax_profile
              ? {
                  id: q.tax_profile.id,
                  name: q.tax_profile.name,
                  rate: q.tax_profile.rate,
                  percentage: q.tax_profile.percentage,
                }
              : null,
          )
          setItems(
            q.items.length
              ? q.items.map((it) => ({
                  key: `item-${it.id}`,
                  productId: it.product.id,
                  productName: it.product.name,
                  modelNumber: it.product.model_number || '',
                  unitPrice: String(it.unit_price),
                  costPrice: String(it.cost_price ?? it.product.cost_price ?? '0'),
                  quantity: String(it.quantity),
                }))
              : [newQuoteLine()],
          )
          setLoaded(true)
        }
      } catch {
        if (!cancelled) {
          const message = 'Failed to load form data.'
          if (id) setLoadError(message)
          toast.error(message)
        }
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void boot()
    return () => {
      cancelled = true
    }
  }, [id, toast])

  const taxRate = useMemo(() => {
    if (!taxProfileId) return 0
    const t = options?.tax_profiles.find((x) => String(x.id) === taxProfileId)
    if (t) return parseFloat(t.rate) || 0
    if (taxFallback && String(taxFallback.id) === taxProfileId) {
      return parseFloat(taxFallback.rate) || 0
    }
    return 0
  }, [taxProfileId, options, taxFallback])

  // Live preview only — server totals win after save
  const preview = useMemo(() => {
    let subtotal = 0
    for (const it of items) {
      const price = parseFloat(it.unitPrice) || 0
      const qty = parseInt(it.quantity, 10) || 0
      subtotal += price * qty
    }
    const taxAmount = subtotal * taxRate
    return { subtotal, taxAmount, total: subtotal + taxAmount }
  }, [items, taxRate])

  function updateItem(key: string, patch: Partial<QuoteLineItem>) {
    setItems((prev) => prev.map((it) => (it.key === key ? { ...it, ...patch } : it)))
  }

  function onSelectProduct(product: QuoteProduct) {
    if (!productModalFor) return
    updateItem(productModalFor, {
      productId: product.id,
      productName: product.name,
      modelNumber: product.model_number || '',
      unitPrice: parseFloat(product.price || product.selling_price || '0').toFixed(2),
      costPrice: parseFloat(product.cost_price || '0').toFixed(2),
    })
    setProductModalFor(null)
  }

  function removeItem(key: string) {
    setItems((prev) => {
      if (prev.length <= 1) return prev
      return prev.filter((it) => it.key !== key)
    })
    setRemoveKey(null)
  }

  function reorderItems(fromIndex: number, toIndex: number) {
    setItems((prev) => {
      if (fromIndex === toIndex || fromIndex < 0 || toIndex < 0 || fromIndex >= prev.length || toIndex >= prev.length) {
        return prev
      }
      const next = [...prev]
      const [moved] = next.splice(fromIndex, 1)
      next.splice(toIndex, 0, moved)
      return next
    })
  }

  function openCreateCustomer() {
    setCustomerName('')
    setCustomerPhone('')
    setCustomerFormError(null)
    setCustomerModal(false)
    setCustomerCreateOpen(true)
  }

  function openCreateCompany() {
    setCompanyForm(emptyCompanyForm())
    setCompanyFormError(null)
    setCompanyCreateOpen(true)
  }

  function openCreateTax() {
    setTaxForm(emptyTaxForm)
    setTaxFormErrors({})
    setTaxCreateOpen(true)
  }

  async function onCreateCustomer(e: FormEvent) {
    e.preventDefault()
    setCustomerFormError(null)
    setCustomerSaving(true)
    try {
      const res = await createCustomer({ name: customerName, phone: customerPhone || undefined })
      setCustomer(res.data)
      setCustomerCreateOpen(false)
    } catch (err) {
      setCustomerFormError(apiErrorMessage(err, 'Failed to add customer.'))
    } finally {
      setCustomerSaving(false)
    }
  }

  async function onCreateCompany(e: FormEvent) {
    e.preventDefault()
    setCompanyFormError(null)
    setCompanySaving(true)
    try {
      const res = await createCompany(companyFormToPayload(companyForm))
      const c = res.data
      setOptions((prev) =>
        prev
          ? {
              ...prev,
              companies: [{ id: c.id, name: c.name, city: c.city }, ...prev.companies],
            }
          : prev,
      )
      setCompanyId(String(c.id))
      setCompanyCreateOpen(false)
    } catch (err) {
      setCompanyFormError(apiErrorMessage(err, 'Please correct the errors below.'))
    } finally {
      setCompanySaving(false)
    }
  }

  async function onCreateTax(e: FormEvent) {
    e.preventDefault()
    setTaxFormErrors({})
    setTaxSaving(true)
    try {
      const res = await createTax({
        name: taxForm.name,
        rate: taxForm.rate,
        description: taxForm.description || '',
        is_active: taxForm.is_active,
      })
      const t = res.data
      setOptions((prev) =>
        prev
          ? {
              ...prev,
              tax_profiles: [
                { id: t.id, name: t.name, rate: t.rate, percentage: t.percentage },
                ...prev.tax_profiles,
              ],
            }
          : prev,
      )
      setTaxProfileId(String(t.id))
      setTaxCreateOpen(false)
    } catch (err) {
      const parsed = parseApiError(err, 'Failed to create tax profile.')
      if (Object.keys(parsed.fields).length) setTaxFormErrors(parsed.fields)
      else setTaxFormErrors({ name: [parsed.message] })
    } finally {
      setTaxSaving(false)
    }
  }

  function setCompanyField<K extends keyof CompanyFormState>(key: K, value: CompanyFormState[K]) {
    setCompanyForm((prev) => ({ ...prev, [key]: value }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    const local: string[] = []
    if (!customer) local.push('Please select a customer')
    if (!companyId) local.push('Please select a company')
    let hasValid = false
    items.forEach((it, i) => {
      if (it.productId || it.unitPrice || it.quantity) {
        if (!it.productId) local.push(`Item ${i + 1}: Please select a product`)
        if (!it.unitPrice) local.push(`Item ${i + 1}: Please enter a unit price`)
        if (!it.quantity) local.push(`Item ${i + 1}: Please enter a quantity`)
        if (it.productId && it.unitPrice && it.quantity) hasValid = true
      }
    })
    if (!hasValid) local.push('Please add at least one complete item to the quote')
    if (local.length) {
      toast.error(local.join('\n'))
      return
    }

    const payload: QuoteWritePayload = {
      customer: customer!.id,
      company_profile: companyId ? Number(companyId) : null,
      tax_profile: taxProfileId ? Number(taxProfileId) : null,
      items: items
        .filter((it) => it.productId)
        .map((it) => ({
          product: it.productId!,
          unit_price: it.unitPrice,
          cost_price: it.costPrice || '0',
          quantity: parseInt(it.quantity, 10) || 0,
        })),
    }

    setSubmitting(true)
    try {
      if (isEdit && id) {
        await updateQuote(Number(id), payload)
        toast.success('Quote updated.')
        navigate('/quotes/')
      } else {
        const res = await createQuote(payload)
        navigate(`/quotes/${res.data.id}/`)
      }
    } catch (err) {
      const parsed = parseErrors(err)
      toast.error(parsed.length ? parsed.join('\n') : 'Failed to save quote.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return (
      <div className="py-12 text-center" role="status" aria-label="Loading">
        <span className="loading loading-spinner loading-md text-primary" aria-hidden />
      </div>
    )
  }

  if (isEdit && !loaded) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{loadError ?? 'Failed to load form data.'}</p>
        <Link to="/quotes/" className={btnSecondary}>
          Back to Quotes
        </Link>
      </div>
    )
  }

  const customerLabel = customer
    ? customer.phone
      ? `${customer.name} - ${customer.phone}`
      : customer.name
    : ''

  return (
    <div className="space-y-8">
      <PageHeader
        title={isEdit ? `Edit Quote #${id}` : 'Create New Quote'}
        description={isEdit ? 'Update quote details and items' : 'Create a new quote for your customer'}
        leading={
          <Link
            to="/quotes/"
            className="btn btn-circle btn-ghost hover:bg-quotex-bg"
            aria-label="Back to quotes"
          >
            ←
          </Link>
        }
      />

      <Panel
        header={
          <>
            <h2 className="text-lg font-semibold text-quotex-text">Quote Information</h2>
            <p className="text-quotex-text-muted mt-1">
              {isEdit ? `Update the details for quote #${id}` : 'Fill in the details for your new quote'}
            </p>
          </>
        }
        bodyClassName="p-6"
      >
        <form onSubmit={onSubmit} className="space-y-8">
          <QuoteFormMeta
            customerLabel={customerLabel}
            taxProfileId={taxProfileId}
            companyId={companyId}
            options={options}
            companyFallback={companyFallback}
            taxFallback={taxFallback}
            onCustomerClick={() => setCustomerModal(true)}
            onTaxProfileChange={setTaxProfileId}
            onCompanyChange={setCompanyId}
            onCreateCustomer={openCreateCustomer}
            onCreateTax={openCreateTax}
            onCreateCompany={openCreateCompany}
          />

          <QuoteItemsEditor
            items={items}
            preview={preview}
            onUpdate={updateItem}
            onSelectProduct={setProductModalFor}
            onRequestRemove={setRemoveKey}
            onReorder={reorderItems}
            onAdd={() => setItems((prev) => [...prev, newQuoteLine()])}
          />

          <div className="flex justify-end space-x-3 pt-4 border-t border-quotex-border">
            <Link to="/quotes/" className={btnSecondary}>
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
                'Update Quote'
              ) : (
                'Create Quote'
              )}
            </button>
          </div>
        </form>
      </Panel>

      <CustomerSelectModal
        open={customerModal}
        onClose={() => setCustomerModal(false)}
        onSelect={setCustomer}
        onCreateNew={openCreateCustomer}
      />
      <ProductSelectModal
        open={productModalFor != null}
        manufacturers={options?.manufacturers ?? []}
        onClose={() => setProductModalFor(null)}
        onSelect={onSelectProduct}
      />

      <CustomerFormDialog
        open={customerCreateOpen}
        onClose={() => setCustomerCreateOpen(false)}
        name={customerName}
        phone={customerPhone}
        onNameChange={setCustomerName}
        onPhoneChange={setCustomerPhone}
        formError={customerFormError}
        saving={customerSaving}
        onSubmit={onCreateCustomer}
      />
      <CompanyFormDialog
        open={companyCreateOpen}
        editing={null}
        form={companyForm}
        formError={companyFormError}
        saving={companySaving}
        onClose={() => setCompanyCreateOpen(false)}
        onSubmit={onCreateCompany}
        onFieldChange={setCompanyField}
      />
      <TaxFormDialog
        open={taxCreateOpen}
        mode="add"
        form={taxForm}
        setForm={setTaxForm}
        formErrors={taxFormErrors}
        submitting={taxSaving}
        onSubmit={onCreateTax}
        onClose={() => setTaxCreateOpen(false)}
      />

      <ConfirmDialog
        open={!!removeKey}
        title="Remove Item"
        confirmLabel="Remove"
        onConfirm={() => removeKey && removeItem(removeKey)}
        onCancel={() => setRemoveKey(null)}
      >
        <p>Are you sure you want to remove this item from your quote?</p>
      </ConfirmDialog>
    </div>
  )
}
