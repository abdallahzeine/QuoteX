import type { TemplateResponse } from '../../../api/printTemplates'
import { btnSecondary } from '../../../components/ui/classes'
import { documentName } from './options'

function lastUpdated(value: string | null) {
  if (!value) return 'Built-in template'
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return 'Recently updated'
  return `Updated ${new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' }).format(date)}`
}

export function TemplateList({
  templates,
  onEdit,
}: {
  templates: TemplateResponse[]
  onEdit: (template: TemplateResponse) => void
}) {
  return (
    <section
      className="overflow-hidden rounded-xl border border-quotex-border bg-quotex-surface shadow-sm"
      aria-label="PDF templates"
    >
      <div className="overflow-x-auto">
        <table className="table w-full">
          <thead className="bg-quotex-bg/50">
            <tr className="border-b border-quotex-border">
              <th className="px-5 font-semibold text-quotex-text">Template</th>
              <th className="px-5 font-semibold text-quotex-text">Status</th>
              <th className="px-5 font-semibold text-quotex-text">Last updated</th>
              <th className="px-5 text-right font-semibold text-quotex-text">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-quotex-border">
            {templates.map((template) => {
              const name = documentName(template.document_type)
              return (
                <tr key={template.document_type} className="hover:bg-quotex-bg/30">
                  <td className="px-5 py-4 font-semibold text-quotex-text">{name}</td>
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
                    {lastUpdated(template.updated_at)}
                  </td>
                  <td className="px-5 py-4 text-right">
                    <button
                      type="button"
                      className={`${btnSecondary} btn-sm`}
                      aria-label={`Edit ${name} template`}
                      onClick={() => onEdit(template)}
                    >
                      Edit
                    </button>
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </section>
  )
}
