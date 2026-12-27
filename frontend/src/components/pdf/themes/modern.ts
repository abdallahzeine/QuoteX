import type { PdfcnTheme } from "../types";

/**
 * Modern theme preset.
 *
 * Character: All-Helvetica, slate-cool neutrals with subtle violet accent,
 * clean spacing. shadcn-inspired contemporary feel.
 * Ideal for startups, tech companies, and design-forward documents.
 */
export const modernTheme: PdfcnTheme = {
  colors: {
    accent: "#6366f1",
    border: "#e2e8f0",
    foreground: "#0f172a",
    muted: "#f1f5f9",
    mutedForeground: "#64748b",
    primary: "#334155",
    primaryForeground: "#ffffff",
    success: "#22c55e",
    warning: "#f59e0b",
  },
  spacing: {
    page: {
      marginBottom: 40,
      marginLeft: 40,
      marginTop: 40,
    },
    paragraphGap: 10,
    sectionGap: 24,
  },
  typography: {
    body: {
      fontFamily: "Helvetica",
      fontSize: 11,
    },
    heading: {
      fontFamily: "Helvetica",
      fontSize: {
        h2: 22,
      },
    },
  },
};
