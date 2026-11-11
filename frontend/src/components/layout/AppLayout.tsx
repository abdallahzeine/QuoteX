import { agentNavItem } from '../../features/agent'
import { useEffect, useRef, useState, type MouseEvent, type RefObject } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { useSession } from '../../auth/session'
import { PageHeaderTargetContext } from '../ui/PageHeader'
import { useToast } from '../ui/ToastProvider'

type NavItem = {
  to?: string
  label: string
  d: string
  end?: boolean
  children?: NavItem[]
}

// eslint-disable-next-line react-refresh/only-export-components -- navigation metadata is useful to tests and shell integrations
export const NAV: NavItem[] = [
  agentNavItem,
  {
    to: '/',
    end: true,
    label: 'Dashboard',
    d: 'M3 12l2-2m0 0l7-7 7 7M5 10v10a1 1 0 001 1h3m10-11l2 2m-2-2v10a1 1 0 01-1 1h-3m-6 0a1 1 0 001-1v-4a1 1 0 011-1h2a1 1 0 011 1v4a1 1 0 001 1m-6 0h6',
  },
  {
    to: '/products/',
    label: 'Products',
    d: 'M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10M4 7v10l8 4',
  },
  {
    label: 'Sales',
    d: 'M15.75 10.5V6a3.75 3.75 0 10-7.5 0v4.5m11.356-1.993l1.263 12c.07.665-.45 1.243-1.119 1.243H4.25a1.125 1.125 0 01-1.12-1.243l1.264-12A1.125 1.125 0 015.513 7.5h12.974c.576 0 1.059.435 1.119 1.007z',
    children: [
      {
        to: '/quotes/',
        label: 'Quotes',
        d: 'M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z',
      },
      {
        to: '/sales-orders/',
        label: 'Sales Orders',
        d: 'M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4',
      },
      {
        to: '/delivery-notes/',
        label: 'Delivery Notes',
        d: 'M9 17a2 2 0 11-4 0 2 2 0 014 0zM19 17a2 2 0 11-4 0 2 2 0 014 0zM13 16V6a1 1 0 00-1-1H4a1 1 0 00-1 1v10m10 0H3m10 0h2m4 0h1a1 1 0 001-1v-4.586a1 1 0 00-.293-.707l-3.414-3.414A1 1 0 0016.586 6H13',
      },
      {
        to: '/invoices/',
        label: 'Invoices',
        d: 'M7 3h10a2 2 0 012 2v14a2 2 0 01-2 2H7a2 2 0 01-2-2V5a2 2 0 012-2zm3 5h4m-4 4h4m-4 4h2',
      },
    ],
  },
  {
    to: '/customers/',
    label: 'Customers',
    d: 'M16 7a4 4 0 11-8 0 4 4 0 018 0zM12 14a7 7 0 00-7 7h14a7 7 0 00-7-7z',
  },
  {
    to: '/companies/',
    label: 'Companies',
    d: 'M19 21V5a2 2 0 00-2-2H7a2 2 0 00-2 2v16m14 0h2m-2 0h-5m-9 0H3m2 0h5M9 7h1m-1 4h1m4-4h1m-1 4h1m-5 10v-5a1 1 0 011-1h2a1 1 0 011 1v5m-4 0h4',
  },
  {
    label: 'Settings',
    d: 'M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.066 2.573c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.573 1.066c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.066-2.573c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z',
    children: [
      {
        to: '/taxes/',
        label: 'Tax Profiles',
        d: 'M9 7h6m0 10v-3m-3 3h.01M9 17h.01M9 14h.01M12 14h.01M15 11h.01M12 11h.01M9 11h.01M7 21h10a2 2 0 002-2V5a2 2 0 00-2-2H7a2 2 0 00-2 2v14a2 2 0 002 2z',
      },
      {
        to: '/settings/ai/',
        label: 'AI Settings',
        d: 'M9.813 15.904 9 18.75l-.813-2.846a4.5 4.5 0 0 0-3.09-3.09L2.25 12l2.846-.813a4.5 4.5 0 0 0 3.09-3.09L9 5.25l.813 2.846a4.5 4.5 0 0 0 3.09 3.09L15.75 12l-2.846.813a4.5 4.5 0 0 0-3.09 3.09ZM18.259 8.715 18 9.75l-.259-1.035a3.375 3.375 0 0 0-2.455-2.456L14.25 6l1.036-.259a3.375 3.375 0 0 0 2.455-2.456L18 2.25l.259 1.035a3.375 3.375 0 0 0 2.456 2.456L21.75 6l-1.035.259a3.375 3.375 0 0 0-2.456 2.456Z',
      },
      {
        to: '/settings/print-templates/',
        label: 'Print Templates',
        d: 'M6 9V3h12v6M6 18H4a2 2 0 01-2-2v-5a2 2 0 012-2h16a2 2 0 012 2v5a2 2 0 01-2 2h-2M6 14h12v7H6z',
      },
    ],
  },
]

function CollapsibleNavItem({
  item,
  onNavigate,
  drawerToggleRef,
}: {
  item: NavItem
  onNavigate: () => void
  drawerToggleRef: RefObject<HTMLInputElement | null>
}) {
  const { pathname } = useLocation()
  const detailsRef = useRef<HTMLDetailsElement>(null)
  const hasActiveChild =
    item.children?.some((child) => child.to && pathname.startsWith(child.to)) ?? false

  // Keep the submenu open when navigating to (or landing on) one of its pages
  useEffect(() => {
    if (hasActiveChild && detailsRef.current && !detailsRef.current.open) {
      detailsRef.current.open = true
    }
  }, [hasActiveChild])

  function handleSummaryClick(e: MouseEvent<HTMLElement>) {
    // Icon-only (collapsed) sidebar: expand the drawer so the submenu is usable
    if (drawerToggleRef.current && !drawerToggleRef.current.checked) {
      e.preventDefault()
      drawerToggleRef.current.checked = true
      detailsRef.current!.open = true
    }
  }

  return (
    <li>
      <details ref={detailsRef}>
        <summary
          onClick={handleSummaryClick}
          data-tip={item.label}
          className={[
            'is-drawer-close:tooltip is-drawer-close:tooltip-right border-l-4 border-transparent',
            hasActiveChild ? 'border-primary text-primary font-medium' : '',
          ]
            .filter(Boolean)
            .join(' ')}
        >
          <Icon d={item.d} />
          <span className="is-drawer-close:hidden">{item.label}</span>
        </summary>
        <ul className="is-drawer-close:hidden flex flex-col gap-1">
          {item.children?.map((child) => (
            <li key={child.to}>
              <NavLink
                to={child.to!}
                end={child.end}
                aria-label={child.label}
                onClick={onNavigate}
                className={({ isActive }) =>
                  [
                    'border-l-4 border-transparent',
                    isActive ? 'active border-primary bg-primary/10 text-primary font-medium' : '',
                  ]
                    .filter(Boolean)
                    .join(' ')
                }
              >
                <Icon d={child.d} />
                <span className="is-drawer-close:hidden">{child.label}</span>
              </NavLink>
            </li>
          ))}
        </ul>
      </details>
    </li>
  )
}

function Icon({ d }: { d: string }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      className="inline-block size-5 shrink-0"
    >
      <path d={d} />
    </svg>
  )
}

const DRAWER_ID = 'app-drawer'

export default function AppLayout() {
  const navigate = useNavigate()
  const { logout } = useSession()
  const toast = useToast()
  const [pageHeaderTarget, setPageHeaderTarget] = useState<HTMLDivElement | null>(null)
  const toggleRef = useRef<HTMLInputElement>(null)

  function closeDrawerOnMobile() {
    if (window.matchMedia('(max-width: 1023px)').matches && toggleRef.current) {
      toggleRef.current.checked = false
    }
  }

  async function handleLogout() {
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      toast.error('Logout failed. Try again.')
    }
  }

  return (
    <div className="drawer lg:drawer-open min-h-screen bg-quotex-bg text-quotex-text">
      <input id={DRAWER_ID} ref={toggleRef} type="checkbox" className="drawer-toggle" />

      <div className="drawer-content min-w-0 flex flex-col min-h-screen">
        <nav className="navbar sticky top-0 z-30 w-full bg-quotex-surface border-b border-quotex-border px-3 shadow-sm">
          <label
            htmlFor={DRAWER_ID}
            aria-label="open sidebar"
            className="btn btn-square btn-ghost drawer-button"
          >
            <svg
              xmlns="http://www.w3.org/2000/svg"
              viewBox="0 0 24 24"
              strokeLinejoin="round"
              strokeLinecap="round"
              strokeWidth="2"
              fill="none"
              stroke="currentColor"
              className="inline-block size-5"
            >
              <path d="M4 4m0 2a2 2 0 0 1 2 -2h12a2 2 0 0 1 2 2v12a2 2 0 0 1 -2 2h-12a2 2 0 0 1 -2 -2z" />
              <path d="M9 4v16" />
              <path d="M14 10l2 2l-2 2" />
            </svg>
          </label>
          <div className="flex min-w-0 flex-1 items-center gap-3 px-2">
            <div className="flex flex-none items-center gap-2 lg:hidden">
              <img src="/logo/QuoteXLogowithouttext.svg" alt="QuoteX" className="w-8 h-8" />
              <span className="text-lg font-bold text-primary">QuoteX</span>
            </div>
            <div ref={setPageHeaderTarget} className="flex min-w-0 flex-1" />
          </div>
        </nav>

        <main className="flex-1 min-w-0 bg-quotex-surface">
          <div className="min-w-0 min-h-full px-6 py-6 lg:px-8 animate-fade-in-up">
            <PageHeaderTargetContext.Provider value={pageHeaderTarget}>
              <Outlet />
            </PageHeaderTargetContext.Provider>
          </div>
        </main>
      </div>

      <div className="drawer-side z-40 is-drawer-close:overflow-visible">
        <label htmlFor={DRAWER_ID} aria-label="close sidebar" className="drawer-overlay" />

        <div className="flex min-h-full flex-col items-start bg-quotex-surface border-r border-quotex-border is-drawer-close:w-16 is-drawer-open:w-64">
          <div className="w-full p-4 is-drawer-close:p-2 border-b border-quotex-border">
            <div className="flex items-center justify-center">
              <img
                src="/logo/QuoteX.svg"
                alt="QuoteX"
                className="h-12 is-drawer-close:hidden"
              />
              <img
                src="/logo/QuoteXLogowithouttext.svg"
                alt="QuoteX"
                className="w-8 h-8 is-drawer-open:hidden"
              />
            </div>
          </div>

          <ul className="menu w-full grow gap-1 p-2">
            {NAV.map((item) =>
              item.children ? (
                <CollapsibleNavItem
                  key={item.label}
                  item={item}
                  onNavigate={closeDrawerOnMobile}
                  drawerToggleRef={toggleRef}
                />
              ) : (
                <li key={item.to}>
                  <NavLink
                    to={item.to!}
                    end={item.end}
                    aria-label={item.label}
                    data-tip={item.label}
                    onClick={closeDrawerOnMobile}
                    className={({ isActive }) =>
                      [
                        'is-drawer-close:tooltip is-drawer-close:tooltip-right border-l-4 border-transparent',
                        isActive ? 'active border-primary bg-primary/10 text-primary font-medium' : '',
                      ]
                        .filter(Boolean)
                        .join(' ')
                    }
                  >
                    <Icon d={item.d} />
                    <span className="is-drawer-close:hidden">{item.label}</span>
                  </NavLink>
                </li>
              ),
            )}
          </ul>

          <div className="w-full p-2 border-t border-quotex-border">
            <button
              type="button"
              onClick={handleLogout}
              aria-label="Logout"
              data-tip="Logout"
              className="btn btn-outline btn-error btn-sm w-full is-drawer-close:btn-square is-drawer-close:tooltip is-drawer-close:tooltip-right"
            >
              <svg
                xmlns="http://www.w3.org/2000/svg"
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth="2"
                strokeLinecap="round"
                strokeLinejoin="round"
                className="inline-block size-4 shrink-0"
              >
                <path d="M17 16l4-4m0 0l-4-4m4 4H7m6 4v1a3 3 0 01-3 3H6a3 3 0 01-3-3V7a3 3 0 013-3h4a3 3 0 013 3v1" />
              </svg>
              <span className="is-drawer-close:hidden">Logout</span>
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
