import {
  createContext,
  use,
  useCallback,
  useEffect,
  useMemo,
  useState,
  useSyncExternalStore,
  type ReactNode,
  type SVGProps,
} from 'react'
import { createPortal } from 'react-dom'

type ToastType = 'success' | 'error' | 'info' | 'warning'

type ToastAction = { label: string; onClick: () => void }

type ToastOptions = {
  /** Never auto-dismiss; requires manual close. */
  persistent?: boolean
  /** Skip when an identical (type + message) toast is already visible. Default true. */
  dedupe?: boolean
  /** Update the toast with this key instead of stacking a new one. */
  key?: string
  /** Buttons rendered inside the toast. */
  actions?: ToastAction[]
}

type ToastItem = {
  id: number
  key?: string
  type: ToastType
  message: string
  actions?: ToastAction[]
  persistent: boolean
  leaving: boolean
}

type ToastApi = {
  success: (message: string, options?: ToastOptions) => void
  error: (message: string, options?: ToastOptions) => void
  info: (message: string, options?: ToastOptions) => void
  warning: (message: string, options?: ToastOptions) => void
  dismiss: (keyOrId: string | number) => void
}

const ToastContext = createContext<ToastApi | null>(null)

const DURATION: Record<ToastType, number> = {
  success: 4000,
  info: 4500,
  warning: 6000,
  error: 10000,
}

const EXIT_MS = 220

let nextId = 1

function ToastIcon({ d, ...props }: { d: string } & SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      {...props}
    >
      <path d={d} />
    </svg>
  )
}

const ICONS: Record<ToastType, { d: string; border: string; color: string }> = {
  success: {
    d: 'M5 13l4 4L19 7',
    border: 'border-l-quotex-success',
    color: 'text-quotex-success',
  },
  error: {
    d: 'M6 18L18 6M6 6l12 12',
    border: 'border-l-quotex-error',
    color: 'text-quotex-error',
  },
  info: {
    d: 'M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z',
    border: 'border-l-primary',
    color: 'text-primary',
  },
  warning: {
    d: 'M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z',
    border: 'border-l-quotex-accent',
    color: 'text-quotex-accent',
  },
}

function ToastCard({ toast, dismiss }: { toast: ToastItem; dismiss: (id: number) => void }) {
  const { id, type, message, leaving, actions, persistent } = toast
  const style = ICONS[type]
  // A message with buttons stays long enough to use them.
  const duration = actions ? Math.max(DURATION[type], 10000) : DURATION[type]
  const [hovered, setHovered] = useState(false)
  const [focused, setFocused] = useState(false)
  const paused = hovered || focused

  // Restarts from the full time once it is no longer hovered or focused.
  useEffect(() => {
    if (persistent || paused) return
    const timer = setTimeout(() => dismiss(id), duration)
    return () => clearTimeout(timer)
  }, [persistent, paused, dismiss, id, duration])

  return (
    <div
      role={type === 'error' ? 'alert' : 'status'}
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
      onFocus={() => setFocused(true)}
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setFocused(false)
      }}
      className={[
        'pointer-events-auto flex items-start gap-3 rounded-xl border border-quotex-border border-l-4 bg-quotex-surface px-4 py-3 shadow-xl',
        style.border,
        leaving ? 'animate-toast-out' : 'animate-toast-in',
      ].join(' ')}
    >
      <ToastIcon d={style.d} className={`mt-0.5 size-5 shrink-0 ${style.color}`} />
      <div className="min-w-0 flex-1">
        <p className="text-sm text-quotex-text whitespace-pre-line break-words">{message}</p>
        {actions ? (
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1">
            {actions.map((action) => (
              <button
                key={action.label}
                type="button"
                onClick={() => {
                  action.onClick()
                  dismiss(id)
                }}
                className="text-sm font-medium text-primary hover:underline"
              >
                {action.label}
              </button>
            ))}
          </div>
        ) : null}
      </div>
      <button
        type="button"
        onClick={() => dismiss(id)}
        aria-label="Dismiss notification"
        className="btn btn-ghost btn-xs btn-circle shrink-0"
      >
        <ToastIcon d="M6 18L18 6M6 6l12 12" className="size-4" />
      </button>
    </div>
  )
}

// A modal dialog covers the page and makes it inert, so while one is open the
// toasts have to live inside it to be seen and clicked.
function watchDialogs(onChange: () => void) {
  const observer = new MutationObserver(onChange)
  observer.observe(document.body, { subtree: true, childList: true, attributeFilter: ['open'] })
  return () => observer.disconnect()
}

function topDialog(): HTMLElement | null {
  const open = document.querySelectorAll<HTMLDialogElement>('dialog[open]')
  return open[open.length - 1] ?? null
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const dialog = useSyncExternalStore(watchDialogs, topDialog)

  const removeToast = useCallback((id: number) => {
    setToasts((prev) => prev.filter((t) => t.id !== id))
  }, [])

  const dismiss = useCallback(
    (keyOrId: string | number) => {
      setToasts((prev) => {
        const target = prev.find((t) =>
          typeof keyOrId === 'string' ? t.key === keyOrId : t.id === keyOrId,
        )
        if (!target || target.leaving) return prev
        setTimeout(() => removeToast(target.id), EXIT_MS)
        return prev.map((t) => (t.id === target.id ? { ...t, leaving: true } : t))
      })
    },
    [removeToast],
  )

  const show = useCallback(
    (type: ToastType, message: string, options: ToastOptions = {}) => {
      // An empty message is one there is no need to show.
      if (!message) return
      const { persistent = false, dedupe = true, key, actions } = options
      const id = nextId++

      setToasts((prev) => {
        if (
          dedupe &&
          prev.some((t) => !t.leaving && t.type === type && t.message === message)
        ) {
          return prev
        }
        if (key) {
          const existing = prev.find((t) => !t.leaving && t.key === key)
          if (existing) {
            return prev.map((t) =>
              t.id === existing.id ? { ...t, message, actions, persistent } : t,
            )
          }
        }
        return [...prev, { id, key, type, message, actions, persistent, leaving: false }]
      })
    },
    [],
  )

  const api = useMemo<ToastApi>(
    () => ({
      success: (m, o) => show('success', m, o),
      error: (m, o) => show('error', m, o),
      info: (m, o) => show('info', m, o),
      warning: (m, o) => show('warning', m, o),
      dismiss,
    }),
    [show, dismiss],
  )

  return (
    <ToastContext value={api}>
      {children}
      {createPortal(
        <div
          // Bottom centre: clear of header actions, row buttons and form buttons.
          className="fixed bottom-4 inset-x-4 mx-auto max-w-md z-[9999] flex flex-col items-stretch gap-2 pointer-events-none"
          role="region"
          aria-label="Notifications"
          aria-live="polite"
        >
          {toasts.map((t) => (
            <ToastCard key={t.id} toast={t} dismiss={dismiss} />
          ))}
        </div>,
        dialog ?? document.body,
      )}
    </ToastContext>
  )
}

// eslint-disable-next-line react-refresh/only-export-components -- context hook accessor used across pages
export function useToast() {
  const ctx = use(ToastContext)
  if (!ctx) throw new Error('useToast must be used within ToastProvider')
  return ctx
}