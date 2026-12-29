import { useEffect, useMemo, useState, type FormEvent } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { createCompany } from '../api/companies'
import { createCustomer } from '../api/customers'
import type { Product } from '../api/products'
import {
  createQuote,
  fetchQuote,
  fetchQuoteCopy,
  fetchQuoteFormOptions,
  updateQuote,
  type DiscountType,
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
import { ProductFormDialog } from '../features/products/components/ProductFormDialog'
import { useLeaveGuard } from '../features/pdf/editor/useLeaveGuard'
import CustomerSelectModal from '../features/quotes/components/CustomerSelectModal'
import ProductSelectModal from '../features/quotes/components/ProductSelectModal'
import { QuoteFormMeta } from '../features/quotes/components/QuoteFormMeta'
import { QuoteItemsEditor } from '../features/quotes/components/QuoteItemsEditor'
import {
  checkQuoteLine,
  newQuoteLine,
  type QuoteLineItem,
} from '../features/quotes/components/quoteLineItem'
import { basisPoints, quoteFigures } from '../features/quotes/components/quoteTotals'
import { TaxFormDialog } from '../features/taxes/components/TaxFormDialog'
import { apiErrorMessage, apiFieldErrors, type FieldErrors } from '../shared/apiError'
import { listPath } from '../shared/listParams'

const emptyTaxForm: TaxPayload = {
  name: '',
  percentage: '',
  description: '',
  is_active: true,
}

type LoadedTaxInfo = {
  profileId: string
  storedPercentage: number
}

/** Why a copied quote's company or tax could not be kept. */
const NO_NOTES = { company: null as string | null, tax: null as string | null }

function formatPct(pct: number): string {
  return String(Number(pct.toFixed(4)))
}

type Discount = { type: 'percent' | 'amount'; value: string }

const NO_DISCOUNT: Discount = { type: 'percent', value: '' }

/** The discount fields of a saved quote, as the form holds them. */
const discountOf = (quote: { discount_type: DiscountType; discount_value: string }): Discount =>
  quote.discount_type ? { type: quote.discount_type, value: quote.discount_value } : NO_DISCOUNT

function formSnapshot(
  customerId: number | null,
  companyId: string,
  taxProfileId: string,
  lineItems: QuoteLineItem[],
  discount: Discount,
) {
  return JSON.stringify({
    customerId,
    companyId,
    taxProfileId,
    discount: discount.value.trim() ? discount : null,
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
  const copyOf = !isEdit ? searchParams.get('duplicate') : null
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
    percentage: number
  } | null>(null)
  const [loadedTax, setLoadedTax] = useState<LoadedTaxInfo | null>(null)
  const [copyNotes, setCopyNotes] = useState(NO_NOTES)
  const [loadedUpdatedAt, setLoadedUpdatedAt] = useState<string | null>(null)
  const [lockedNotes, setLockedNotes] = useState<QuoteDetail['delivery_notes']>([])
  const [items, setItems] = useState<QuoteLineItem[]>([newQuoteLine()])
  const [discount, setDiscount] = useState(NO_DISCOUNT)
  // The saved quote's lines. Saving keeps their descriptions, so the form shows those.
  const [quoted, setQuoted] = useState<QuoteDetail['items']>([])
  const [savedSnapshot, setSavedSnapshot] = useState<string | null>(null)
  const [saved, setSaved] = useState(false)
  const [loading, setLoading] = useState(true)
  const [loaded, setLoaded] = useState(!isEdit)
  const [submitting, setSubmitting] = useState(false)
  const [loadError, setLoadError] = useState<string | null>(null)
  const toast = useToast()
  const [customerModal, setCustomerModal] = useState(false)
  const [productModalFor, setProductModalFor] = useState<string | null>(null)
  // The line that gets the product being added.
  const [productCreateFor, setProductCreateFor] = useState<string | null>(null)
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
      setQuoted([])
      setCopyNotes(NO_NOTES)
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
                description: it.product.description,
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
                  percentage: q.tax_profile.percentage,
                }
              : null,
          )
          setLoadedTax({
            profileId: nextTaxId,
            storedPercentage: q.effective_tax_rate_percentage,
          })
          setLoadedUpdatedAt(q.updated_at ?? null)
          setQuoted(q.items)
          setItems(nextItems)
          setDiscount(discountOf(q))
          setSavedSnapshot(
            formSnapshot(q.customer.id, nextCompanyId, nextTaxId, nextItems, discountOf(q)),
          )
          setLoaded(true)
        } else {
          const { defaults, customers } = optRes.data
          const copy = copyOf ? (await fetchQuoteCopy(Number(copyOf))).data : null
          if (cancelled) return
          const initialCustomer = copy
            ? copy.customer
            : (customers.find((c) => String(c.id) === preselectCustomerId) ?? null)
          const initialCompanyId = String((copy ?? defaults).company_profile ?? '')
          const initialTaxId = String((copy ?? defaults).tax_profile ?? '')
          const initialItems = copy
            ? copy.items.map((item) => ({
                ...newQuoteLine(),
                productId: item.product.id,
                productName: item.product.name,
                description: item.product.description,
                modelNumber: item.product.model_number,
                unitPrice: item.unit_price,
                costPrice: item.cost_price,
                quantity: String(item.quantity),
              }))
            : [newQuoteLine()]
          setCustomer(initialCustomer)
          setCompanyId(initialCompanyId)
          setTaxProfileId(initialTaxId)
          setCompanyFallback(null)
          setTaxFallback(null)
          setLoadedTax(
            copy && initialTaxId
              ? { profileId: initialTaxId, storedPercentage: copy.tax_percentage }
              : null,
          )
          setCopyNotes(copy ? { company: copy.company_note, tax: copy.tax_note } : NO_NOTES)
          setLoadedUpdatedAt(null)
          setItems(initialItems)
          const initialDiscount = copy ? discountOf(copy) : NO_DISCOUNT
          setDiscount(initialDiscount)
          setSavedSnapshot(
            formSnapshot(
              initialCustomer?.id ?? null,
              initialCompanyId,
              initialTaxId,
              initialItems,
              initialDiscount,
            ),
          )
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
  }, [id, preselectCustomerId, copyOf])

  const taxPercentage = useMemo(() => {
    if (!taxProfileId) return 0
    const active = options?.tax_profiles.find((x) => String(x.id) === taxProfileId)
    if (active) return active.percentage
    if (taxFallback && String(taxFallback.id) === taxProfileId) return taxFallback.percentage
    return 0
  }, [taxProfileId, options, taxFallback])

  const taxRateWarning = useMemo(() => {
    if (!loadedTax) return null
    if (
      taxProfileId === loadedTax.profileId &&
      basisPoints(taxPercentage) !== basisPoints(loadedTax.storedPercentage)
    ) {
      const [was, will] = [formatPct(loadedTax.storedPercentage), formatPct(taxPercentage)]
      return isEdit
        ? `This quote was saved with ${was}%. Saving will change it to ${will}%.`
        : `The copied quote used ${was}%. This one will use ${will}%.`
    }
    return null
  }, [isEdit, loadedTax, taxProfileId, taxPercentage])

  // Live figures match what will be saved, by the same strict parsing and rounding.
  const figures = useMemo(
    () => quoteFigures(items, discount.type, discount.value, basisPoints(taxPercentage)),
    [items, discount, taxPercentage],
  )

  const currentSnapshot = useMemo(
    () => formSnapshot(customer?.id ?? null, companyId, taxProfileId, items, discount),
    [customer?.id, companyId, taxProfileId, items, discount],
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

  function putProduct(key: string, product: QuoteProduct) {
    const saved = quoted.find((item) => item.product.id === product.id)
    updateItem(key, {
      productId: product.id,
      productName: product.name,
      description: saved ? saved.product.description : product.description,
      modelNumber: product.model_number || '',
      unitPrice: parseFloat(product.price || product.selling_price || '0').toFixed(2),
      costPrice: parseFloat(product.cost_price || '0').toFixed(2),
    })
  }

  function onSelectProduct(product: QuoteProduct) {
    if (!productModalFor) return
    putProduct(productModalFor, product)
    setProductModalFor(null)
  }

  function openCreateProduct() {
    setProductCreateFor(productModalFor)
    setProductModalFor(null)
  }

  function onProductCreated(product: Product) {
    if (productCreateFor) putProduct(productCreateFor, { ...product, price: product.selling_price })
    setProductCreateFor(null)
    const maker = product.manfacturer
    if (maker) {
      setOptions((prev) =>
        prev && !prev.manufacturers.includes(maker)
          ? { ...prev, manufacturers: [...prev.manufacturers, maker].sort() }
          : prev,
      )
    }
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
        percentage: taxForm.percentage,
        description: taxForm.description || '',
        is_active: taxForm.is_active,
      })
      const t = res.data
      setOptions((prev) =>
        prev
          ? {
              ...prev,
              tax_profiles: [
                { id: t.id, name: t.name, percentage: t.percentage },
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
    } else if (figures.discountError) {
      local.push(figures.discountError)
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
      discount_type: discount.value.trim() ? discount.type : '',
      discount_value: discount.value.trim(),
      items: validItems,
    }

    setSubmitting(true)
    try {
      if (isEdit && id) {
        await updateQuote(Number(id), payload)
        setSaved(true)
        toast.success('Quote updated.')
        navigate(`/quotes/${id}/`)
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
        description={
          isEdit
            ? 'Update quote details and items'
            : copyOf
              ? `A copy of quote #${copyOf}. Nothing is saved until you create it.`
              : 'Create a new quote for your customer'
        }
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
            companyNote={companyId ? null : copyNotes.company}
            taxNote={taxProfileId ? null : copyNotes.tax}
            onCustomerClick={() => setCustomerModal(true)}
            onTaxProfileChange={setTaxProfileId}
            onCompanyChange={setCompanyId}
            onCreateCustomer={openCreateCustomer}
            onCreateTax={openCreateTax}
            onCreateCompany={openCreateCompany}
          />

          <QuoteItemsEditor
            items={items}
            figures={figures}
            discountType={discount.type}
            discountValue={discount.value}
            onDiscountChange={(type, value) => setDiscount({ type, value })}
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
        onCreateNew={openCreateProduct}
      />
      <ProductFormDialog
        open={productCreateFor != null}
        onClose={() => setProductCreateFor(null)}
        onCreated={onProductCreated}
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
