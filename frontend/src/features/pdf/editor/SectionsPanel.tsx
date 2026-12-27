import type { TemplateSection } from '../../../api/printTemplates'
import { inputClass } from '../../../components/ui/classes'
import { MoveButtons, panelItem, Toggle } from './controls'
import { swapped, type PanelProps } from './draft'
import { LIMITS, SECTIONS } from './options'

export function SectionsPanel({ draft, updateDraft }: PanelProps) {
  // The footer is the page band, so its position means nothing: list it last
  // and leave it out of reordering.
  const movable = draft.sections.filter((section) => section.id !== 'footer')
  const listed = [...movable, ...draft.sections.filter((section) => section.id === 'footer')]

  function change(id: string, changes: Partial<TemplateSection>) {
    updateDraft((current) => ({
      ...current,
      sections: current.sections.map((section) =>
        section.id === id ? { ...section, ...changes } : section,
      ),
    }))
  }

  function relabel(id: string, label: string) {
    updateDraft((current) => ({
      ...current,
      // An empty heading is the same as none, so drop the key.
      sections: current.sections.map((section) => {
        if (section.id !== id) return section
        if (label) return { ...section, label }
        return { id: section.id, visible: section.visible }
      }),
    }))
  }

  function move(index: number, offset: -1 | 1) {
    const from = movable[index].id
    const to = movable[index + offset].id
    updateDraft((current) => ({
      ...current,
      sections: swapped(
        current.sections,
        current.sections.findIndex((section) => section.id === from),
        current.sections.findIndex((section) => section.id === to),
      ),
    }))
  }

  return (
    <div className="space-y-3">
      <p className="text-xs text-quotex-text-muted">
        Show, hide, reorder and give a heading to the parts of the document.
      </p>
      <ol className="space-y-2" aria-label="Sections">
        {listed.map((section, index) => {
          const meta = SECTIONS[section.id]
          return (
            <li key={section.id} className={panelItem}>
              <div className="flex flex-wrap items-center gap-2">
                <div className="flex min-w-36 flex-1">
                  <Toggle
                    name={meta.name}
                    checked={section.visible}
                    onChange={(visible) => change(section.id, { visible })}
                  />
                </div>
                <input
                  className={`${inputClass} w-full sm:w-44`}
                  dir="auto"
                  aria-label={`${meta.name} heading`}
                  placeholder={meta.headingHint}
                  value={section.label ?? ''}
                  maxLength={LIMITS.label}
                  onChange={(event) => relabel(section.id, event.target.value)}
                />
                {section.id !== 'footer' ? (
                  <MoveButtons
                    name={meta.name}
                    first={index === 0}
                    last={index === movable.length - 1}
                    onMove={(offset) => move(index, offset)}
                  />
                ) : null}
              </div>
              <p className="mt-1 ps-7 text-xs text-quotex-text-muted">{meta.description}</p>
            </li>
          )
        })}
      </ol>
    </div>
  )
}
