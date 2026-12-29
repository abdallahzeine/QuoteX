import { isAxiosError } from 'axios'
import { useState, type FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import {
  commitImportedProducts,
  extractProducts,
  type CommitImportErrorResponse,
  type ExtractedProduct,
  type ProductPayload,
} from '../api/products'
import { FormField } from '../components/ui/FormField'
import { PageHeader } from '../components/ui/PageHeader'
import { Panel } from '../components/ui/Panel'
import { btnPrimary, btnSecondary } from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
import { apiErrorMessage } from '../shared/apiError'
import { listPath } from '../shared/listParams'
import { batchFilesByRatio, prepareImportFiles } from '../shared/compressUpload'

type ReviewRow = {
  key: string
  selected: boolean
  name: string
  description: string
  product_type: string
  manfacturer: string
  model_number: string
  detected_price: string | null
  cost_price: string
  selling_price: string
  source: string | null
  duplicate: ExtractedProduct['duplicate']
  fieldErrors: Record<string, string[]>
}

const ACCEPT = '.pdf,.png,.jpg,.jpeg,.webp'
// ponytail: input-sm for dense import review grid only
const inputClass =
  'input input-bordered input-sm w-full border-quotex-border bg-quotex-bg text-quotex-text focus:border-primary'
const textareaClass =
  'textarea textarea-bordered textarea-sm w-full border-quotex-border bg-quotex-bg text-quotex-text focus:border-primary'

function toRows(products: ExtractedProduct[], keyBase = 0): ReviewRow[] {
  return products.map((p, i) => ({
    key: `${keyBase + i}-${p.name}-${p.model_number}`,
    selected: !p.duplicate,
    name: p.name ?? '',
    description: p.description ?? '',
    product_type: p.product_type ?? '',
    manfacturer: p.manfacturer ?? '',
    model_number: p.model_number ?? '',
    detected_price: p.detected_price,
    cost_price: '',
    selling_price: '',
    source: p.source,
    duplicate: p.duplicate,
    fieldErrors: {},
  }))
}

function validateRow(row: ReviewRow): Record<string, string[]> {
  const errors: Record<string, string[]> = {}
  if (!row.name.trim()) errors.name = ['Name is required.']
  const cost = parseFloat(row.cost_price)
  const sell = parseFloat(row.selling_price)
  if (!row.cost_price.trim() || Number.isNaN(cost) || cost <= 0) {
    errors.cost_price = ['Enter a positive cost price.']
  }
  if (!row.selling_price.trim() || Number.isNaN(sell) || sell <= 0) {
    errors.selling_price = ['Enter a positive selling price.']
  }
  if (
    !errors.cost_price &&
    !errors.selling_price &&
    sell < cost
  ) {
    errors.selling_price = ['Selling price must be greater than or equal to cost price.']
  }
  return errors
}

function looksLikeSettingsError(err: unknown): boolean {
  const msg = apiErrorMessage(err, '').toLowerCase()
  return /api key|ai settings|not configured|base.?url|model.?id|settings/.test(msg)
}

export default function ProductImportPage() {
  const navigate = useNavigate()
  const toast = useToast()
  const [stage, setStage] = useState<'upload' | 'review'>('upload')
  const [files, setFiles] = useState<File[]>([])
  const [rows, setRows] = useState<ReviewRow[]>([])
  const [loading, setLoading] = useState(false)
  const [progress, setProgress] = useState<string | null>(null)

  function settingsAction() {
    return {
      label: 'Configure AI settings',
      onClick: () => navigate('/settings/ai/'),
    }
  }

  function updateRow(key: string, patch: Partial<ReviewRow>) {
    setRows((prev) => prev.map((r) => (r.key === key ? { ...r, ...patch } : r)))
  }

  function removeRow(key: string) {
    setRows((prev) => prev.filter((r) => r.key !== key))
  }

  async function onExtract(e: FormEvent) {
    e.preventDefault()
    if (files.length === 0) {
      toast.error('Select at least one file.')
      return
    }
    setLoading(true)
    setRows([])
    setProgress(null)
    toast.dismiss('import-progress')

    try {
      setProgress('Preparing files…')
      toast.info('Preparing files…', { key: 'import-progress', persistent: true })
      const prepared = await prepareImportFiles(files)
      const batches = batchFilesByRatio(prepared)
      if (batches.length === 0) {
        toast.error('No processable files after preparation.')
        return
      }

      let done = 0
      setProgress(`Extracting 0/${batches.length}…`)
      toast.info(`Extracting 0/${batches.length}…`, { key: 'import-progress', persistent: true })

      const outcomes = await Promise.all(
        batches.map(async (batch, batchIndex) => {
          try {
            const res = await extractProducts(batch)
            // stable unique keys across parallel batches
            const next = toRows(res.data.products ?? [], batchIndex * 10_000)
            if (next.length) {
              setRows((prev) => [...prev, ...next])
              setStage('review')
            }
            return { ok: true as const, count: next.length }
          } catch (err) {
            return { ok: false as const, err }
          } finally {
            done += 1
            const msg = `Extracting ${done}/${batches.length}…`
            setProgress(msg)
            toast.info(msg, { key: 'import-progress', persistent: true })
          }
        }),
      )

      const total = outcomes.reduce((n, o) => n + (o.ok ? o.count : 0), 0)
      const failed = outcomes.filter((o) => !o.ok)
      if (failed.length) {
        const first = failed[0]
        if (!first.ok) {
          const msg =
            total > 0
              ? `${apiErrorMessage(first.err, 'Extraction failed.')} (${failed.length} batch${failed.length === 1 ? '' : 'es'} failed; partial results kept.)`
              : apiErrorMessage(first.err, 'Extraction failed.')
          toast.error(msg, looksLikeSettingsError(first.err) ? { actions: [settingsAction()] } : undefined)
        }
      } else if (total === 0) {
        toast.error('No products were extracted from the uploaded files.')
        setStage('upload')
      }
    } catch (err) {
      toast.error(
        apiErrorMessage(err, 'Extraction failed.'),
        looksLikeSettingsError(err) ? { actions: [settingsAction()] } : undefined,
      )
    } finally {
      setLoading(false)
      setProgress(null)
      toast.dismiss('import-progress')
    }
  }

  async function onCommit() {
    const selected = rows.filter((r) => r.selected)
    if (selected.length === 0) {
      toast.error('Select at least one product to import.')
      return
    }

    let hasClientErrors = false
    const withErrors = rows.map((r) => {
      if (!r.selected) return { ...r, fieldErrors: {} }
      const fieldErrors = validateRow(r)
      if (Object.keys(fieldErrors).length) hasClientErrors = true
      return { ...r, fieldErrors }
    })
    setRows(withErrors)
    if (hasClientErrors) {
      toast.error('Fix the highlighted row errors before importing.')
      return
    }

    const payloads: ProductPayload[] = selected.map((r) => ({
      name: r.name.trim(),
      description: r.description,
      product_type: r.product_type,
      manfacturer: r.manfacturer,
      model_number: r.model_number,
      cost_price: r.cost_price,
      selling_price: r.selling_price,
    }))

    setLoading(true)
    try {
      const res = await commitImportedProducts(payloads)
      navigate(listPath('/products/'), {
        state: { imported: res.data.created },
      })
    } catch (err) {
      if (isAxiosError(err) && err.response?.status === 400) {
        const body = err.response.data as CommitImportErrorResponse | undefined
        if (body?.errors?.length) {
          setRows((prev) => {
            const selectedKeys = prev.filter((r) => r.selected).map((r) => r.key)
            return prev.map((r) => {
              const idx = selectedKeys.indexOf(r.key)
              if (idx < 0) return { ...r, fieldErrors: {} }
              const match = body.errors.find((e) => e.index === idx)
              return { ...r, fieldErrors: match?.fields ?? {} }
            })
          })
          toast.error('Some products failed validation. Fix the highlighted rows and try again.')
          return
        }
      }
      toast.error(
        apiErrorMessage(err, 'Import failed.'),
        looksLikeSettingsError(err) ? { actions: [settingsAction()] } : undefined,
      )
    } finally {
      setLoading(false)
    }
  }

  const selectedCount = rows.filter((r) => r.selected).length

  return (
    <div className="space-y-8">
      <PageHeader
        title="Import Products"
        description={
          stage === 'upload'
            ? 'Upload product sheets or images for AI extraction'
            : 'Review and edit extracted products before importing'
        }
        leading={
          <Link
            to={listPath('/products/')}
            className="btn btn-circle btn-ghost hover:bg-quotex-bg"
            aria-label="Back to products"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth="2" d="M15 19l-7-7 7-7" />
            </svg>
          </Link>
        }
      >
        {stage === 'review' ? (
          <button
            type="button"
            disabled={loading}
            onClick={() => {
              setStage('upload')
            }}
            className={btnSecondary}
          >
            Back to upload
          </button>
        ) : null}
      </PageHeader>

      {stage === 'upload' ? (
        <Panel
          header={
            <>
              <h2 className="text-lg font-semibold text-quotex-text">Upload files</h2>
              <p className="text-quotex-text-muted mt-1">
                PDF or images (.pdf, .png, .jpg, .jpeg, .webp). Multiple files allowed.
              </p>
            </>
          }
          bodyClassName="p-6"
        >
          <form onSubmit={onExtract} className="space-y-6 max-w-xl">
            <FormField label="Files" htmlFor="import-files" required>
              <input
                id="import-files"
                type="file"
                multiple
                accept={ACCEPT}
                disabled={loading}
                onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
                className="file-input file-input-bordered w-full border-quotex-border bg-quotex-bg text-quotex-text"
              />
            </FormField>
            {files.length > 0 ? (
              <ul className="text-sm text-quotex-text-muted list-disc list-inside">
                {files.map((f) => (
                  <li key={`${f.name}-${f.size}-${f.lastModified}`}>{f.name}</li>
                ))}
              </ul>
            ) : null}
            <div className="flex flex-wrap justify-end gap-3 pt-4 border-t border-quotex-border">
              <Link
                to={listPath('/products/')}
                className={btnSecondary}
              >
                Cancel
              </Link>
              <button
                type="submit"
                disabled={loading || files.length === 0}
                aria-busy={loading}
                className={btnPrimary}
              >
                {loading ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : (
                  'Extract products'
                )}
              </button>
            </div>
          </form>
        </Panel>
      ) : (
        <Panel
          header={
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-lg font-semibold text-quotex-text">Review products</h2>
                <p className="text-quotex-text-muted mt-1">
                  {rows.length} extracted · {selectedCount} selected. Cost and selling prices start blank.
                  {progress ? ` · ${progress}` : null}
                </p>
              </div>
              <button
                type="button"
                disabled={loading || selectedCount === 0}
                aria-busy={loading}
                onClick={() => void onCommit()}
                className={btnPrimary}
              >
                {loading ? (
                  <span className="loading loading-spinner loading-sm" aria-hidden />
                ) : (
                  `Import selected (${selectedCount})`
                )}
              </button>
            </div>
          }
          bodyClassName="p-0"
        >
          {rows.length === 0 ? (
            <div className="p-6 text-quotex-text-muted">No products left to review.</div>
          ) : (
            <>
              {/* Desktop table */}
              <div className="hidden lg:block overflow-x-auto">
                <table className="table table-sm w-full">
                  <thead>
                    <tr className="bg-quotex-bg text-quotex-text">
                      <th scope="col">
                        <span className="sr-only">Selected</span>
                      </th>
                      <th scope="col">Name <span className="text-error">*</span></th>
                      <th scope="col">Description <span className="text-error">*</span></th>
                      <th scope="col">Type <span className="text-error">*</span></th>
                      <th scope="col">Manufacturer <span className="text-error">*</span></th>
                      <th scope="col">Model <span className="text-error">*</span></th>
                      <th scope="col">Detected</th>
                      <th scope="col">Cost <span className="text-error">*</span></th>
                      <th scope="col">Selling <span className="text-error">*</span></th>
                      <th scope="col">Notes</th>
                      <th scope="col">
                        <span className="sr-only">Remove</span>
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {rows.map((row) => (
                      <tr key={row.key} className={row.duplicate ? 'bg-warning/5' : undefined}>
                        <td>
                          <input
                            type="checkbox"
                            className="checkbox checkbox-sm checkbox-primary"
                            checked={row.selected}
                            aria-label={`Select ${row.name || 'product'}`}
                            onChange={(e) =>
                              updateRow(row.key, {
                                selected: e.target.checked,
                                fieldErrors: {},
                              })
                            }
                          />
                        </td>
                        <td className="min-w-36">
                          <input
                            className={inputClass}
                            value={row.name}
                            aria-label="Name"
                            onChange={(e) => updateRow(row.key, { name: e.target.value })}
                          />
                          {row.fieldErrors.name ? (
                            <p className="text-xs text-error mt-1" role="alert">
                              {row.fieldErrors.name[0]}
                            </p>
                          ) : null}
                        </td>
                        <td className="min-w-40">
                          <textarea
                            className={textareaClass}
                            rows={2}
                            value={row.description}
                            aria-label="Description"
                            onChange={(e) => updateRow(row.key, { description: e.target.value })}
                          />
                          {row.fieldErrors.description ? (
                            <p className="text-xs text-error mt-1" role="alert">{row.fieldErrors.description[0]}</p>
                          ) : null}
                        </td>
                        <td className="min-w-28">
                          <input
                            className={inputClass}
                            value={row.product_type}
                            aria-label="Type"
                            onChange={(e) => updateRow(row.key, { product_type: e.target.value })}
                          />
                          {row.fieldErrors.product_type ? (
                            <p className="text-xs text-error mt-1" role="alert">{row.fieldErrors.product_type[0]}</p>
                          ) : null}
                        </td>
                        <td className="min-w-28">
                          <input
                            className={inputClass}
                            value={row.manfacturer}
                            aria-label="Manufacturer"
                            onChange={(e) => updateRow(row.key, { manfacturer: e.target.value })}
                          />
                          {row.fieldErrors.manfacturer ? (
                            <p className="text-xs text-error mt-1" role="alert">{row.fieldErrors.manfacturer[0]}</p>
                          ) : null}
                        </td>
                        <td className="min-w-28">
                          <input
                            className={inputClass}
                            value={row.model_number}
                            aria-label="Model number"
                            onChange={(e) => updateRow(row.key, { model_number: e.target.value })}
                          />
                          {row.fieldErrors.model_number ? (
                            <p className="text-xs text-error mt-1" role="alert">{row.fieldErrors.model_number[0]}</p>
                          ) : null}
                        </td>
                        <td className="whitespace-nowrap text-quotex-text-muted">
                          {row.detected_price ?? '—'}
                        </td>
                        <td className="min-w-24">
                          <input
                            type="number"
                            step="0.01"
                            min="0.01"
                            className={inputClass}
                            value={row.cost_price}
                            aria-label="Cost price"
                            onChange={(e) => updateRow(row.key, { cost_price: e.target.value })}
                          />
                          {row.fieldErrors.cost_price ? (
                            <p className="text-xs text-error mt-1" role="alert">
                              {row.fieldErrors.cost_price[0]}
                            </p>
                          ) : null}
                        </td>
                        <td className="min-w-24">
                          <input
                            type="number"
                            step="0.01"
                            min="0.01"
                            className={inputClass}
                            value={row.selling_price}
                            aria-label="Selling price"
                            onChange={(e) => updateRow(row.key, { selling_price: e.target.value })}
                          />
                          {row.fieldErrors.selling_price ? (
                            <p className="text-xs text-error mt-1" role="alert">
                              {row.fieldErrors.selling_price[0]}
                            </p>
                          ) : null}
                          {Object.entries(row.fieldErrors)
                            .filter(([k]) => ![
                              'name', 'description', 'product_type', 'manfacturer',
                              'model_number', 'cost_price', 'selling_price',
                            ].includes(k))
                            .map(([k, msgs]) => (
                              <p key={k} className="text-xs text-error mt-1" role="alert">
                                {k}: {msgs[0]}
                              </p>
                            ))}
                        </td>
                        <td className="min-w-36 text-xs">
                          {row.duplicate ? (
                            <span className="badge badge-warning badge-sm whitespace-normal h-auto py-1">
                              Duplicate of #{row.duplicate.id} {row.duplicate.name}
                            </span>
                          ) : null}
                          {row.source ? (
                            <div className="text-quotex-text-muted mt-1 truncate" title={row.source}>
                              {row.source}
                            </div>
                          ) : null}
                        </td>
                        <td>
                          <button
                            type="button"
                            className="btn btn-ghost btn-xs text-error"
                            aria-label={`Remove ${row.name || 'product'}`}
                            onClick={() => removeRow(row.key)}
                          >
                            Remove
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {/* Mobile cards */}
              <div className="lg:hidden divide-y divide-quotex-border">
                {rows.map((row) => (
                  <div key={row.key} className="p-4 space-y-3">
                    <div className="flex items-start justify-between gap-3">
                      <label className="flex items-center gap-2 cursor-pointer">
                        <input
                          type="checkbox"
                          className="checkbox checkbox-sm checkbox-primary"
                          checked={row.selected}
                          onChange={(e) =>
                            updateRow(row.key, {
                              selected: e.target.checked,
                              fieldErrors: {},
                            })
                          }
                        />
                        <span className="font-medium text-quotex-text">Include</span>
                      </label>
                      <button
                        type="button"
                        className="btn btn-ghost btn-xs text-error"
                        aria-label={`Remove ${row.name || 'product'}`}
                        onClick={() => removeRow(row.key)}
                      >
                        Remove
                      </button>
                    </div>
                    {row.duplicate ? (
                      <div className="badge badge-warning badge-sm whitespace-normal h-auto py-1">
                        Duplicate of #{row.duplicate.id} {row.duplicate.name}
                      </div>
                    ) : null}
                    <FormField label="Name" htmlFor={`name-${row.key}`} required error={row.fieldErrors.name?.[0]}>
                      <input
                        id={`name-${row.key}`}
                        className={inputClass}
                        required
                        value={row.name}
                        onChange={(e) => updateRow(row.key, { name: e.target.value })}
                      />
                    </FormField>
                    <FormField label="Description" htmlFor={`desc-${row.key}`} required error={row.fieldErrors.description?.[0]}>
                      <textarea
                        id={`desc-${row.key}`}
                        className={textareaClass}
                        rows={2}
                        required
                        value={row.description}
                        onChange={(e) => updateRow(row.key, { description: e.target.value })}
                      />
                    </FormField>
                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <FormField label="Type" htmlFor={`type-${row.key}`} required error={row.fieldErrors.product_type?.[0]}>
                        <input
                          id={`type-${row.key}`}
                          className={inputClass}
                          required
                          value={row.product_type}
                          onChange={(e) => updateRow(row.key, { product_type: e.target.value })}
                        />
                      </FormField>
                      <FormField label="Manufacturer" htmlFor={`mfr-${row.key}`} required error={row.fieldErrors.manfacturer?.[0]}>
                        <input
                          id={`mfr-${row.key}`}
                          className={inputClass}
                          required
                          value={row.manfacturer}
                          onChange={(e) => updateRow(row.key, { manfacturer: e.target.value })}
                        />
                      </FormField>
                      <FormField label="Model number" htmlFor={`model-${row.key}`} required error={row.fieldErrors.model_number?.[0]}>
                        <input
                          id={`model-${row.key}`}
                          className={inputClass}
                          required
                          value={row.model_number}
                          onChange={(e) => updateRow(row.key, { model_number: e.target.value })}
                        />
                      </FormField>
                      <FormField label="Detected price" htmlFor={`det-${row.key}`}>
                        <input
                          id={`det-${row.key}`}
                          className={inputClass}
                          value={row.detected_price ?? ''}
                          readOnly
                          disabled
                        />
                      </FormField>
                      <FormField
                        label="Cost price"
                        htmlFor={`cost-${row.key}`}
                        required
                        error={row.fieldErrors.cost_price?.[0]}
                      >
                        <input
                          id={`cost-${row.key}`}
                          type="number"
                          step="0.01"
                          min="0.01"
                          className={inputClass}
                          value={row.cost_price}
                          onChange={(e) => updateRow(row.key, { cost_price: e.target.value })}
                        />
                      </FormField>
                      <FormField
                        label="Selling price"
                        htmlFor={`sell-${row.key}`}
                        required
                        error={row.fieldErrors.selling_price?.[0]}
                      >
                        <input
                          id={`sell-${row.key}`}
                          type="number"
                          step="0.01"
                          min="0.01"
                          className={inputClass}
                          value={row.selling_price}
                          onChange={(e) => updateRow(row.key, { selling_price: e.target.value })}
                        />
                      </FormField>
                    </div>
                    {Object.entries(row.fieldErrors)
                      .filter(([k]) => ![
                        'name', 'description', 'product_type', 'manfacturer',
                        'model_number', 'cost_price', 'selling_price',
                      ].includes(k))
                      .map(([k, msgs]) => (
                        <p key={k} className="text-sm text-error" role="alert">
                          {k}: {msgs[0]}
                        </p>
                      ))}
                    {row.source ? (
                      <p className="text-xs text-quotex-text-muted">Source: {row.source}</p>
                    ) : null}
                  </div>
                ))}
              </div>

              <div className="p-4 border-t border-quotex-border flex flex-wrap justify-end gap-3">
                <button
                  type="button"
                  disabled={loading || selectedCount === 0}
                  aria-busy={loading}
                  onClick={() => void onCommit()}
                  className={btnPrimary}
                >
                  {loading ? (
                    <span className="loading loading-spinner loading-sm" aria-hidden />
                  ) : (
                    `Import selected (${selectedCount})`
                  )}
                </button>
              </div>
            </>
          )}
        </Panel>
      )}
    </div>
  )
}
