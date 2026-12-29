import { api } from './client'

export type DataCounts = {
  quotes: number
  delivery_notes: number
  products: number
  customers: number
  companies: number
  taxes: number
}

export type DataPreview = {
  kind: '0.2' | 'later'
  /** What the old file holds. */
  counts: DataCounts
  quote_dates: { first: string | null; last: string | null }
  /** File names of the company logos the old file asks for. */
  logos: string[]
  /** Reasons the file cannot be loaded. */
  problems: string[]
  /** What QuoteX holds now. */
  live: DataCounts
  /** Loading deletes data, so it has to be confirmed. */
  replaces: boolean
}

export type DataLoadResult = {
  kind: DataPreview['kind']
  counts: DataCounts
  /** File name of the backup, when there was data to replace. */
  backup: string | null
  /** Companies whose logo was not supplied. */
  missing_logos: string[]
}

export function previewOldData(database: File) {
  const form = new FormData()
  form.append('database', database)
  return api.post<DataPreview>('/api/data-import/preview/', form)
}

export function loadOldData(database: File, logos: File[], replace: boolean) {
  const form = new FormData()
  form.append('database', database)
  logos.forEach((logo) => form.append('logos', logo))
  if (replace) form.append('replace', 'true')
  return api.post<DataLoadResult>('/api/data-import/', form)
}
