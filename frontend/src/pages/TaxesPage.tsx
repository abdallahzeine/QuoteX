import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import {
  createTax,
  deleteTax,
  fetchTaxes,
  toggleTaxActive,
  updateTax,
  type Tax,
  type TaxListResponse,
  type TaxPayload,
} from '../api/taxes'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageHeader } from '../components/ui/PageHeader'
import { Pagination } from '../components/ui/Pagination'
import { Panel } from '../components/ui/Panel'
import { btnPrimary, btnSecondary, inputClass } from '../components/ui/classes'
import { TaxFormDialog } from '../features/taxes/components/TaxFormDialog'
import { TaxTable } from '../features/taxes/components/TaxTable'
import { apiErrorMessage, apiFieldErrors, type FieldErrors } from '../shared/apiError'
import { useListParams, useSearchBox } from '../shared/listParams'
import { useToast } from '../components/ui/ToastProvider'

const emptyForm: TaxPayload = {
  name: '',
  percentage: '',
  description: '',
  is_active: true,
}

export default function TaxesPage() {
  const toast = useToast()
  const { get, page, update } = useListParams()
  const q = get('q')
  const [searchInput, setSearchInput] = useSearchBox(q, (next) => update({ q: next }))
  const [data, setData] = useState<TaxListResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)

  const [addOpen, setAddOpen] = useState(false)
  const [editOpen, setEditOpen] = useState(false)
  const [editId, setEditId] = useState<number | null>(null)
  const [form, setForm] = useState<TaxPayload>(emptyForm)
  const [formErrors, setFormErrors] = useState<FieldErrors>({})
  const [submitting, setSubmitting] = useState(false)
  const [pendingDelete, setPendingDelete] = useState<Tax | null>(null)
  const [deleteError, setDeleteError] = useState<string | null>(null)
  const loadSeq = useRef(0)

  const load = useCallback(async () => {
    const seq = ++loadSeq.current
    setLoading(true)
    setError(null)
    try {
      const res = await fetchTaxes({ page, q })
      if (seq !== loadSeq.current) return
      setData(res.data)
    } catch (err) {
      if (seq !== loadSeq.current) return
      setError(apiErrorMessage(err, 'Failed to load tax profiles.'))
      setData(null)
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [page, q])

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (!cancelled) void load()
    })
    return () => {
      cancelled = true
    }
  }, [load])

  function openAdd() {
    setForm(emptyForm)
    setFormErrors({})
    setAddOpen(true)
  }

  function openEdit(tax: Tax) {
    setEditId(tax.id)
    setForm({
      name: tax.name,
      percentage: String(tax.percentage),
      description: tax.description || '',
      is_active: tax.is_active,
    })
    setFormErrors({})
    setEditOpen(true)
  }

  function closeAdd() {
    setAddOpen(false)
  }

  function closeEdit() {
    setEditOpen(false)
    setEditId(null)
  }

  async function onSubmitAdd(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setFormErrors({})
    try {
      await createTax({
        name: form.name,
        percentage: form.percentage,
        description: form.description || '',
        is_active: form.is_active,
      })
      toast.success('Tax profile created.')
      closeAdd()
      if (page === 1) await load()
      else update({ page: 1 })
    } catch (err) {
      setFormErrors(apiFieldErrors(err, 'Failed to create tax profile.'))
    } finally {
      setSubmitting(false)
    }
  }

  async function onSubmitEdit(e: FormEvent) {
    e.preventDefault()
    if (editId == null) return
    setSubmitting(true)
    setFormErrors({})
    try {
      await updateTax(editId, {
        name: form.name,
        percentage: form.percentage,
        description: form.description || '',
        is_active: form.is_active,
      })
      toast.success('Tax profile updated.')
      closeEdit()
      await load()
    } catch (err) {
      setFormErrors(apiFieldErrors(err, 'Failed to update tax profile.'))
    } finally {
      setSubmitting(false)
    }
  }

  async function onToggle(tax: Tax) {
    setBusyId(tax.id)
    try {
      await toggleTaxActive(tax.id)
      await load()
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to toggle tax profile.'))
    } finally {
      setBusyId(null)
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return
    const tax = pendingDelete
    setBusyId(tax.id)
    setDeleteError(null)
    try {
      await deleteTax(tax.id)
      toast.success('Tax profile deleted.')
      setPendingDelete(null)
      await load()
    } catch (err) {
      setDeleteError(apiErrorMessage(err, 'Failed to delete tax profile.'))
    } finally {
      setBusyId(null)
    }
  }

  function onSearch(e: FormEvent) {
    e.preventDefault()
    update({ q: searchInput.trim() })
  }

  const results = data?.results ?? []
  const count = data?.count ?? 0

  return (
    <div className="space-y-8">
      <PageHeader
        title="Tax Profiles Management"
        description="Configure tax rates and manage taxation policies"
      >
        <button
          type="button"
          onClick={openAdd}
          className={`${btnPrimary} flex items-center space-x-2`}
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4v16m8-8H4" />
          </svg>
          <span>Add Tax Profile</span>
        </button>
      </PageHeader>

      <form onSubmit={onSearch} className="flex flex-col sm:flex-row gap-3">
        <input
          type="search"
          value={searchInput}
          onChange={(e) => setSearchInput(e.target.value)}
          placeholder="Search tax profiles…"
          className={inputClass}
        />
        <button
          type="submit"
          className={btnSecondary}
        >
          Search
        </button>
      </form>

      <TaxFormDialog
        open={addOpen}
        mode="add"
        form={form}
        setForm={setForm}
        formErrors={formErrors}
        submitting={submitting}
        onSubmit={onSubmitAdd}
        onClose={closeAdd}
      />

      <TaxFormDialog
        open={editOpen}
        mode="edit"
        form={form}
        setForm={setForm}
        formErrors={formErrors}
        submitting={submitting}
        onSubmit={onSubmitEdit}
        onClose={closeEdit}
      />

      <ConfirmDialog
        open={pendingDelete != null}
        title="Delete Tax Profile"
        confirmLabel="Delete"
        busy={busyId != null && pendingDelete != null}
        error={deleteError}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setPendingDelete(null)}
      >
        Are you sure you want to delete {pendingDelete?.name}? This action cannot be undone.
      </ConfirmDialog>

      <Panel
        header={
          <div className="flex items-center justify-between">
            <h2 className="text-lg font-semibold text-quotex-text">Tax Profiles</h2>
            <div className="flex items-center space-x-2 text-sm text-quotex-text-muted">
              <span className="bg-quotex-bg px-3 py-1 rounded-full">{count} Profiles</span>
            </div>
          </div>
        }
      >
        <TaxTable
          taxes={results}
          loading={loading}
          error={error}
          q={q}
          busyId={busyId}
          onRetry={() => void load()}
          onAdd={openAdd}
          onEdit={openEdit}
          onToggle={(tax) => void onToggle(tax)}
          onDelete={(tax) => {
            setDeleteError(null)
            setPendingDelete(tax)
          }}
        />

        {data && (
          <Pagination
            page={data.page}
            numPages={data.num_pages}
            hasPrevious={data.has_previous}
            hasNext={data.has_next}
            onPageChange={(next) => update({ page: next })}
            startIndex={data.start_index}
            endIndex={data.end_index}
            count={data.count}
          />
        )}
      </Panel>
    </div>
  )
}
