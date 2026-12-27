/**
 * The pdfcn theme tokens the components read. Sizes are in points, and colours
 * are hex strings, which the contrast helpers parse.
 */
export interface PdfcnTheme {
  colors: {
    /** Primary text and content colour */
    foreground: string
    /** Subtle fill for table headers and striped rows */
    muted: string
    /** Labels and other secondary text */
    mutedForeground: string
    /** The theme's own accent colour */
    primary: string
    /** Text on a `primary` fill */
    primaryForeground: string
    /** Table borders and rules */
    border: string
    /** The second swatch of the theme in the editor */
    accent: string
    success: string
    warning: string
  }
  typography: {
    body: { fontFamily: string; fontSize: number }
    heading: { fontFamily: string; fontSize: { h2: number } }
  }
  spacing: {
    page: { marginTop: number; marginBottom: number; marginLeft: number }
    sectionGap: number
    paragraphGap: number
  }
}
