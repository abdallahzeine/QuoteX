import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import { isAxiosError } from 'axios'
import { useNavigate, useSearchParams } from 'react-router-dom'
import {
  createCompany,
  deleteCompany,
  getCompany,
  listCompanies,
  updateCompany,
  type Company,
  type CompanyDeleteRestriction,
  type CompanyListResponse,
} from '../api/companies'
import { AsyncState } from '../components/ui/AsyncState'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageHeader } from '../components/ui/PageHeader'
import { Pagination } from '../components/ui/Pagination'
import { Panel } from '../components/ui/Panel'
import { btnPrimary } from '../components/ui/classes'
import { CompanyFilters } from '../features/companies/components/CompanyFilters'
import { CompanyFormDialog } from '../features/companies/components/CompanyFormDialog'
import {
  companyFormFromCompany,
  companyFormToPayload,
  emptyCompanyForm,
  type CompanyFormState,
} from '../features/companies/components/companyForm'
import { CompanyGrid } from '../features/companies/components/CompanyGrid'
import { apiErrorMessage } from '../shared/apiError'

export default function CompaniesPage() {
  const navigate = useNavigate()
  const [searchParams, setSearchParams] = useSearchParams()
  const [list, setList] = useState<CompanyListResponse | null>(null)
  const [q, setQ] = useState('')
  const [qDebounced, setQDebounced] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [page, setPage] = useState(1)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Company | null>(null)
  const [form, setForm] = useState<CompanyFormState>(emptyCompanyForm)
  const [formError, setFormError] = useState<string | null>(null)
  const [saving, setSaving] = useState(false)

  const [deleteTarget, setDeleteTarget] = useState<Company | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  // Second-stage confirmation when the company has linked documents.
  const [restrictedTarget, setRestrictedTarget] = useState<Company | null>(null)
  const [restriction, setRestriction] = useState<CompanyDeleteRestriction | null>(null)
  const [forceDeleting, setForceDeleting] = useState(false)
  const [forceDeleteError, setForceDeleteError] = useState<string | null>(null)
  const loadSeq = useRef(0)

  // Deep links from the company stats page: ?edit=<id> / ?delete=<id>
  // open the matching dialog once the company is fetched.
  useEffect(() => {
    const editId = searchParams.get('edit')
    const deleteId = searchParams.get('delete')
    if (!editId && !deleteId) return
    const id = Number(editId ?? deleteId)
    if (!Number.isInteger(id) || id <= 0) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      getCompany(id)
        .then(({ data }) => {
          if (cancelled) return
          if (editId) {
            openEdit(data)
          } else {
            setDeleteError(null)
            setDeleteTarget(data)
          }
        })
        .catch(() => {
          // Fall back to the plain list if the company is gone.
        })
        .finally(() => {
          if (!cancelled) setSearchParams({}, { replace: true })
        })
    })
    return () => {
      cancelled = true
    }
  }, [searchParams, setSearchParams])

  useEffect(() => {
    const t = setTimeout(() => {
      setQDebounced(q)
      setPage(1)
    }, 300)
    return () => clearTimeout(t)
  }, [q])

  const load = useCallback(async () => {
    const seq = ++loadSeq.current
    setLoading(true)
    setError(null)
    try {
      const { data } = await listCompanies({
        q: qDebounced,
        status_filter: statusFilter,
        page,
      })
      if (seq !== loadSeq.current) return
      setList(data)
    } catch (err) {
      if (seq !== loadSeq.current) return
      setError(apiErrorMessage(err, 'Failed to load companies.'))
      setList(null)
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [qDebounced, statusFilter, page])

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
    setEditing(null)
    setForm(emptyCompanyForm())
    setFormError(null)
    setFormOpen(true)
  }

  function openEdit(company: Company) {
    setEditing(company)
    setForm(companyFormFromCompany(company))
    setFormError(null)
    setFormOpen(true)
  }

  function closeForm() {
    setFormOpen(false)
    setEditing(null)
    setFormError(null)
  }

  function setField<K extends keyof CompanyFormState>(key: K, value: CompanyFormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    setSaving(true)
    try {
      const payload = companyFormToPayload(form)
      if (editing) await updateCompany(editing.id, payload)
      else await createCompany(payload)
      closeForm()
      await load()
    } catch (err) {
      setFormError(apiErrorMessage(err, 'Please correct the errors below.'))
    } finally {
      setSaving(false)
    }
  }

  async function confirmDelete() {
    if (!deleteTarget) return
    setDeleting(true)
    setDeleteError(null)
    try {
      await deleteCompany(deleteTarget.id)
      setDeleteTarget(null)
      await load()
    } catch (err) {
      // Company has linked documents -> hand over to the force-delete dialog
      // showing stats about what is attached to it.
      if (isAxiosError<CompanyDeleteRestriction>(err) && err.response?.data?.code === 'restricted') {
        setRestriction(err.response.data)
        setRestrictedTarget(deleteTarget)
        setDeleteTarget(null)
        return
      }
      setDeleteError(apiErrorMessage(err, 'Failed to delete company.'))
    } finally {
      setDeleting(false)
    }
  }

  async function confirmForceDelete() {
    if (!restrictedTarget) return
    setForceDeleting(true)
    setForceDeleteError(null)
    try {
      await deleteCompany(restrictedTarget.id, { force: true })
      setRestrictedTarget(null)
      setRestriction(null)
      await load()
    } catch (err) {
      setForceDeleteError(apiErrorMessage(err, 'Failed to delete company.'))
    } finally {
      setForceDeleting(false)
    }
  }

  const companies = list?.results ?? []
  const count = list?.count ?? 0

  return (
    <div className="space-y-8">
      <PageHeader
        title="Company Management"
        description="Manage your company profiles and business information"
      >
        <button
          type="button"
          className={btnPrimary}
          onClick={openAdd}
        >
          <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4v16m8-8H4" />
          </svg>
          Add Company
        </button>
      </PageHeader>

      <Panel padded>
        <CompanyFilters
          q={q}
          statusFilter={statusFilter}
          count={count}
          onQChange={setQ}
          onStatusFilterChange={(value) => {
            setStatusFilter(value)
            setPage(1)
          }}
        />
      </Panel>

      <div className="space-y-6">
        <AsyncState
          loading={loading}
          error={error}
          empty={!loading && !error && companies.length === 0}
          loadingLabel="Loading companies…"
          onRetry={() => void load()}
          emptyContent={
            <div className="text-center py-4">
              <div className="mx-auto w-24 h-24 text-quotex-text-muted mb-6">
                <svg className="w-full h-full" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth="1"
                    d="M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-2m-14 0h2m-2 0h-2m28 0h2a2 2 0 002-2V9a2 2 0 00-2-2M9 7h6m-6 4h6m-6 4h6"
                  />
                </svg>
              </div>
              <h3 className="text-lg font-medium text-quotex-text mb-2">No Companies Found</h3>
              <p className="text-quotex-text-muted mb-6">
                Get started by adding your first company profile.
              </p>
              <button
                type="button"
                className={btnPrimary}
                onClick={openAdd}
              >
                Add Your First Company
              </button>
            </div>
          }
        >
          <div className="flex items-center gap-2 text-sm text-quotex-text-muted mb-4">
            <span className="badge border-quotex-border text-quotex-text">{count} Companies</span>
          </div>
          <CompanyGrid
            companies={companies}
            onEdit={openEdit}
            onDelete={(company) => {
              setDeleteError(null)
              setDeleteTarget(company)
            }}
            onView={(company) => navigate(`/companies/${company.id}/`)}
          />
          {list && (
            <Pagination
              page={list.page}
              numPages={list.num_pages}
              hasPrevious={list.has_previous}
              hasNext={list.has_next}
              onPageChange={setPage}
              startIndex={list.start_index}
              endIndex={list.end_index}
              count={list.count}
            />
          )}
        </AsyncState>
      </div>

      <CompanyFormDialog
        open={formOpen}
        editing={editing}
        form={form}
        formError={formError}
        saving={saving}
        onClose={closeForm}
        onSubmit={onSubmit}
        onFieldChange={setField}
      />

      <ConfirmDialog
        open={!!restrictedTarget}
        title="Linked Documents Found"
        confirmLabel="Delete Completely"
        busy={forceDeleting}
        error={forceDeleteError}
        onConfirm={() => void confirmForceDelete()}
        onCancel={() => !forceDeleting && (setRestrictedTarget(null), setRestriction(null))}
      >
        <div className="space-y-4">
          <p className="text-quotex-text">
            <strong className="text-quotex-error">{restrictedTarget?.name}</strong> is linked to{' '}
            <strong>{(restriction?.stats.quotes ?? 0) +
              (restriction?.stats.sales_orders ?? 0) +
              (restriction?.stats.invoices ?? 0)}{' '}</strong>
            document(s). Deleting the company will remove its profile from these documents.
          </p>
          <div className="grid grid-cols-3 gap-3">
            <div className="rounded-lg border border-quotex-border bg-quotex-bg p-3 text-center">
              <div className="text-2xl font-bold text-quotex-text">{restriction?.stats.quotes ?? 0}</div>
              <div className="text-xs text-quotex-text-muted mt-1">Quotes</div>
            </div>
            <div className="rounded-lg border border-quotex-border bg-quotex-bg p-3 text-center">
              <div className="text-2xl font-bold text-quotex-text">{restriction?.stats.sales_orders ?? 0}</div>
              <div className="text-xs text-quotex-text-muted mt-1">Sales Orders</div>
            </div>
            <div className="rounded-lg border border-quotex-border bg-quotex-bg p-3 text-center">
              <div className="text-2xl font-bold text-quotex-text">{restriction?.stats.invoices ?? 0}</div>
              <div className="text-xs text-quotex-text-muted mt-1">Invoices</div>
            </div>
          </div>
          <p className="text-sm text-quotex-text-muted">
            This action cannot be undone. The company profile will be permanently deleted and
            removed from all linked documents.
          </p>
        </div>
      </ConfirmDialog>

      <ConfirmDialog
        open={!!deleteTarget}
        title="Confirm Delete"
        confirmLabel="Delete Company"
        busy={deleting}
        error={deleteError}
        onConfirm={() => void confirmDelete()}
        onCancel={() => !deleting && setDeleteTarget(null)}
      >
        <div className="space-y-1">
          <p className="text-quotex-text">
            Are you sure you want to delete{' '}
            <strong className="text-quotex-error">{deleteTarget?.name}</strong>?
          </p>
          <p className="text-sm text-quotex-text-muted">
            This action cannot be undone and will remove all associated data.
          </p>
        </div>
      </ConfirmDialog>
    </div>
  )
}
