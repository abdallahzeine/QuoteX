import { View, Text } from './pdf-primitives'
import { usePdfcnTheme } from './theme-provider'

const ARABIC = /[\u0600-\u06FF\u0750-\u077F]/

/**
 * Diagonal text over every page. It sits above the content, faint, so filled
 * table rows cannot hide it.
 */
export function PdfWatermark({ text, width }: { text: string; width: number }) {
  const theme = usePdfcnTheme()
  // Fits the text along the diagonal: `width` is the page width in points.
  const fontSize = Math.min(96, (width * 1.45) / Math.max(text.length, 1))
  return (
    <View
      style={{
        position: 'fixed',
        top: 0,
        right: 0,
        bottom: 0,
        left: 0,
        alignItems: 'center',
        justifyContent: 'center',
        zIndex: 10,
      }}
    >
      <Text
        style={{
          fontFamily: theme.typography.heading.fontFamily,
          fontSize,
          fontWeight: 700,
          // Letter spacing would break the joins of Arabic letters.
          letterSpacing: ARABIC.test(text) ? 0 : 3,
          textTransform: 'uppercase',
          whiteSpace: 'nowrap',
          color: theme.colors.foreground,
          opacity: 0.09,
          transform: 'rotate(-45deg)',
        }}
      >
        {text}
      </Text>
    </View>
  )
}
