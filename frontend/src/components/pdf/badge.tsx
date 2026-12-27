import { View, Text } from './pdf-primitives'
import { usePdfcnTheme } from './theme-provider'

/** A status word in an outlined pill. The word carries the meaning, not the colour. */
export function Badge({ label, variant }: { label: string; variant: 'success' | 'warning' }) {
  const theme = usePdfcnTheme()
  const color = theme.colors[variant]
  return (
    <View
      style={{
        alignSelf: 'flex-start',
        borderWidth: 1.2,
        borderColor: color,
        // Larger than any pill is tall, so the ends are round.
        borderRadius: 9999,
        paddingHorizontal: 10,
        paddingVertical: 2,
      }}
    >
      <Text style={{ color, fontSize: theme.typography.body.fontSize - 0.5, fontWeight: 700 }}>
        {label}
      </Text>
    </View>
  )
}
