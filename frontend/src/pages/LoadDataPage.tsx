import { isAxiosError } from 'axios'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  loadOldData,
  previewOldData,
  type DataCounts,
  type DataLoadResult,
  type DataPreview,
} from '../api/dataImport'
import { ConfirmDialog } from '../components/ui/ConfirmDialog'
import { FormField } from '../components/ui/FormField'
import { PageHeader } from '../components/ui/PageHeader'
import { Panel } from '../components/ui/Panel'
import { btnPrimary, btnSecondary } from '../components/ui/classes'
import { useLeaveGuard } from '../features/pdf/editor/useLeaveGuard'
import { apiErrorMessage } from '../shared/apiError'
import { formatDate } from '../shared/format'

const COUNTS: [keyof DataCounts, string, string][] = [
  ['quotes', 'quote', 'Quotes'],
  ['delivery_notes', 'delivery note', 'Delivery notes'],
  ['products', 'product', 'Products'],
  ['customers', 'customer', 'Customers'],
  ['companies', 'company', 'Companies'],
  ['taxes', 'tax profile', 'Tax profiles'],
]

const fileInputClass =
  'file-input file-input-bordered w-full max-w-xl border-quotex-border bg-quotex-bg text-quotex-text'

function counted(count: number, one: string): string {
  if (count === 1) return `1 ${one}`
  return `${count} ${one.endsWith('y') ? `${one.slice(0, -1)}ies` : `${one}s`}`
}

function heading(text: string) {
  return <h2 className="text-lg font-semibold text-quotex-text">{text}</h2>
}

/** The answer to a load that would delete data nobody has confirmed yet. */
function replaceNeeded(err: unknown): DataCounts | null {
  if (!isAxiosError<{ code?: string; live?: DataCounts }>(err)) return null
  const data = err.response?.data
  return data?.code === 'replace_needed' && data.live ? data.live : null
}

export default function LoadDataPage() {
  const [file, setFile] = useState<File | null>(null)
  const [logos, setLogos] = useState<File[]>([])
  const [preview, setPreview] = useState<DataPreview | null>(null)
  const [result, setResult] = useState<DataLoadResult | null>(null)
  const [checking, setChecking] = useState(false)
  const [loading, setLoading] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [error, setError] = useState<string | null>(null)
  // An answer for a file that is no longer chosen is dropped.
  const latestCheck = useRef(0)
  const resultHeading = useRef<HTMLHeadingElement>(null)
  const guard = useLeaveGuard(loading)

  useEffect(() => {
    if (result) resultHeading.current?.focus()
  }, [result])

  async function check(database: File) {
    const mine = ++latestCheck.current
    setChecking(true)
    setError(null)
    try {
      const res = await previewOldData(database)
      if (mine === latestCheck.current) setPreview(res.data)
    } catch (err) {
      if (mine === latestCheck.current) {
        setPreview(null)
        setError(apiErrorMessage(err, 'QuoteX could not check this file.'))
      }
    } finally {
      if (mine === latestCheck.current) setChecking(false)
    }
  }

  function chooseFile(next: File | null) {
    latestCheck.current += 1
    setFile(next)
    setLogos([])
    setPreview(null)
    setResult(null)
    setError(null)
    setChecking(false)
    if (next) void check(next)
  }

  async function load(replace: boolean) {
    if (!file) return
    setConfirming(false)
    setLoading(true)
    setError(null)
    try {
      const res = await loadOldData(file, logos, replace)
      setResult(res.data)
      setPreview(null)
    } catch (err) {
      const live = replaceNeeded(err)
      if (live && preview) {
        // Data appeared since the file was checked: ask with today's numbers.
        setPreview({ ...preview, live, replaces: true })
        setConfirming(true)
      } else {
        setError(apiErrorMessage(err, 'QuoteX could not load the data.'))
      }
    } finally {
      setLoading(false)
      guard.stay()
    }
  }

  const chosenLogos = new Set(logos.map((logo) => logo.name.toLowerCase()))
  const notChosen = preview?.logos.filter((name) => !chosenLogos.has(name.toLowerCase())) ?? []
  const blocked = !!preview?.problems.length

  return (
    <div className="space-y-8">
      <PageHeader title="Load old data" description="Bring your data from an older QuoteX" />

      <Panel header={heading('1. Choose the database file')} padded>
        <div className="space-y-4">
          <div className="space-y-2 text-sm text-quotex-text-muted">
            <p>
              The file is named <code>db.sqlite3</code>. Close the old QuoteX first. Look here:
            </p>
            <ul className="list-disc pl-6 space-y-1">
              <li>
                Next to the old <code>QuoteX.exe</code>.
              </li>
              <li>
                QuoteX 0.2: <code>QuoteX 0.2\QuoteX\db.sqlite3</code>
              </li>
              <li>
                Later versions: <code>%LOCALAPPDATA%\QuoteX\data</code>
              </li>
            </ul>
            <p>Your old file is only read. It is not changed.</p>
          </div>
          <FormField label="Old database file" htmlFor="old_database">
            <input
              id="old_database"
              type="file"
              accept=".sqlite3,.sqlite,.db"
              disabled={loading}
              onChange={(e) => chooseFile(e.target.files?.[0] ?? null)}
              className={fileInputClass}
            />
          </FormField>
        </div>
      </Panel>

      {checking ? (
        <p role="status" className="flex items-center gap-3 text-quotex-text-muted">
          <span className="loading loading-spinner loading-md text-primary" aria-hidden />
          Checking the file…
        </p>
      ) : null}

      {preview ? (
        <Panel header={heading('2. Check what is in it')} padded>
          <div className="space-y-4">
            <p className="text-quotex-text">
              {preview.kind === '0.2'
                ? 'This is data from QuoteX 0.2.'
                : 'This is data from a later version of QuoteX.'}
              {preview.quote_dates.first && preview.quote_dates.last
                ? ` Its quotes are from ${formatDate(preview.quote_dates.first)} to ${formatDate(preview.quote_dates.last)}.`
                : ''}
            </p>
            <div className="overflow-x-auto">
              <table className="table w-full max-w-xl">
                <caption className="sr-only">Records in the old file and in QuoteX now</caption>
                <thead>
                  <tr className="border-b border-quotex-border">
                    <td />
                    <th scope="col" className="text-right text-quotex-text">
                      In the old file
                    </th>
                    <th scope="col" className="text-right text-quotex-text">
                      In QuoteX now
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {COUNTS.map(([key, , label]) => (
                    <tr key={key} className="border-b border-quotex-border">
                      <th scope="row" className="font-medium text-quotex-text">
                        {label}
                      </th>
                      <td className="text-right text-quotex-text">{preview.counts[key]}</td>
                      <td className="text-right text-quotex-text-muted">{preview.live[key]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            {blocked ? (
              <div role="alert" className="space-y-1 text-quotex-error break-words">
                <p className="font-semibold">This file cannot be loaded. Nothing was changed.</p>
                {preview.problems.map((problem) => (
                  <p key={problem}>{problem}</p>
                ))}
              </div>
            ) : null}

            {!blocked && preview.logos.length > 0 ? (
              <FormField label="Company logos (optional)" htmlFor="old_logos">
                <p id="old_logos_help" className="text-sm text-quotex-text-muted break-words">
                  Logos are separate files. They are in the old folder{' '}
                  <code>media\company_logos</code>. Select these: {preview.logos.join(', ')}
                </p>
                <input
                  id="old_logos"
                  type="file"
                  multiple
                  accept="image/*"
                  disabled={loading}
                  aria-describedby="old_logos_help"
                  onChange={(e) => setLogos(Array.from(e.target.files ?? []))}
                  className={fileInputClass}
                />
                {logos.length > 0 ? (
                  <p role="status" className="text-sm text-quotex-text-muted break-words">
                    {notChosen.length
                      ? `Still not selected: ${notChosen.join(', ')}`
                      : 'All logos are selected.'}
                  </p>
                ) : null}
              </FormField>
            ) : null}
          </div>
        </Panel>
      ) : null}

      {error ? (
        <div className="space-y-3">
          <p role="alert" className="text-quotex-error break-words">
            {error}
          </p>
          {file ? (
            <button type="button" onClick={() => void check(file)} className={btnSecondary}>
              Try again
            </button>
          ) : null}
        </div>
      ) : null}

      {preview && !blocked ? (
        <Panel header={heading('3. Load the data')} padded>
          <div className="space-y-4">
            <p className="text-quotex-text">
              {preview.replaces
                ? 'The data in QuoteX now will be replaced. It is not merged. A backup is made first.'
                : 'Your login and AI settings stay as they are.'}
            </p>
            <button
              type="button"
              disabled={loading || checking}
              aria-busy={loading}
              onClick={() => (preview.replaces ? setConfirming(true) : void load(false))}
              className={btnPrimary}
            >
              {loading ? (
                <span className="loading loading-spinner loading-sm" aria-hidden />
              ) : null}
              Load data
            </button>
            {loading ? (
              <p role="status" className="text-quotex-text-muted">
                Loading your data. This can take a minute. Do not close QuoteX.
              </p>
            ) : null}
          </div>
        </Panel>
      ) : null}

      {result ? (
        <Panel
          header={
            <h2
              ref={resultHeading}
              tabIndex={-1}
              className="text-lg font-semibold text-quotex-success"
            >
              Your data is loaded
            </h2>
          }
          padded
        >
          <div className="space-y-4 text-quotex-text">
            <ul className="list-disc pl-6">
              {COUNTS.map(([key, one]) => (
                <li key={key}>{counted(result.counts[key], one)}</li>
              ))}
            </ul>
            {result.backup ? (
              <p className="break-words">
                The data you had before is saved in the backups folder as{' '}
                <code>{result.backup}</code>.
              </p>
            ) : null}
            {result.missing_logos.length > 0 ? (
              <p className="break-words">
                These companies have no logo yet: {result.missing_logos.join(', ')}. You can add it
                on the{' '}
                <Link to="/companies/" className="link link-primary">
                  Companies
                </Link>{' '}
                page.
              </p>
            ) : null}
            <Link to="/quotes/" className={btnPrimary}>
              Go to Quotes
            </Link>
          </div>
        </Panel>
      ) : null}

      {/* Mounted one at a time: every ConfirmDialog uses the same title id. */}
      {loading && guard.asking ? (
        <ConfirmDialog
          open
          title="Data is still loading"
          confirmLabel="Leave"
          cancelLabel="Stay"
          onConfirm={guard.leave}
          onCancel={guard.stay}
        >
          <p>Stay on this page to see the result.</p>
        </ConfirmDialog>
      ) : (
        <ConfirmDialog
          open={confirming && !!preview}
          title="Replace your data?"
          confirmLabel="Replace data"
          onConfirm={() => void load(true)}
          onCancel={() => setConfirming(false)}
        >
          {preview ? (
            <div className="space-y-3">
              <p>This deletes what is in QuoteX now:</p>
              <ul>
                {COUNTS.map(([key, one]) => (
                  <li key={key} className="font-semibold text-quotex-text">
                    {counted(preview.live[key], one)}
                  </li>
                ))}
              </ul>
              <p>
                Then it loads the old data. A backup is made first. PDF templates are replaced only
                if the old file has its own.
              </p>
            </div>
          ) : null}
        </ConfirmDialog>
      )}
    </div>
  )
}
