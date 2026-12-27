import { View, Text } from './pdf-primitives'
import { usePdfcnTheme } from './theme-provider'

type SignatureSigner = {
  label: string
  /** Printed on the line when already known. */
  name?: string
}

/** One ruled space per signer, side by side. */
export function PdfSignatureBlock({ signers }: { signers: SignatureSigner[] }) {
  const theme = usePdfcnTheme()
  const size = theme.typography.body.fontSize
  return (
    <View style={{ flexDirection: 'row', gap: 24, breakInside: 'avoid', paddingTop: 16 }}>
      {signers.map((signer, index) => (
        <View key={index} style={{ flexGrow: 1, flexBasis: 0, minWidth: 0 }}>
          <View
            style={{
              justifyContent: 'flex-end',
              minHeight: 30,
              paddingBottom: 3,
              borderBottomWidth: 0.9,
              borderColor: theme.colors.foreground,
            }}
          >
            <Text style={{ fontSize: size, textAlign: 'left' }}>{signer.name || '\u00a0'}</Text>
          </View>
          <Text
            style={{
              marginTop: 4,
              fontSize: size - 1,
              color: theme.colors.mutedForeground,
              textAlign: 'left',
              overflowWrap: 'anywhere',
            }}
          >
            {signer.label}
          </Text>
        </View>
      ))}
    </View>
  )
}
