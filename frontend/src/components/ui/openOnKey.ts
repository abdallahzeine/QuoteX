import type { KeyboardEvent } from 'react'

/** Enter or Space on a read-only field that opens a picker, as on a button. */
export function openOnKey(open: () => void) {
  return (e: KeyboardEvent) => {
    if (e.key !== 'Enter' && e.key !== ' ') return
    e.preventDefault()
    open()
  }
}
