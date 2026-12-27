// pdfcn components are not rendered by React: Takumi's serializer calls them as
// plain functions. The theme is therefore a module variable and the "hook"
// below is an ordinary function. Keep React Compiler away from this folder
// (see vite.config.ts), or it would add real hooks to it.
import { isValidElement, type ReactNode } from 'react'
import { professionalTheme } from './themes/professional'
import type { PdfcnTheme } from './types'

let serializedTheme: PdfcnTheme = professionalTheme

type PdfcnThemeProviderProps = {
  theme: PdfcnTheme
  children: ReactNode
}

export function PdfcnThemeProvider({ theme, children }: PdfcnThemeProviderProps) {
  serializedTheme = theme
  if (!isValidElement(children) || typeof children.type !== 'function') return children
  return (children.type as (props: unknown) => ReactNode)(children.props)
}

export function usePdfcnTheme(): PdfcnTheme {
  return serializedTheme
}
