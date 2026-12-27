import { useEffect, useState } from 'react'
import { fetchPrintTemplate, type DocumentType, type TemplateResponse } from '../api/printTemplates'
import { btnSecondary } from '../components/ui/classes'
import { PageHeader } from '../components/ui/PageHeader'
import { useToast } from '../components/ui/ToastProvider'
import { documentName, DOCUMENT_TYPES } from '../features/pdf/editor/options'
import { TemplateEditor } from '../features/pdf/editor/TemplateEditor'
import { TemplateList } from '../features/pdf/editor/TemplateList'
import { apiErrorMessage } from '../shared/apiError'

async function loadTemplates() {
  const responses = await Promise.all(
    DOCUMENT_TYPES.map((type) => fetchPrintTemplate(type.value)),
  )
  return responses.map((response) => response.data)
}

export default function PrintTemplatesPage() {
  const toast = useToast()
  const [templates, setTemplates] = useState<TemplateResponse[] | null>(null)
  const [failed, setFailed] = useState(false)
  const [attempt, setAttempt] = useState(0)
  const [editing, setEditing] = useState<DocumentType | null>(null)

  useEffect(() => {
    let cancelled = false
    loadTemplates()
      .then((loaded) => {
        if (!cancelled) setTemplates(loaded)
      })
      .catch((error: unknown) => {
        if (cancelled) return
        setFailed(true)
        toast.error(apiErrorMessage(error, 'Failed to load PDF templates.'))
      })
    return () => {
      cancelled = true
    }
  }, [attempt, toast])

  const template = templates?.find((item) => item.document_type === editing)

  function replace(saved: TemplateResponse) {
    setTemplates(
      (current) =>
        current?.map((item) => (item.document_type === saved.document_type ? saved : item)) ?? null,
    )
  }

  return (
    <div className="space-y-6">
      <PageHeader
        title={template ? 'Edit PDF Template' : 'PDF Templates'}
        description={
          template
            ? `How ${documentName(template.document_type).toLowerCase()} PDFs look and what they show.`
            : 'One template per document type. Edit it to change the PDF you send.'
        }
      />

      {template ? (
        <TemplateEditor
          key={template.document_type}
          template={template}
          onSaved={replace}
          onClose={() => setEditing(null)}
        />
      ) : templates ? (
        <TemplateList templates={templates} onEdit={(item) => setEditing(item.document_type)} />
      ) : failed ? (
        <div className="space-y-3 py-12 text-center">
          <p className="text-quotex-text-muted">The PDF templates didn't load.</p>
          <button
            type="button"
            className={btnSecondary}
            onClick={() => {
              setFailed(false)
              setAttempt((value) => value + 1)
            }}
          >
            Retry
          </button>
        </div>
      ) : (
        <div className="py-12 text-center" role="status" aria-label="Loading PDF templates">
          <span className="loading loading-spinner loading-md text-primary" aria-hidden />
        </div>
      )}
    </div>
  )
}
