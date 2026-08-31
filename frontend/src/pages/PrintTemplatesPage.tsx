import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import {
  fetchPrintTemplate,
  resetPrintTemplate,
  savePrintTemplate,
  type DocumentType,
  type PrintPresetConfig,
  type PrintTemplateResponse,
} from '../api/printTemplates'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { PageHeader } from '../components/ui/PageHeader'
import { btnPrimary, btnSecondary, inputClass } from '../components/ui/classes'
import { PrintDocument } from '../features/print/components/PrintDocument'
import { sampleModelFor } from '../features/print/samples'
import '../features/print/print.css'
import { apiErrorMessage } from '../shared/apiError'
import { useToast } from '../components/ui/ToastProvider'
import {
  FieldsPanel,
  SectionsPanel,
  TextBlocksPanel,
} from './printTemplateOptionPanels'

const DOCUMENT_TABS: { value: DocumentType; label: string }[] = [
  { value: 'quote', label: 'Quote' },
  { value: 'sales_order', label: 'Sales Order' },
  { value: 'delivery_note', label: 'Delivery Note' },
  { value: 'invoice', label: 'Invoice' },
]

const DOCUMENT_TYPE_LABELS: Record<DocumentType, string> = {
  quote: 'Quote',
  sales_order: 'Sales Order',
  delivery_note: 'Delivery Note',
  invoice: 'Invoice',
}

const ITEM_COLUMN_LABELS: Record<string, string> = {
  index: '#',
  name: 'Item name',
  description: 'Description',
  quantity: 'Quantity',
  unit_price: 'Unit price',
  total_price: 'Total price',
}

const STANDARD_ITEM_COLUMNS: { id: string; label: string }[] = [
  { id: 'index', label: '#' },
  { id: 'name', label: 'Item name' },
  { id: 'description', label: 'Description' },
  { id: 'quantity', label: 'Quantity' },
  { id: 'unit_price', label: 'Unit price' },
  { id: 'total_price', label: 'Total price' },
]

const OPTION_TABS = [
  { id: 'columns', label: 'Columns' },
  { id: 'sections', label: 'Sections' },
  { id: 'fields', label: 'Fields' },
  { id: 'text', label: 'Text blocks' },
] as const

type OptionTab = (typeof OPTION_TABS)[number]['id']

type TemplateLists = Record<DocumentType, PrintTemplateResponse>
type Screen = 'list' | 'editor'

type PreviewMetrics = {
  paneWidth: number
  contentWidth: number
  contentHeight: number
}

type TemplateListEntry = {
  documentType: DocumentType
  template: PrintTemplateResponse
}

function cloneConfig(config: PrintPresetConfig): PrintPresetConfig {
  return {
    ...config,
    sections: config.sections.map((section) => ({ ...section })),
    fields: Object.fromEntries(
      Object.entries(config.fields).map(([id, field]) => [id, { ...field }]),
    ),
    item_columns: config.item_columns.map((column) => ({ ...column })),
    custom_blocks: config.custom_blocks.map((block) => ({ ...block })),
  }
}

async function loadAllTemplates(): Promise<TemplateLists> {
  const responses = await Promise.all(
    DOCUMENT_TABS.map((document) => fetchPrintTemplate(document.value)),
  )

  return responses.reduce((result, response, index) => {
    const documentType = DOCUMENT_TABS[index].value
    result[documentType] = response.data
    return result
  }, {} as TemplateLists)
}

function formatUpdatedAt(value: string | null) {
  if (!value) return 'Built-in template'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Recently updated'
  return `Updated ${new Intl.DateTimeFormat(undefined, {
    dateStyle: 'medium',
  }).format(date)}`
}

export default function PrintTemplatesPage() {
  const toast = useToast()
  const [screen, setScreen] = useState<Screen>('list')
  const [lists, setLists] = useState<TemplateLists | null>(null)
  const [editorDocumentType, setEditorDocumentType] = useState<DocumentType | null>(null)
  const [draft, setDraft] = useState<PrintPresetConfig | null>(null)
  const [loading, setLoading] = useState(true)
  const [busyAction, setBusyAction] = useState<string | null>(null)
  const [resetDialogOpen, setResetDialogOpen] = useState(false)
  const [resetError, setResetError] = useState<string | null>(null)
  const [previewMetrics, setPreviewMetrics] = useState<PreviewMetrics>({
    paneWidth: 0,
    contentWidth: 0,
    contentHeight: 0,
  })
  const [activeOptionTab, setActiveOptionTab] = useState<OptionTab>('columns')
  const previewPaneRef = useRef<HTMLDivElement>(null)
  const previewContentRef = useRef<HTMLDivElement>(null)

  const activeEditorDocumentType = editorDocumentType ?? 'quote'
  const editorDisabled = draft === null || busyAction !== null

  const listEntries = useMemo<TemplateListEntry[]>(() => {
    if (!lists) return []
    return DOCUMENT_TABS.map((document) => ({
      documentType: document.value,
      template: lists[document.value],
    }))
  }, [lists])

  const refreshLists = useCallback(async () => {
    const nextLists = await loadAllTemplates()
    setLists(nextLists)
    return nextLists
  }, [])

  useEffect(() => {
    let cancelled = false

    loadAllTemplates()
      .then((nextLists) => {
        if (!cancelled) setLists(nextLists)
      })
      .catch((requestError: unknown) => {
        if (!cancelled) {
          setLists(null)
          toast.error(apiErrorMessage(requestError, 'Failed to load print templates.'))
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false)
      })

    return () => {
      cancelled = true
    }
  }, [toast])

  useEffect(() => {
    if (screen !== 'editor') return
    const pane = previewPaneRef.current
    const content = previewContentRef.current
    if (!pane || !content) return
    const paneElement = pane
    const contentElement = content

    function measurePreview() {
      const styles = window.getComputedStyle(paneElement)
      const horizontalPadding = Number.parseFloat(styles.paddingLeft) + Number.parseFloat(styles.paddingRight)
      setPreviewMetrics({
        paneWidth: Math.max(0, paneElement.clientWidth - (Number.isFinite(horizontalPadding) ? horizontalPadding : 0)),
        contentWidth: contentElement.offsetWidth,
        contentHeight: contentElement.offsetHeight,
      })
    }

    measurePreview()
    window.addEventListener('resize', measurePreview)
    if (typeof ResizeObserver === 'undefined') {
      return () => window.removeEventListener('resize', measurePreview)
    }

    const observer = new ResizeObserver(measurePreview)
    observer.observe(paneElement)
    observer.observe(contentElement)
    return () => {
      observer.disconnect()
      window.removeEventListener('resize', measurePreview)
    }
  }, [draft, activeEditorDocumentType, screen])

  function openTemplate(template: PrintTemplateResponse) {
    setScreen('editor')
    setEditorDocumentType(template.document_type)
    setDraft(cloneConfig(template.config))
    setPreviewMetrics({ paneWidth: 0, contentWidth: 0, contentHeight: 0 })
  }

  function backToList() {
    if (busyAction !== null) return
    setScreen('list')
    setEditorDocumentType(null)
    setDraft(null)
  }

  function updateDraft(updater: (current: PrintPresetConfig) => PrintPresetConfig) {
    setDraft((current) => (current ? updater(current) : current))
  }

  function updateColumn(columnId: string, changes: { visible?: boolean; label?: string }) {
    updateDraft((current) => ({
      ...current,
      item_columns: current.item_columns.map((column) =>
        column.id === columnId ? { ...column, ...changes } : column,
      ),
    }))
  }

  function addItemColumn(id: string, label: string) {
    updateDraft((current) => ({
      ...current,
      item_columns: [...current.item_columns, { id, visible: true, label }],
    }))
  }

  function removeColumn(index: number) {
    updateDraft((current) => ({
      ...current,
      item_columns: current.item_columns.filter((_, i) => i !== index),
    }))
  }

  function moveColumn(index: number, offset: -1 | 1) {
    updateDraft((current) => {
      const nextIndex = index + offset
      if (nextIndex < 0 || nextIndex >= current.item_columns.length) return current
      const item_columns = [...current.item_columns]
      const [column] = item_columns.splice(index, 1)
      item_columns.splice(nextIndex, 0, column)
      return { ...current, item_columns }
    })
  }

  async function updateCurrentTemplate() {
    if (!draft || !editorDocumentType || busyAction !== null) return
    setBusyAction('save')
    try {
      await savePrintTemplate(editorDocumentType, draft)
      const nextLists = await refreshLists()
      const updated = nextLists[editorDocumentType]
      setDraft(cloneConfig(updated.config))
      toast.success(`${DOCUMENT_TYPE_LABELS[editorDocumentType]} template saved.`)
    } catch (requestError: unknown) {
      toast.error(apiErrorMessage(requestError, 'Failed to save template.'))
    } finally {
      setBusyAction(null)
    }
  }

  function requestReset() {
    if (busyAction !== null) return
    setResetError(null)
    setResetDialogOpen(true)
  }

  async function resetCurrentTemplate() {
    if (!editorDocumentType || busyAction !== null) return
    setBusyAction('reset')
    setResetError(null)
    try {
      await resetPrintTemplate(editorDocumentType)
      const nextLists = await refreshLists()
      const reset = nextLists[editorDocumentType]
      setDraft(cloneConfig(reset.config))
      setResetDialogOpen(false)
      toast.success(`${DOCUMENT_TYPE_LABELS[editorDocumentType]} template reset to default.`)
    } catch (requestError: unknown) {
      setResetError(apiErrorMessage(requestError, 'Failed to reset template.'))
    } finally {
      setBusyAction(null)
    }
  }

  const pageTitle = screen === 'editor' ? 'Edit Print Template' : 'Print Templates'
  const pageDescription = screen === 'editor'
    ? `Configure the ${DOCUMENT_TYPE_LABELS[activeEditorDocumentType].toLowerCase()} layout and preview it before saving.`
    : 'The built-in templates. Edit any of them to customize your printed documents.'

  return (
    <>
      <div className="space-y-6">
        <PageHeader
          title={pageTitle}
          description={pageDescription}
        >
          {screen === 'editor' ? (
            <button
              type="button"
              className={`${btnSecondary} btn-sm gap-2`}
              disabled={busyAction !== null}
              onClick={backToList}
              aria-label="Back to print templates"
            >
              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="size-4" aria-hidden="true">
                <path d="m15 18-6-6 6-6" />
              </svg>
              Back to Print Templates
            </button>
          ) : null}
        </PageHeader>

        {loading && !lists ? (
          <div className="py-12 text-center" role="status" aria-label="Loading print templates">
            <span className="loading loading-spinner loading-md text-primary" aria-hidden />
          </div>
        ) : screen === 'list' && lists ? (
          <section className="overflow-hidden rounded-xl border border-quotex-border bg-quotex-surface shadow-sm" aria-label="Print templates">
            <div className="flex flex-col gap-3 border-b border-quotex-border bg-gradient-to-r from-quotex-bg to-quotex-surface p-5 sm:flex-row sm:items-center sm:justify-between">
              <div>
                <h2 className="text-lg font-semibold text-quotex-text">Available templates</h2>
                <p className="mt-1 text-sm text-quotex-text-muted">
                  One template per document type — edit it to customize how your documents print.
                </p>
              </div>
              <span className="text-sm text-quotex-text-muted">Templates cannot be added or removed.</span>
            </div>

            <div className="overflow-x-auto">
              <table className="table w-full">
                <thead className="bg-quotex-bg/50">
                  <tr className="border-b border-quotex-border">
                    <th className="px-5 text-quotex-text font-semibold">Template</th>
                    <th className="px-5 text-quotex-text font-semibold">Status</th>
                    <th className="px-5 text-quotex-text font-semibold">Last updated</th>
                    <th className="px-5 text-right text-quotex-text font-semibold">Actions</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-quotex-border">
                  {listEntries.map(({ documentType, template }) => (
                    <tr key={documentType} className="transition-colors hover:bg-quotex-bg/30">
                      <td className="px-5 py-4">
                        <button
                          type="button"
                          className="min-w-0 text-left"
                          onClick={() => openTemplate(template)}
                          aria-label={`Open ${DOCUMENT_TYPE_LABELS[documentType]} template`}
                        >
                          <span className="block truncate font-semibold text-quotex-text">
                            {DOCUMENT_TYPE_LABELS[documentType]}
                          </span>
                          <span className="mt-0.5 block text-xs text-quotex-text-muted">
                            {DOCUMENT_TYPE_LABELS[documentType]} printed document
                          </span>
                        </button>
                      </td>
                      <td className="px-5 py-4">
                        {template.is_factory ? (
                          <span className="badge badge-sm badge-ghost">Default</span>
                        ) : (
                          <span className="badge badge-sm border-primary/20 bg-primary/5 text-primary">
                            Customized
                          </span>
                        )}
                      </td>
                      <td className="px-5 py-4 text-sm text-quotex-text-muted">
                        {formatUpdatedAt(template.updated_at)}
                      </td>
                      <td className="px-5 py-4">
                        <div className="flex items-center justify-end">
                          <button
                            type="button"
                            className={`${btnSecondary} btn-sm gap-2`}
                            disabled={busyAction !== null}
                            onClick={() => openTemplate(template)}
                            aria-label={`Edit ${DOCUMENT_TYPE_LABELS[documentType]} template`}
                          >
                            <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="size-4" aria-hidden="true">
                              <path d="M12 20h9" />
                              <path d="M16.5 3.5a2.121 2.121 0 0 1 3 3L8 18l-4 1 1-4Z" />
                            </svg>
                            Edit
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        ) : screen === 'editor' && lists && draft ? (
          <>
            <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(26rem,0.9fr)]">
              <section className="overflow-hidden rounded-xl border border-quotex-border bg-quotex-surface shadow-sm" aria-label="Layout options">
                <div className="border-b border-quotex-border bg-gradient-to-r from-quotex-bg to-quotex-surface px-5 py-4">
                  <h2 className="text-base font-semibold text-quotex-text">Options</h2>
                  <p className="mt-0.5 text-sm text-quotex-text-muted">
                    Toggle, relabel, and reorder document elements, or add your own text blocks.
                  </p>
                </div>
                <div className="p-5">
                  <div
                    className="mb-4 flex gap-1 rounded-xl border border-quotex-border bg-quotex-bg p-1"
                    role="tablist"
                    aria-label="Template options"
                  >
                    {OPTION_TABS.map((tab) => (
                      <button
                        key={tab.id}
                        type="button"
                        role="tab"
                        aria-selected={activeOptionTab === tab.id}
                        className={`flex-1 rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
                          activeOptionTab === tab.id
                            ? 'bg-quotex-surface text-quotex-text shadow-sm'
                            : 'text-quotex-text-muted hover:bg-quotex-bg hover:text-quotex-text'
                        }`}
                        onClick={() => setActiveOptionTab(tab.id)}
                      >
                        {tab.label}
                      </button>
                    ))}
                  </div>
                  {activeOptionTab === 'columns' ? (
                    <>
                  <div className="mb-3 flex items-center justify-between gap-2">
                    <div>
                      <h3 className="font-semibold text-quotex-text">Item columns</h3>
                      <p className="text-xs text-quotex-text-muted">Changes remain in this draft until you save.</p>
                    </div>
                    <div className="dropdown dropdown-end">
                      <button
                        type="button"
                        tabIndex={0}
                        className={`${btnSecondary} btn-sm gap-2`}
                        disabled={editorDisabled}
                        aria-haspopup="menu"
                        aria-label="Add column"
                      >
                        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="size-4" aria-hidden="true">
                          <path d="M12 5v14M5 12h14" />
                        </svg>
                        Add column
                      </button>
                      <ul tabIndex={0} className="dropdown-content menu z-50 mt-2 max-h-72 w-56 flex-col gap-0.5 overflow-auto rounded-box border border-quotex-border bg-quotex-surface p-2 shadow-xl" role="menu">
                        {STANDARD_ITEM_COLUMNS.filter((column) => !draft.item_columns.some((item) => item.id === column.id)).map((column) => (
                          <li key={column.id} role="none">
                            <button
                              type="button"
                              role="menuitem"
                              className="w-full justify-start"
                              disabled={editorDisabled}
                              onClick={() => addItemColumn(column.id, column.label)}
                            >
                              <span className="text-quotex-text-muted" aria-hidden>＋</span>
                              {column.label}
                              <span className="ml-auto text-xs text-quotex-text-muted">data</span>
                            </button>
                          </li>
                        ))}
                        <li className="mt-1 border-t border-quotex-border pt-1" role="none">
                          <button
                            type="button"
                            role="menuitem"
                            className="w-full justify-start"
                            disabled={editorDisabled}
                            onClick={() => addItemColumn(`custom-${Date.now().toString(36)}`, 'New column')}
                          >
                            <span className="text-quotex-text-muted" aria-hidden>▢</span>
                            Empty column
                            <span className="ml-auto text-xs text-quotex-text-muted">blank</span>
                          </button>
                        </li>
                      </ul>
                    </div>
                  </div>
                  {draft.item_columns.length === 0 ? (
                    <p className="rounded-lg border border-dashed border-quotex-border px-4 py-6 text-center text-sm text-quotex-text-muted">
                      No columns. Use "Add column" to build the item table.
                    </p>
                  ) : (
                    <ol className="space-y-2">
                      {draft.item_columns.map((column, index) => {
                        const columnLabel = ITEM_COLUMN_LABELS[column.id] ?? column.label
                        return (
                          <li key={column.id} className="flex flex-wrap items-center gap-2 rounded-lg border border-quotex-border p-3">
                            <span className="text-quotex-text-muted" aria-hidden="true" title="Move column">
                              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 18 14" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" className="size-4">
                                <path d="M1 2h16M1 7h16M1 12h16" />
                              </svg>
                            </span>
                            <label className="flex min-w-40 flex-1 items-center gap-2 text-sm text-quotex-text">
                              <input
                                type="checkbox"
                                className="checkbox checkbox-primary checkbox-sm checked:bg-primary checked:border-primary"
                                aria-label={`${columnLabel} visibility`}
                                checked={column.visible}
                                disabled={editorDisabled}
                                onChange={(event) => updateColumn(column.id, { visible: event.target.checked })}
                              />
                              <span>{columnLabel}</span>
                            </label>
                            <input
                              className={`${inputClass} w-full sm:w-44`}
                              aria-label={`${columnLabel} label`}
                              value={column.label}
                              disabled={editorDisabled}
                              maxLength={120}
                              onChange={(event) => updateColumn(column.id, { label: event.target.value })}
                            />
                            <button
                              type="button"
                              className={`${btnSecondary} btn-sm min-w-9 border-quotex-text bg-quotex-surface px-2 font-bold text-quotex-text hover:bg-quotex-bg disabled:border-quotex-border disabled:bg-quotex-bg disabled:text-quotex-text-muted`}
                              aria-label={`Move ${columnLabel} up`}
                              disabled={editorDisabled || index === 0}
                              title={index === 0 ? 'Already first' : undefined}
                              onClick={() => moveColumn(index, -1)}
                            >
                              ↑
                            </button>
                            <button
                              type="button"
                              className={`${btnSecondary} btn-sm min-w-9 border-quotex-text bg-quotex-surface px-2 font-bold text-quotex-text hover:bg-quotex-bg disabled:border-quotex-border disabled:bg-quotex-bg disabled:text-quotex-text-muted`}
                              aria-label={`Move ${columnLabel} down`}
                              disabled={editorDisabled || index === draft.item_columns.length - 1}
                              title={index === draft.item_columns.length - 1 ? 'Already last' : undefined}
                              onClick={() => moveColumn(index, 1)}
                            >
                              ↓
                            </button>
                            <button
                              type="button"
                              className={`${btnSecondary} btn-sm min-w-9 gap-1 border-quotex-border bg-quotex-surface px-2 text-quotex-text-muted hover:bg-quotex-error/10 hover:text-quotex-error disabled:border-quotex-border disabled:bg-quotex-bg disabled:text-quotex-text-muted`}
                              aria-label={`Delete ${columnLabel} column`}
                              disabled={editorDisabled}
                              title="Remove column"
                              onClick={() => removeColumn(index)}
                            >
                              <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" className="size-4" aria-hidden="true">
                                <path d="M3 6h18M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2m3 0v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M10 11v6M14 11v6" />
                              </svg>
                            </button>
                          </li>
                        )
                      })}
                    </ol>
                  )}
                    </>
                  ) : activeOptionTab === 'sections' ? (
                    <SectionsPanel draft={draft} disabled={editorDisabled} updateDraft={updateDraft} />
                  ) : activeOptionTab === 'fields' ? (
                    <FieldsPanel draft={draft} disabled={editorDisabled} updateDraft={updateDraft} />
                  ) : (
                    <TextBlocksPanel draft={draft} disabled={editorDisabled} updateDraft={updateDraft} />
                  )}
                </div>
              </section>

              <aside className="overflow-hidden rounded-xl border border-quotex-border bg-quotex-surface shadow-sm" aria-label="Print preview">
                <div className="flex items-center justify-between border-b border-quotex-border bg-gradient-to-r from-quotex-bg to-quotex-surface px-5 py-4">
                  <div>
                    <h2 className="text-base font-semibold text-quotex-text">Preview</h2>
                    <p className="mt-0.5 text-sm text-quotex-text-muted">A4 document</p>
                  </div>
                  <span className="badge badge-sm badge-ghost">{DOCUMENT_TYPE_LABELS[activeEditorDocumentType]}</span>
                </div>
                <div className="p-4">
                  <div
                    ref={previewPaneRef}
                    data-testid="print-preview"
                    className="qp-preview max-h-[calc(100vh-10rem)] min-h-80 overflow-auto rounded-lg border border-quotex-border bg-quotex-bg p-3 shadow-inner"
                  >
                    <div
                      className="qp-preview-stage relative min-h-80 w-full"
                      style={previewMetrics.contentHeight > 0 ? { height: `${Math.ceil(previewMetrics.contentHeight * (previewMetrics.paneWidth > 0 && previewMetrics.contentWidth > 0 ? Math.min(1, previewMetrics.paneWidth / previewMetrics.contentWidth) : 1))}px` } : undefined}
                    >
                      <div
                        className="qp-preview-sheet"
                        style={{ transform: `translateX(-50%) scale(${previewMetrics.paneWidth > 0 && previewMetrics.contentWidth > 0 ? Math.min(1, previewMetrics.paneWidth / previewMetrics.contentWidth) : 1})` }}
                      >
                        <div ref={previewContentRef} className="qp-root qp-preview-root">
                          <PrintDocument config={draft} model={sampleModelFor(activeEditorDocumentType)} />
                        </div>
                      </div>
                    </div>
                  </div>
                </div>
              </aside>
            </div>

            <div className="flex flex-wrap items-center gap-2 rounded-xl border border-quotex-border bg-quotex-surface p-5 shadow-sm">
              <button
                type="button"
                className={btnPrimary}
                disabled={busyAction !== null}
                onClick={() => void updateCurrentTemplate()}
              >
                {busyAction === 'save' ? <span className="loading loading-spinner loading-sm" aria-hidden /> : null}
                Save
              </button>
              <button
                type="button"
                className={`${btnSecondary} gap-2 hover:bg-quotex-error/10 hover:text-quotex-error`}
                disabled={busyAction !== null}
                onClick={requestReset}
              >
                {busyAction === 'reset' ? <span className="loading loading-spinner loading-sm" aria-hidden /> : null}
                Reset to default
              </button>
              <button
                type="button"
                className={`${btnSecondary} ml-auto`}
                disabled={busyAction !== null}
                onClick={backToList}
              >
                Back to list
              </button>
            </div>
          </>
        ) : null}
      </div>

      <ConfirmDialog
        open={resetDialogOpen}
        title="Reset template to default?"
        busy={busyAction === 'reset'}
        error={resetError}
        onConfirm={() => void resetCurrentTemplate()}
        onCancel={() => {
          if (busyAction !== 'reset') {
            setResetDialogOpen(false)
            setResetError(null)
          }
        }}
      >
        Reset the <strong>{editorDocumentType ? DOCUMENT_TYPE_LABELS[editorDocumentType] : 'this'}</strong> template
        to its built-in default? Your customization will be removed.
      </ConfirmDialog>
    </>
  )
}
