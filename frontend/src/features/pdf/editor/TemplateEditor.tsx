import { useState } from 'react'
import {
  fetchPrintTemplate,
  resetPrintTemplate,
  savePrintTemplate,
  type TemplateConfig,
  type TemplateResponse,
} from '../../../api/printTemplates'
import { ConfirmDialog } from '../../../components/ui/ConfirmDialog'
import { btnPrimary, btnSecondary } from '../../../components/ui/classes'
import { useToast } from '../../../components/ui/ToastProvider'
import { ColumnsPanel } from './ColumnsPanel'
import { DesignPanel } from './DesignPanel'
import { DetailsPanel } from './DetailsPanel'
import { cloneConfig, sameValue, type UpdateDraft } from './draft'
import { EditorPreview } from './EditorPreview'
import { EditorTabs, type EditorTab } from './EditorTabs'
import { templateErrors } from './errors'
import { FieldsPanel } from './FieldsPanel'
import { documentName } from './options'
import { SectionsPanel } from './SectionsPanel'
import { TextBlocksPanel } from './TextBlocksPanel'
import { useLeaveGuard } from './useLeaveGuard'

const PANELS = {
  columns: ColumnsPanel,
  sections: SectionsPanel,
  fields: FieldsPanel,
  text: TextBlocksPanel,
  design: DesignPanel,
  details: DetailsPanel,
}

type TemplateEditorProps = {
  /** The template as last saved. */
  template: TemplateResponse
  onSaved: (template: TemplateResponse) => void
  onClose: () => void
}

export function TemplateEditor({ template, onSaved, onClose }: TemplateEditorProps) {
  const toast = useToast()
  const documentType = template.document_type
  const name = documentName(documentType)
  const [draft, setDraft] = useState<TemplateConfig>(() => cloneConfig(template.config))
  // Bumped when the draft is replaced, so half-typed input in a panel is dropped.
  const [revision, setRevision] = useState(0)
  const [tab, setTab] = useState<EditorTab>('columns')
  const [busy, setBusy] = useState<'save' | 'reset' | null>(null)
  const [errors, setErrors] = useState<string[]>([])
  const [resetOpen, setResetOpen] = useState(false)
  const [resetError, setResetError] = useState<string | null>(null)
  const dirty = !sameValue(draft, template.config)
  const guard = useLeaveGuard(dirty)
  const Panel = PANELS[tab]

  const updateDraft: UpdateDraft = (updater) => setDraft(updater)

  function replaceDraft(next: TemplateResponse) {
    onSaved(next)
    setDraft(cloneConfig(next.config))
    setRevision((value) => value + 1)
  }

  async function save() {
    setBusy('save')
    setErrors([])
    try {
      const response = await savePrintTemplate(documentType, draft)
      replaceDraft(response.data)
      toast.success(`${name} template saved.`)
    } catch (error) {
      setErrors(templateErrors(error, 'Failed to save template.'))
      toast.error('Failed to save template. The reasons are listed at the top of the page.')
    } finally {
      setBusy(null)
    }
  }

  async function reset() {
    setBusy('reset')
    setResetError(null)
    try {
      await resetPrintTemplate(documentType)
      const response = await fetchPrintTemplate(documentType)
      replaceDraft(response.data)
      setErrors([])
      setResetOpen(false)
      toast.success(`${name} template reset to default.`)
    } catch (error) {
      setResetError(templateErrors(error, 'Failed to reset template.').join(' '))
    } finally {
      setBusy(null)
    }
  }

  return (
    <>
      {errors.length ? (
        <div
          role="alert"
          className="rounded-xl border border-quotex-error/40 bg-quotex-error/5 p-4 text-sm text-quotex-text"
        >
          <p className="font-semibold text-quotex-error">The template was not saved.</p>
          <ul className="mt-1 list-disc ps-5">
            {errors.map((error) => (
              <li key={error} className="break-words">
                {error}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1fr)_minmax(26rem,0.9fr)]">
        <section
          className="min-w-0 rounded-xl border border-quotex-border bg-quotex-surface p-4 shadow-sm"
          aria-label="Template options"
        >
          <EditorTabs active={tab} onSelect={setTab}>
            <fieldset key={revision} className="min-w-0" disabled={busy !== null}>
              <Panel draft={draft} updateDraft={updateDraft} />
            </fieldset>
          </EditorTabs>
        </section>
        <aside
          className="min-w-0 rounded-xl border border-quotex-border bg-quotex-surface p-4 shadow-sm xl:sticky xl:top-20"
          aria-label="Preview"
        >
          <EditorPreview config={draft} />
        </aside>
      </div>

      <div className="sticky bottom-0 z-20 flex flex-wrap items-center gap-2 rounded-xl border border-quotex-border bg-quotex-surface p-4 shadow-lg">
        <button
          type="button"
          className={btnPrimary}
          disabled={busy !== null}
          onClick={() => void save()}
        >
          {busy === 'save' ? <span className="loading loading-spinner loading-sm" aria-hidden /> : null}
          Save
        </button>
        <button
          type="button"
          className={`${btnSecondary} hover:bg-quotex-error/10 hover:text-quotex-error`}
          disabled={busy !== null}
          onClick={() => {
            setResetError(null)
            setResetOpen(true)
          }}
        >
          Reset to default
        </button>
        <span role="status" className="text-sm text-quotex-text-muted">
          {dirty ? 'Unsaved changes' : ''}
        </span>
        <button
          type="button"
          className={`${btnSecondary} ms-auto`}
          disabled={busy !== null}
          onClick={() => guard.attempt(onClose)}
        >
          Back to list
        </button>
      </div>

      {/* Mounted one at a time: every ConfirmDialog uses the same title id. */}
      {resetOpen ? (
        <ConfirmDialog
          open
          title="Reset template to default?"
          confirmLabel="Reset"
          busy={busy === 'reset'}
          error={resetError}
          onConfirm={() => void reset()}
          onCancel={() => setResetOpen(false)}
        >
          Reset the <strong>{name}</strong> template to its built-in default? Your customization
          will be removed.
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
          Your changes to the {name} template have not been saved.
        </ConfirmDialog>
      ) : null}
    </>
  )
}
