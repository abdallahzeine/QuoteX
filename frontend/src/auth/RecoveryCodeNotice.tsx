import { useState } from 'react'
import { btnPrimary, btnSecondary } from '../components/ui/classes'

type Props = {
  code: string
  doneLabel: string
  onDone: () => void
}

/** A new recovery code: the one time it can be read. */
export function RecoveryCodeNotice({ code, doneLabel, onDone }: Props) {
  const [copied, setCopied] = useState<boolean | null>(null)

  async function copy() {
    try {
      await navigator.clipboard.writeText(code)
      setCopied(true)
    } catch {
      setCopied(false)
    }
  }

  return (
    <div className="space-y-4">
      <h3 className="text-lg font-semibold text-quotex-text">Write down your recovery code</h3>
      <p className="text-sm text-quotex-text">
        It is shown only this once. It is the only way back in if you forget your password:
        without the password and this code there is no way in.
      </p>
      <output
        aria-label="Recovery code"
        className="block select-all break-words rounded-lg border border-quotex-border bg-quotex-bg p-3 text-center font-mono text-base tracking-wide text-quotex-text"
      >
        {code}
      </output>
      {copied === false ? (
        <p role="alert" className="text-sm text-quotex-error">
          Could not copy. Write the code down by hand.
        </p>
      ) : null}
      <div className="flex flex-wrap justify-end gap-2">
        <button type="button" onClick={() => void copy()} className={btnSecondary}>
          {copied ? 'Copied' : 'Copy'}
        </button>
        <button type="button" onClick={onDone} className={btnPrimary}>
          {doneLabel}
        </button>
      </div>
    </div>
  )
}
