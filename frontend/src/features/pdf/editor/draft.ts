import type { TemplateConfig } from '../../../api/printTemplates'

export type UpdateDraft = (updater: (current: TemplateConfig) => TemplateConfig) => void

export type PanelProps = {
  draft: TemplateConfig
  updateDraft: UpdateDraft
}

export function cloneConfig(config: TemplateConfig): TemplateConfig {
  return structuredClone(config)
}

/** Deep equality of plain JSON values; object key order does not matter. */
export function sameValue(left: unknown, right: unknown): boolean {
  if (left === right) return true
  if (typeof left !== 'object' || typeof right !== 'object' || !left || !right) return false
  const leftKeys = Object.keys(left)
  if (leftKeys.length !== Object.keys(right).length) return false
  return leftKeys.every(
    (key) =>
      key in right &&
      sameValue(
        (left as Record<string, unknown>)[key],
        (right as Record<string, unknown>)[key],
      ),
  )
}

export function swapped<T>(items: T[], first: number, second: number): T[] {
  if (first < 0 || second < 0 || first >= items.length || second >= items.length) return items
  const next = [...items]
  next[first] = items[second]
  next[second] = items[first]
  return next
}

export function newId(prefix: string, taken: { id: string }[]) {
  const stamp = Date.now().toString(36)
  let id = `${prefix}-${stamp}`
  for (let n = 2; taken.some((item) => item.id === id); n += 1) id = `${prefix}-${stamp}-${n}`
  return id
}
