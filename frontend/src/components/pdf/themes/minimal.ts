import type { PdfcnTheme } from "../types";

/**
 * Minimal theme preset.
 *
 * Character: Courier headings, zinc neutrals, maximum whitespace.
 * shadcn-inspired restrained palette. Ideal for clean documentation,
 * technical specs, and literary manuscripts.
 */
export const minimalTheme: PdfcnTheme = {
  colors: {
    accent: "#71717a",
    border: "#e4e4e7",
    foreground: "#18181b",
    muted: "#fafafa",
    mutedForeground: "#a1a1aa",
    primary: "#18181b",
    primaryForeground: "#ffffff",
    success: "#15803d",
    warning: "#a16207",
  },
  spacing: {
    page: {
      marginBottom: 72,
      marginLeft: 56,
      marginTop: 72,
    },
    paragraphGap: 14,
    sectionGap: 36,
  },
  typography: {
    body: {
      fontFamily: "Helvetica",
      fontSize: 11,
    },
    heading: {
      fontFamily: "Courier",
      fontSize: {
        h2: 20,
      },
    },
  },
};
