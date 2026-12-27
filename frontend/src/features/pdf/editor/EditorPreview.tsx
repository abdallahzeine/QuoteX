import { useMemo } from 'react'
import type { TemplateConfig } from '../../../api/printTemplates'
import { btnSecondary } from '../../../components/ui/classes'
import { PdfPreview } from '../components/PdfPreview'
import { useRenderedPdf } from '../components/useRenderedPdf'
import { sampleModelFor } from '../samples'

const PREVIEW_DELAY_MS = 250

/** The draft rendered over sample data, a moment after the last change. */
export function EditorPreview({ config }: { config: TemplateConfig }) {
  const documentType = config.document_type
  const model = useMemo(() => sampleModelFor(documentType), [documentType])
  const { pdf, rendering, error, retry } = useRenderedPdf(config, model, PREVIEW_DELAY_MS)

  return (
    <div className="space-y-2">
      <h2 className="text-base font-semibold text-quotex-text">Preview with sample data</h2>
      {error ? (
        <div role="alert" className="flex flex-wrap items-center gap-2 text-sm text-quotex-error">
          <span>{error}</span>
          <button type="button" className={`${btnSecondary} btn-sm`} onClick={retry}>
            Retry
          </button>
        </div>
      ) : null}
      {/* The height leaves room for the app bar above and the save bar below. */}
      <PdfPreview
        data={pdf?.bytes ?? null}
        label="Template preview"
        updating={rendering}
        className="max-h-[70dvh] min-h-64 xl:h-[calc(100dvh-19rem)] xl:max-h-none"
      />
    </div>
  )
}
