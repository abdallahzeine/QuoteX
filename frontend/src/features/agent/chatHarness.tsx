/* eslint-disable react-refresh/only-export-components -- test helper, not a component module */
// Test-only: the assistant-ui runtime provider around the agent's own components, wired through
// `useAgentRuntime` exactly as the chat page wires it, with every callback replaceable.
import type { ReactNode } from 'react'
import { AssistantRuntimeProvider } from '@assistant-ui/react'
import { vi } from 'vitest'
import { useAgentRuntime } from './state/useAgentRuntime'
import type { ThreadEntry } from './state/assistantMessages'

type Options = Parameters<typeof useAgentRuntime>[0]

export const railDefaults = () => ({
  conversations: [] as Options['rail']['conversations'], selected: null as number | null, archived: false,
  onSwitch: vi.fn(), onCreate: vi.fn(), onArchive: vi.fn(),
})

export function RuntimeHarness({ children, entries = [], rail, ...options }:
  Partial<Omit<Options, 'rail' | 'entries'>> & { entries?: ThreadEntry[]; rail?: Partial<Options['rail']>; children: ReactNode }) {
  const runtime = useAgentRuntime({
    entries, active: false, runStatus: undefined, loading: false, disabled: false, sendBlocked: false,
    onSend: async () => true, onCancel: () => {}, ...options, rail: { ...railDefaults(), ...rail },
  })
  return <AssistantRuntimeProvider runtime={runtime}>{children}</AssistantRuntimeProvider>
}
