import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import {
  createCustomer,
  deleteCustomer,
  fetchCustomers,
  updateCustomer,
  type Customer,
  type CustomerListResponse,
} from '../api/customers'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageHeader } from '../components/ui/PageHeader'
import { Pagination } from '../components/ui/Pagination'
import { Panel } from '../components/ui/Panel'
import { btnPrimary, btnSecondary, inputClass } from '../components/ui/classes'
import { CustomerFormDialog } from '../features/customers/components/CustomerFormDialog'
import { CustomerTable } from '../features/customers/components/CustomerTable'
import { apiErrorMessage } from '../shared/apiError'
import { useToast } from '../components/ui/ToastProvider'

const emptyPage: CustomerListResponse = {
  count: 0,
  page: 1,
  num_pages: 1,
  page_size: 8,
  has_next: false,
  has_previous: false,
  start_index: 0,
  end_index: 0,
  results: [],
}

export default function CustomersPage() {
  const toast = useToast()
  const [data, setData] = useState<CustomerListResponse>(emptyPage)
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const [searchInput, setSearchInput] = useState('')
  const [ordering, setOrdering] = useState('name')
  const [editingCustomer, setEditingCustomer] = useState<Customer | null>(null)
  const appliedSearchRef = useRef('')
  const [loading, setLoading] = useState(true)
  const [formOpen, setFormOpen] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [saving, setSaving] = useState(false)
  const [deletingId, setDeletingId] = useState<number | null>(null)
  const [pendingDelete, setPendingDelete] = useState<Customer | null>(null)
  const loadSeq = useRef(0)

  const load = useCallback(async () => {
    const seq = ++loadSeq.current
    setLoading(true)
    try {
      const res = await fetchCustomers({
        page,
        search: search || undefined,
        ordering,
      })
      if (seq !== loadSeq.current) return
      setData(res.data)
    } catch (err) {
      if (seq !== loadSeq.current) return
      toast.error(apiErrorMessage(err, 'Failed to load customers.'))
      setData(emptyPage)
    } finally {
      if (seq === loadSeq.current) setLoading(false)
    }
  }, [page, search, ordering, toast])

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (!cancelled) void load()
    })
    return () => {
      cancelled = true
    }
  }, [load])

  // Debounced live search: apply the query 350ms after typing stops.
  useEffect(() => {
    const t = setTimeout(() => {
      const q = searchInput.trim()
      if (q !== appliedSearchRef.current) {
        appliedSearchRef.current = q
        setPage(1)
        setSearch(q)
      }
    }, 350)
    return () => clearTimeout(t)
  }, [searchInput])

  function applySearch(q: string) {
    appliedSearchRef.current = q
    setSearch(q)
    setPage(1)
  }

  function openDialog() {
    setFormError(null)
    setName('')
    setPhone('')
    setEditingCustomer(null)
    setFormOpen(true)
  }

  function openEditDialog(customer: Customer) {
    setFormError(null)
    setName(customer.name)
    setPhone(customer.phone ?? '')
    setEditingCustomer(customer)
    setFormOpen(true)
  }

  function closeDialog() {
    setFormOpen(false)
    setEditingCustomer(null)
  }

  function onSearchSubmit(e: FormEvent) {
    e.preventDefault()
    applySearch(searchInput.trim())
  }

  function onSort(key: 'name' | 'phone') {
    setOrdering((prev) => {
      const base = prev.replace('-', '')
      if (base === key) return prev.startsWith('-') ? key : `-${key}`
      return key
    })
    setPage(1)
  }

  async function onCreate(e: FormEvent) {
    e.preventDefault()
    setFormError(null)
    setSaving(true)
    const customer = editingCustomer
    try {
      if (customer) {
        await updateCustomer(customer.id, { name, phone: phone || undefined })
      } else {
        await createCustomer({ name, phone: phone || undefined })
      }
      closeDialog()
      if (customer) {
        // Keep current page/search/sort and refresh in place.
        await load()
      } else {
        const wasDefaultView = page === 1 && !search
        applySearch('')
        setSearchInput('')
        if (wasDefaultView) await load()
      }
    } catch (err) {
      setFormError(apiErrorMessage(err, customer ? 'Failed to update customer.' : 'Failed to add customer.'))
    } finally {
      setSaving(false)
    }
  }

  async function confirmDelete() {
    if (!pendingDelete) return
    const customer = pendingDelete
    setDeletingId(customer.id)
    try {
      await deleteCustomer(customer.id)
      toast.success('Customer deleted successfully.')
      setPendingDelete(null)
      await load()
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to delete customer.'))
      setPendingDelete(null)
    } finally {
      setDeletingId(null)
    }
  }

  return (
    <div className="space-y-8">
      <PageHeader
        title="Customer Management"
        description="Manage your client relationships and contact information"
      >
        <button
          type="button"
          onClick={openDialog}
          className={`${btnPrimary} flex items-center space-x-2`}
        >
          <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M12 4v16m8-8H4" />
          </svg>
          <span>Add Customer</span>
        </button>
      </PageHeader>

      <CustomerFormDialog
        open={formOpen}
        onClose={closeDialog}
        name={name}
        phone={phone}
        onNameChange={setName}
        onPhoneChange={setPhone}
        formError={formError}
        saving={saving}
        onSubmit={onCreate}
        mode={editingCustomer ? 'edit' : 'create'}
      />

      <ConfirmDialog
        open={pendingDelete != null}
        title="Delete Customer"
        confirmLabel="Delete"
        busy={deletingId != null}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setPendingDelete(null)}
      >
        Are you sure you want to delete {pendingDelete?.name}? This action cannot be undone.
      </ConfirmDialog>

      <Panel
        header={
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
            <h2 className="text-lg font-semibold text-quotex-text">Customer Directory</h2>
            <div className="flex items-center gap-3">
              <form onSubmit={onSearchSubmit} className="flex items-center gap-2">
                <input
                  type="search"
                  value={searchInput}
                  onChange={(e) => setSearchInput(e.target.value)}
                  placeholder="Search name or phone"
                  className={inputClass}
                />
                <button
                  type="submit"
                  className={`${btnSecondary} btn-sm`}
                >
                  Search
                </button>
              </form>
              <span className="bg-quotex-bg px-3 py-1 rounded-full text-sm text-quotex-text-muted">
                {data.count} Customers
              </span>
            </div>
          </div>
        }
      >
        <CustomerTable
          customers={data.results}
          loading={loading}
          search={search}
          deletingId={deletingId}
          ordering={ordering}
          onSort={onSort}
          onEdit={openEditDialog}
          onDelete={setPendingDelete}
          onAdd={openDialog}
        />

        <Pagination
          page={data.page}
          numPages={data.num_pages}
          hasPrevious={data.has_previous}
          hasNext={data.has_next}
          onPageChange={setPage}
          startIndex={data.start_index}
          endIndex={data.end_index}
          count={data.count}
        />
      </Panel>
    </div>
  )
}
