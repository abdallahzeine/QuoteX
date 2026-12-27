import type { PdfcnTheme } from '../types'
import { blueprintTheme } from './blueprint'
import { corporateTheme } from './corporate'
import { elegantTheme } from './elegant'
import { executiveTheme } from './executive'
import { forestTheme } from './forest'
import { minimalTheme } from './minimal'
import { modernTheme } from './modern'
import { professionalTheme } from './professional'
import { vividTheme } from './vivid'

export const PDF_THEMES = {
  blueprint: blueprintTheme,
  corporate: corporateTheme,
  elegant: elegantTheme,
  executive: executiveTheme,
  forest: forestTheme,
  minimal: minimalTheme,
  modern: modernTheme,
  professional: professionalTheme,
  vivid: vividTheme,
} satisfies Record<string, PdfcnTheme>
