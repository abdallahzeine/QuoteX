import type { KeyboardEvent, ReactNode } from 'react'

const EDITOR_TABS = [
  { id: 'columns', label: 'Columns' },
  { id: 'sections', label: 'Sections' },
  { id: 'fields', label: 'Fields' },
  { id: 'text', label: 'Text blocks' },
  { id: 'design', label: 'Design' },
  { id: 'details', label: 'Details' },
] as const

export type EditorTab = (typeof EDITOR_TABS)[number]['id']

export function EditorTabs({
  active,
  onSelect,
  children,
}: {
  active: EditorTab
  onSelect: (tab: EditorTab) => void
  children: ReactNode
}) {
  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    const index = EDITOR_TABS.findIndex((tab) => tab.id === active)
    const last = EDITOR_TABS.length - 1
    const next = {
      ArrowRight: index === last ? 0 : index + 1,
      ArrowLeft: index === 0 ? last : index - 1,
      Home: 0,
      End: last,
    }[event.key]
    if (next === undefined) return
    event.preventDefault()
    onSelect(EDITOR_TABS[next].id)
    event.currentTarget.querySelectorAll<HTMLElement>('[role="tab"]')[next]?.focus()
  }

  return (
    <>
      <div
        className="mb-4 flex flex-wrap gap-1 rounded-xl border border-quotex-border bg-quotex-bg p-1"
        role="tablist"
        aria-label="Template options"
        onKeyDown={onKeyDown}
      >
        {EDITOR_TABS.map((tab) => (
          <button
            key={tab.id}
            id={`template-tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={active === tab.id}
            aria-controls="template-tabpanel"
            tabIndex={active === tab.id ? 0 : -1}
            className={`flex-auto rounded-lg px-3 py-2 text-sm font-medium transition-colors ${
              active === tab.id
                ? 'bg-quotex-surface text-quotex-text shadow-sm'
                : 'text-quotex-text-muted hover:text-quotex-text'
            }`}
            onClick={() => onSelect(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>
      <div id="template-tabpanel" role="tabpanel" aria-labelledby={`template-tab-${active}`}>
        {children}
      </div>
    </>
  )
}
