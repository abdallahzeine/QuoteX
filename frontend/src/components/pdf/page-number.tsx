import { PageNumber as PageNumberPrimitive, TotalPages } from 'takumi-pdf/primitives'
import { View, Text } from './pdf-primitives'

/**
 * "Page 1 of 3". `{page}` and `{total}` are replaced by counters. Each word is
 * its own box, spaced with a gap: the spaces next to a counter would otherwise
 * collapse into "Page1of3".
 */
export function PageNumber({ format }: { format: string }) {
  const parts = format
    .split(/(\{page\}|\{total\})/)
    .map((part) => part.trim())
    .filter(Boolean)
  return (
    <View style={{ flexDirection: 'row', gap: 3, flexShrink: 0 }}>
      {parts.map((part, index) => {
        if (part === '{page}') return <PageNumberPrimitive key={index} />
        if (part === '{total}') return <TotalPages key={index} />
        return <Text key={index}>{part}</Text>
      })}
    </View>
  )
}
