import type { PdfcnTheme } from "../types";

/**
 * Executive theme preset.
 *
 * Character: Deep navy palette, Merriweather serif headings, Open Sans body.
 * Generous margins, high contrast, premium boardroom aesthetic.
 * Ideal for board reports, executive briefs, and investor documents.
 */
export const executiveTheme: PdfcnTheme = {
  colors: {
    accent: "#1e40af",
    border: "#cbd5e1",
    foreground: "#0f172a",
    muted: "#f1f5f9",
    mutedForeground: "#64748b",
    primary: "#1e3a5f",
    primaryForeground: "#ffffff",
    success: "#15803d",
    warning: "#b45309",
  },
  spacing: {
    page: {
      marginBottom: 64,
      marginLeft: 56,
      marginTop: 64,
    },
    paragraphGap: 10,
    sectionGap: 32,
  },
  typography: {
    body: {
      fontFamily: "Open Sans",
      fontSize: 11,
    },
    heading: {
      fontFamily: "Merriweather",
      fontSize: {
        h2: 26,
      },
    },
  },
};
