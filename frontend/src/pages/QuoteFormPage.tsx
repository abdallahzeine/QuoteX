import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { createCompany } from '../api/companies'
import { createCustomer } from '../api/customers'
import {
  createQuote,
  fetchQuote,
  fetchQuoteFormOptions,
  updateQuote,
  type QuoteCustomer,
  type QuoteDetail,
  type QuoteFormOptions,
  type QuoteProduct,
  type QuoteWritePayload,
} from '../api/quotes'
import { createTax, type TaxPayload } from '../api/taxes'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { Panel } from '../components/ui/Panel'
import { LoadError } from '../components/ui/LoadError'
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
import { useLeaveGuard } from '../features/pdf/editor/useLeaveGuard'
import CustomerSelectModal from '../features/quotes/components/CustomerSelectModal'
import ProductSelectModal from '../features/quotes/components/ProductSelectModal'
import { QuoteFormMeta } from '../features/quotes/components/QuoteFormMeta'
import { QuoteItemsEditor } from '../features/quotes/components/QuoteItemsEditor'
import {
  checkQuoteLine,
  formatCents,
  newQuoteLine,
  type QuoteLineItem,
} from '../features/quotes/components/quoteLineItem'
import { TaxFormDialog } from '../features/taxes/components/TaxFormDialog'
import { apiErrorMessage, apiFieldErrors, type FieldErrors } from '../shared/apiError'
import { formatMoney } from '../shared/format'
import { listPath } from '../shared/listParams'

const emptyTaxForm: TaxPayload = {
  name: '',
  rate: '',
  description: '',
  is_active: true,
}

type LoadedTaxInfo = {
  profileId: string
  storedRate: string
  storedPercentage: number
}

function formatPct(pct: number): string {
  return String(Number(pct.toFixed(4)))
}

function formSnapshot(
  customerId: number | null,
  companyId: string,
  taxProfileId: string,
  lineItems: QuoteLineItem[],
) {
  return JSON.stringify({
    customerId,
    companyId,
    taxProfileId,
    items: lineItems.map(({ productId, unitPrice, costPrice, quantity }) => ({
      productId,
      unitPrice,
      costPrice,
      quantity,
    })),
  })
}

export default function QuoteFormPage() {
  const { id } = useParams<{ id: string }>()
  const [searchParams] = useSearchParams()
  const isEdit = Boolean(id)
  const preselectCustomerId = !isEdit ? searchParams.get('customer') : null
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
  const [loadedTax, setLoadedTax] = useState<LoadedTaxInfo | null>(null)
  const [loadedUpdatedAt, setLoadedUpdatedAt] = useState<string | null>(null)
  const [lockedNotes, setLockedNotes] = useState<QuoteDetail['delivery_notes']>([])
  const [items, setItems] = useState<QuoteLineItem[]>([newQuoteLine()])
  const [savedSnapshot, setSavedSnapshot] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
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
  const [customerFormErrors, setCustomerFormErrors] = useState<FieldErrors>({})
  const [customerSaving, setCustomerSaving] = useState(false)

  const [companyCreateOpen, setCompanyCreateOpen] = useState(false)
  const [companyForm, setCompanyForm] = useState<CompanyFormState>(emptyCompanyForm)
  const [companyFormErrors, setCompanyFormErrors] = useState<FieldErrors>({})
  const [companySaving, setCompanySaving] = useState(false)

  const [taxCreateOpen, setTaxCreateOpen] = useState(false)
  const [taxForm, setTaxForm] = useState<TaxPayload>(emptyTaxForm)
  const [taxFormErrors, setTaxFormErrors] = useState<FieldErrors>({})
  const [taxSaving, setTaxSaving] = useState(false)

  useEffect(() => {
    let cancelled = false
    async function boot() {
      setLoading(true)
      setLoaded(!id)
      setLoadError(null)
      setLockedNotes([])
      setSaved(false)
      try {
        const optRes = await fetchQuoteFormOptions()
        if (cancelled) return
        setOptions(optRes.data)
        if (id) {
          const qRes = await fetchQuote(Number(id))
          if (cancelled) return
          const q = qRes.data
          if (q.delivery_notes.length > 0) {
            setLockedNotes(q.delivery_notes)
            setLoaded(true)
            return
          }
          const nextCompanyId = q.company && q.company.id !== null ? String(q.company.id) : ''
          const nextTaxId = q.tax_profile ? String(q.tax_profile.id) : ''
          const nextItems = q.items.length
            ? q.items.map((it) => ({
                key: `item-${it.id}`,
                productId: it.product.id,
                productName: it.product.name,
                modelNumber: it.product.model_number || '',
                unitPrice: String(it.unit_price),
                costPrice: String(it.cost_price ?? it.product.cost_price ?? '0'),
                quantity: String(it.quantity),
              }))
            : [newQuoteLine()]
          setCustomer(q.customer)
          setCompanyId(nextCompanyId)
          setTaxProfileId(nextTaxId)
          setCompanyFallback(
            q.company && q.company.id !== null
              ? { id: q.company.id, name: q.company.name, city: q.company.city }
              : null,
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
          setLoadedTax({
            profileId: nextTaxId,
            storedRate: q.effective_tax_rate,
            storedPercentage: q.effective_tax_rate_percentage,
          })
          setLoadedUpdatedAt(q.updated_at ?? null)
          setItems(nextItems)
          setSavedSnapshot(formSnapshot(q.customer.id, nextCompanyId, nextTaxId, nextItems))
          setLoaded(true)
        } else {
          const initialCustomer = preselectCustomerId
            ? optRes.data.customers.find((c) => String(c.id) === preselectCustomerId) ?? null
            : null
          const initialItems = [newQuoteLine()]
          setCustomer(initialCustomer)
          setCompanyId('')
          setTaxProfileId('')
          setCompanyFallback(null)
          setTaxFallback(null)
          setLoadedTax(null)
          setLoadedUpdatedAt(null)
          setItems(initialItems)
          setSavedSnapshot(formSnapshot(initialCustomer?.id ?? null, '', '', initialItems))
          setLoaded(true)
        }
      } catch (err) {
        if (!cancelled) setLoadError(apiErrorMessage(err, 'Failed to load form data.'))
      } finally {
        if (!cancelled) setLoading(false)
      }
    }
    void boot()
    return () => {
      cancelled = true
    }
  }, [id, preselectCustomerId])

  const effectiveTax = useMemo(() => {
    if (!taxProfileId) return { rate: 0, percentage: 0 }
    const active = options?.tax_profiles.find((x) => String(x.id) === taxProfileId)
    if (active) return { rate: parseFloat(active.rate) || 0, percentage: active.percentage }
    if (taxFallback && String(taxFallback.id) === taxProfileId) {
      return { rate: parseFloat(taxFallback.rate) || 0, percentage: taxFallback.percentage }
    }
    return { rate: 0, percentage: 0 }
  }, [taxProfileId, options, taxFallback])

  const taxRateWarning = useMemo(() => {
    if (!isEdit || !loadedTax) return null
    const storedRate = parseFloat(loadedTax.storedRate) || 0
    if (
      taxProfileId === loadedTax.profileId &&
      Math.abs(effectiveTax.rate - storedRate) > 1e-9
    ) {
      return `This quote was saved with ${formatPct(loadedTax.storedPercentage)}%. Saving will change it to ${formatPct(effectiveTax.percentage)}%.`
    }
    return null
  }, [isEdit, loadedTax, taxProfileId, effectiveTax])

  // Live preview matches what will be saved using strict line parsing
  const preview = useMemo(() => {
    let subtotalCents = 0n
    for (const it of items) {
      const check = checkQuoteLine(it)
      if (check.lineCents !== null) subtotalCents += check.lineCents
    }
    const subtotalNum = Number(subtotalCents) / 100
    const taxAmountNum = subtotalNum * effectiveTax.rate
    return {
      subtotal: formatCents(subtotalCents),
      taxAmount: formatMoney(taxAmountNum),
      total: formatMoney(subtotalNum + taxAmountNum),
    }
  }, [items, effectiveTax.rate])

  const currentSnapshot = useMemo(
    () => formSnapshot(customer?.id ?? null, companyId, taxProfileId, items),
    [customer?.id, companyId, taxProfileId, items],
  )
  const dirty =
    loaded &&
    !loading &&
    !loadError &&
    lockedNotes.length === 0 &&
    !saved &&
    savedSnapshot !== null &&
    currentSnapshot !== savedSnapshot
  const guard = useLeaveGuard(dirty)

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
    setCustomerFormErrors({})
    setCustomerModal(false)
    setCustomerCreateOpen(true)
  }

  function openCreateCompany() {
    setCompanyForm(emptyCompanyForm())
    setCompanyFormErrors({})
    setCompanyCreateOpen(true)
  }

  function openCreateTax() {
    setTaxForm(emptyTaxForm)
    setTaxFormErrors({})
    setTaxCreateOpen(true)
  }

  async function onCreateCustomer(e: FormEvent) {
    e.preventDefault()
    setCustomerFormErrors({})
    setCustomerSaving(true)
    try {
      const res = await createCustomer({ name: customerName, phone: customerPhone || undefined })
      setCustomer(res.data)
      setCustomerCreateOpen(false)
    } catch (err) {
      setCustomerFormErrors(apiFieldErrors(err, 'Failed to add customer.'))
    } finally {
      setCustomerSaving(false)
    }
  }

  async function onCreateCompany(e: FormEvent) {
    e.preventDefault()
    setCompanyFormErrors({})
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
      setCompanyFormErrors(apiFieldErrors(err, 'Failed to save the company.'))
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
      setTaxFormErrors(apiFieldErrors(err, 'Failed to create tax profile.'))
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

    const validItems: QuoteWritePayload['items'] = []
    items.forEach((it, i) => {
      const check = checkQuoteLine(it)
      if (check.isBlank) return
      if (check.errors.length > 0) {
        for (const msg of check.errors) {
          local.push(`Item ${i + 1}: ${msg}`)
        }
        return
      }
      validItems.push({
        product: it.productId!,
        unit_price: it.unitPrice.trim(),
        cost_price: it.costPrice.trim() || '0',
        quantity: check.quantity!,
      })
    })
    if (validItems.length === 0 && local.every((m) => !m.startsWith('Item '))) {
      local.push('Please add at least one complete item to the quote')
    }
    if (local.length) {
      toast.error(local.join('\n'))
      return
    }

    const payload: QuoteWritePayload = {
      customer: customer!.id,
      company_profile: companyId ? Number(companyId) : null,
      tax_profile: taxProfileId ? Number(taxProfileId) : null,
      ...(isEdit && loadedUpdatedAt ? { updated_at: loadedUpdatedAt } : {}),
      items: validItems,
    }

    setSubmitting(true)
    try {
      if (isEdit && id) {
        await updateQuote(Number(id), payload)
        setSaved(true)
        toast.success('Quote updated.')
        navigate(listPath('/quotes/'))
      } else {
        const res = await createQuote(payload)
        setSaved(true)
        navigate(`/quotes/${res.data.id}/`)
      }
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Unable to save quote. Try again.'))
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

  if (loadError || (isEdit && !loaded)) {
    return (
      <LoadError message={loadError ?? 'Failed to load form data.'}>
        <Link to={listPath('/quotes/')} className={btnSecondary}>
          Back to Quotes
        </Link>
      </LoadError>
    )
  }

  if (isEdit && lockedNotes.length > 0) {
    return (
      <div className="max-w-3xl mx-auto space-y-6">
        <PageHeader
          title={`Quote #${id}`}
          description="Editing locked"
          leading={
            <Link to={`/quotes/${id}/`} className={btnSecondary}>
              Back to Quote
            </Link>
          }
        />
        <div
          role="alert"
          className="bg-quotex-surface border border-quotex-border rounded-xl p-6 space-y-4"
        >
          <p className="text-quotex-text font-medium">
            This quote is locked for editing because it has a delivery note. Delete the delivery
            note first to unlock it.
          </p>
          <div className="flex flex-wrap gap-2">
            {lockedNotes.map((dn) => (
              <Link
                key={dn.id}
                to={`/delivery-notes/${dn.id}/`}
                className={btnPrimary}
              >
                {dn.delivery_number} →
              </Link>
            ))}
            <Link to={`/quotes/${id}/`} className={btnSecondary}>
              View Quote
            </Link>
          </div>
        </div>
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
            to={listPath('/quotes/')}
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
        <form onSubmit={onSubmit} noValidate className="space-y-8">
          <QuoteFormMeta
            customerLabel={customerLabel}
            taxProfileId={taxProfileId}
            companyId={companyId}
            options={options}
            companyFallback={companyFallback}
            taxFallback={taxFallback}
            taxRateWarning={taxRateWarning}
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
            <Link to={listPath('/quotes/')} className={btnSecondary}>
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
        formErrors={customerFormErrors}
        saving={customerSaving}
        onSubmit={onCreateCustomer}
      />
      <CompanyFormDialog
        open={companyCreateOpen}
        editing={null}
        form={companyForm}
        formErrors={companyFormErrors}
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

      {removeKey ? (
        <ConfirmDialog
          open
          title="Remove Item"
          confirmLabel="Remove"
          onConfirm={() => removeItem(removeKey)}
          onCancel={() => setRemoveKey(null)}
        >
          <p>Are you sure you want to remove this item from your quote?</p>
        </ConfirmDialog>
      ) : null}
      {guard.asking ? (
        <ConfirmDialog
          open
          title="Discard unsaved changes?"
          confirmLabel="Discard changes"
          cancelLabel="Keep editing"
          onConfirm={guard.leave}
          onCancel={guard.stay}
        >
          Your changes to this quote have not been saved.
        </ConfirmDialog>
      ) : null}
    </div>
  )
}
