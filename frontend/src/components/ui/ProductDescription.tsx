import { useState } from 'react'
import { productDescription } from '../../shared/productDescription'

type Props = { name: string; description: string; className?: string }

/** A product's description under its name: two lines, the rest on hover or click. */
export function ProductDescription({ name, description, className = '' }: Props) {
  const [open, setOpen] = useState(false)
  const text = productDescription(name, description)
  if (!text) return null
  return (
    <button
      type="button"
      dir="auto"
      title={text}
      aria-expanded={open}
      onClick={() => setOpen(!open)}
      className={`w-full text-start text-sm text-quotex-text-muted whitespace-pre-line break-words cursor-pointer ${open ? 'block' : 'line-clamp-2'} ${className}`}
    >
      {text}
    </button>
  )
}
