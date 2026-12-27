import { useEffect, useState, type FormEvent } from 'react'
import { isAxiosError } from 'axios'
import { Link, useNavigate, useParams } from 'react-router-dom'
import {
  deleteCustomer,
  getCustomerProfile,
  updateCustomer,
  type CustomerProfile,
} from '../api/customers'
import { AsyncState } from '../components/ui/AsyncState'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { LoadError } from '../components/ui/LoadError'
import { PageHeader } from '../components/ui/PageHeader'
import { Panel } from '../components/ui/Panel'
import {
  btnDanger,
  btnSecondary,
} from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
import { CustomerDocuments } from '../features/customers/components/CustomerDocuments'
import { CustomerFormDialog } from '../features/customers/components/CustomerFormDialog'
import { apiErrorMessage, apiFieldErrors, type FieldErrors } from '../shared/apiError'
import { listPath } from '../shared/listParams'
import { formatDate, formatMoney } from '../shared/format'

function profileLoadError(err: unknown) {
  if (isAxiosError(err) && err.response?.status === 404)
    return 'Customer not found.'
  return apiErrorMessage(err, 'Failed to load customer.')
}

function StatCard({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="bg-quotex-surface border border-quotex-border rounded-xl shadow-lg p-5">
      <div className="text-sm text-quotex-text-muted mb-2">{label}</div>
      <div className="text-3xl font-bold text-quotex-accent">{value}</div>
      <div className="text-xs text-quotex-text-muted mt-2">{note}</div>
    </div>
  )
}

function InfoRow({ label, value }: { label: string; value?: string | null }) {
  return (
    <div className="flex justify-between gap-4 py-2 border-b border-quotex-border last:border-0">
      <span className="text-sm text-quotex-text-muted shrink-0">{label}</span>
      <span className="text-sm text-quotex-text text-right break-words">
        {value || '—'}
      </span>
    </div>
  )
}

export default function CustomerDetailPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const toast = useToast()

  const [profile, setProfile] = useState<CustomerProfile | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  // Edit dialog
  const [editOpen, setEditOpen] = useState(false)
  const [name, setName] = useState('')
  const [phone, setPhone] = useState('')
  const [editSaving, setEditSaving] = useState(false)
  const [formErrors, setFormErrors] = useState<FieldErrors>({})

  // Delete dialog
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [deleteSaving, setDeleteSaving] = useState(false)
  const [deleteError, setDeleteError] = useState<string | null>(null)

  useEffect(() => {
    if (!id) return
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setError(null)
      getCustomerProfile(Number(id))
        .then((res) => {
          if (!cancelled) setProfile(res.data)
        })
        .catch((err: unknown) => {
          if (cancelled) return
          const message = profileLoadError(err)
          setError(message)
          toast.error(message)
        })
        .finally(() => {
          if (!cancelled) setLoading(false)
        })
    })
    return () => {
      cancelled = true
    }
  }, [id, toast])

  function openEdit() {
    if (!profile) return
    setFormErrors({})
    setName(profile.customer.name)
    setPhone(profile.customer.phone ?? '')
    setEditOpen(true)
  }

  async function onEditSubmit(e: FormEvent) {
    e.preventDefault()
    if (!profile) return
    setEditSaving(true)
    setFormErrors({})
    try {
      const res = await updateCustomer(profile.customer.id, {
        name: name.trim(),
        phone: phone || undefined,
      })
      setProfile((prev) =>
        prev ? { ...prev, customer: res.data } : prev,
      )
      setEditOpen(false)
      toast.success('Customer updated.')
    } catch (err) {
      setFormErrors(apiFieldErrors(err, 'Failed to update customer.'))
    } finally {
      setEditSaving(false)
    }
  }

  async function confirmDelete() {
    if (!profile) return
    setDeleteSaving(true)
    setDeleteError(null)
    try {
      await deleteCustomer(profile.customer.id)
      toast.success('Customer deleted.')
      setDeleteOpen(false)
      navigate(listPath('/customers/'))
    } catch (err) {
      const message = apiErrorMessage(
        err,
        'Failed to delete customer.',
      )
      setDeleteError(message)
    } finally {
      setDeleteSaving(false)
    }
  }

  if (loading) {
    return <AsyncState loading>{null}</AsyncState>
  }

  if (error || !profile) {
    return (
      <LoadError message={error ?? 'Customer not found.'}>
        <Link to={listPath('/customers/')} className={btnSecondary}>
          Back to Customers
        </Link>
      </LoadError>
    )
  }

  const { customer, stats, documents } = profile

  return (
    <div className="space-y-8">
      <PageHeader
        title={customer.name}
        description="Customer profile and related documents"
        leading={
          <Link
            to={listPath('/customers/')}
            className="btn btn-circle btn-ghost hover:bg-quotex-bg"
            aria-label="Back to customers"
          >
            <svg
              className="w-5 h-5"
              fill="none"
              stroke="currentColor"
              viewBox="0 0 24 24"
            >
              <path
                strokeLinecap="round"
                strokeLinejoin="round"
                strokeWidth="2"
                d="M15 19l-7-7 7-7"
              />
            </svg>
          </Link>
        }
      >
        <button type="button" className={btnSecondary} onClick={openEdit}>
          <svg
            className="w-4 h-4 mr-1"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="2"
              d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z"
            />
          </svg>
          Edit
        </button>
        <button
          type="button"
          className={btnDanger}
          onClick={() => {
            setDeleteError(null)
            setDeleteOpen(true)
          }}
        >
          <svg
            className="w-4 h-4 mr-1"
            fill="none"
            stroke="currentColor"
            viewBox="0 0 24 24"
          >
            <path
              strokeLinecap="round"
              strokeLinejoin="round"
              strokeWidth="2"
              d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16"
            />
          </svg>
          Delete
        </button>
      </PageHeader>

      {/* Identity banner */}
      <div className="flex items-center gap-4">
        <div className="avatar placeholder">
          <div className="bg-primary text-quotex-surface rounded-full w-16 h-16">
            <span className="text-2xl font-bold">
              {customer.name.charAt(0).toUpperCase()}
            </span>
          </div>
        </div>
        <div className="min-w-0">
          <div className="text-lg font-semibold text-quotex-text">
            {customer.name}
          </div>
          <div className="text-sm text-quotex-text-muted">
            Customer ID: #{customer.id}
          </div>
          {stats.last_activity ? (
            <div className="text-sm text-quotex-text-muted">
              Last activity {formatDate(stats.last_activity, 'long')}
            </div>
          ) : null}
        </div>
      </div>

      {/* Stats */}
      <div className="grid gap-4 sm:grid-cols-2">
        <StatCard
          label="Total Documents"
          value={String(stats.total_documents)}
          note={`${stats.quotes.count} quotes · ${stats.delivery_notes.count} deliveries`}
        />
        <StatCard
          label="Quoted Value"
          value={`$${formatMoney(stats.quotes.total)}`}
          note={`${stats.quotes.count} quotes`}
        />
      </div>

      {/* Profile details and document summary */}
      <div className="grid gap-6 lg:grid-cols-2 items-start">
        <Panel
          header={
            <h2 className="font-bold text-quotex-text">Contact Information</h2>
          }
        >
          <div className="p-6">
            <InfoRow label="Name" value={customer.name} />
            <InfoRow
              label="Phone"
              value={customer.phone || null}
            />
            <InfoRow
              label="Customer Since"
              value={
                stats.first_activity
                  ? formatDate(stats.first_activity, 'long')
                  : null
              }
            />
            <InfoRow
              label="Last Activity"
              value={
                stats.last_activity
                  ? formatDate(stats.last_activity, 'long')
                  : null
              }
            />
          </div>
        </Panel>

        <Panel
          header={
            <div className="flex items-center justify-between gap-3">
              <h2 className="font-bold text-quotex-text">Document Summary</h2>
              <Link
                to={`/quotes/add/?customer=${customer.id}`}
                className="btn btn-xs bg-quotex-primary/10 text-quotex-primary hover:bg-quotex-primary hover:text-quotex-surface border-0"
              >
                + New Quote
              </Link>
            </div>
          }
        >
          <div className="p-6 space-y-2">
            <InfoRow
              label="Quotes"
              value={`${stats.quotes.count} · $${formatMoney(stats.quotes.total)}`}
            />
            <InfoRow
              label="Delivery Notes"
              value={`${stats.delivery_notes.count} (${stats.delivery_notes.delivered} delivered)`}
            />
          </div>
        </Panel>
      </div>

      {/* Related documents */}
      <CustomerDocuments documents={documents} />

      {/* Edit dialog (reuses the shared customer form) */}
      <CustomerFormDialog
        open={editOpen}
        onClose={() => setEditOpen(false)}
        name={name}
        phone={phone}
        onNameChange={setName}
        onPhoneChange={setPhone}
        formErrors={formErrors}
        saving={editSaving}
        onSubmit={onEditSubmit}
        mode="edit"
      />

      {/* Delete confirmation */}
      <ConfirmDialog
        open={deleteOpen}
        title="Delete Customer"
        confirmLabel="Delete"
        busy={deleteSaving}
        error={deleteError}
        onConfirm={() => void confirmDelete()}
        onCancel={() => setDeleteOpen(false)}
      >
        <p>
          Are you sure you want to delete <strong>{customer.name}</strong>?
          This action cannot be undone. Customers with quotes cannot be
          deleted until those quotes are removed.
        </p>
      </ConfirmDialog>
    </div>
  )
}
