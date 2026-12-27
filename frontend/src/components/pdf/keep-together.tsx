import type { ReactNode } from 'react'
import { View } from './pdf-primitives'

/** A block that moves to the next page rather than split across two. */
export function KeepTogether({ children }: { children?: ReactNode }) {
  return <View style={{ breakInside: 'avoid' }}>{children}</View>
}
