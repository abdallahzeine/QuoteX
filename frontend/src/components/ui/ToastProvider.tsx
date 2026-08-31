import {
  createContext,
  use,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type SVGProps,
} from 'react'
import { createPortal } from 'react-dom'

export type ToastType = 'success' | 'error' | 'info' | 'warning'

export type ToastOptions = {
  /** Override the auto-dismiss delay in ms. Ignored when `persistent` is set. */
  duration?: number
  /** Never auto-dismiss; requires manual close. Errors are persistent by default. */
  persistent?: boolean
  /** Skip when an identical (type + message) toast is already visible. Default true. */
  dedupe?: boolean
  /** Update the toast with this key instead of stacking a new one. */
  key?: string
  /** Optional action button rendered inside the toast. */
  action?: { label: string; onClick: () => void }
}

type ToastItem = {
  id: number
  key?: string
  type: ToastType
  message: string
  action?: { label: string; onClick: () => void }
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

const DEFAULT_DURATION: Record<ToastType, number | null> = {
  success: 4000,
  info: 4500,
  warning: 6000,
  error: null, // persistent until dismissed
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

function ToastCard({ toast, onDismiss }: { toast: ToastItem; onDismiss: () => void }) {
  const { type, message, leaving, action } = toast
  const style = ICONS[type]
  return (
    <div
      role={type === 'error' ? 'alert' : 'status'}
      className={[
        'pointer-events-auto flex items-start gap-3 rounded-xl border border-quotex-border border-l-4 bg-quotex-surface px-4 py-3 shadow-xl',
        style.border,
        leaving ? 'animate-toast-out' : 'animate-toast-in',
      ].join(' ')}
    >
      <ToastIcon d={style.d} className={`mt-0.5 size-5 shrink-0 ${style.color}`} />
      <div className="min-w-0 flex-1">
        <p className="text-sm text-quotex-text whitespace-pre-line">{message}</p>
        {action ? (
          <button
            type="button"
            onClick={() => {
              action.onClick()
              onDismiss()
            }}
            className="mt-2 text-sm font-medium text-primary hover:underline"
          >
            {action.label}
          </button>
        ) : null}
      </div>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss notification"
        className="btn btn-ghost btn-xs btn-circle shrink-0"
      >
        <ToastIcon d="M6 18L18 6M6 6l12 12" className="size-4" />
      </button>
    </div>
  )
}

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([])
  const timersRef = useRef(new Map<number, ReturnType<typeof setTimeout>>())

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
        const timer = timersRef.current.get(target.id)
        if (timer) {
          clearTimeout(timer)
          timersRef.current.delete(target.id)
        }
        setTimeout(() => removeToast(target.id), EXIT_MS)
        return prev.map((t) => (t.id === target.id ? { ...t, leaving: true } : t))
      })
    },
    [removeToast],
  )

  const show = useCallback(
    (type: ToastType, message: string, options: ToastOptions = {}) => {
      const { duration, persistent, dedupe = true, key, action } = options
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
              t.id === existing.id ? { ...t, message, action } : t,
            )
          }
        }
        return [...prev, { id, key, type, message, action, leaving: false }]
      })

      const effectiveDuration = persistent ? null : (duration ?? DEFAULT_DURATION[type])
      if (effectiveDuration != null) {
        const timer = setTimeout(() => dismiss(id), effectiveDuration)
        timersRef.current.set(id, timer)
      }
    },
    [dismiss],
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

  useEffect(() => {
    const timers = timersRef.current
    return () => {
      timers.forEach(clearTimeout)
      timers.clear()
    }
  }, [])

  return (
    <ToastContext value={api}>
      {children}
      {createPortal(
        <div
          className="fixed top-4 right-4 left-4 sm:left-auto sm:w-96 z-[9999] flex flex-col items-stretch gap-2 pointer-events-none"
          role="region"
          aria-label="Notifications"
          aria-live="polite"
        >
          {toasts.map((t) => (
            <ToastCard key={t.id} toast={t} onDismiss={() => dismiss(t.id)} />
          ))}
        </div>,
        document.body,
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