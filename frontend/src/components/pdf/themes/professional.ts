import type { PdfcnTheme } from "../types";

/**
 * Professional theme preset.
 *
 * Character: Serif headings (Times-Roman), refined zinc/slate palette,
 * generous margins, formal document feel. shadcn-inspired minimal aesthetic.
 * Ideal for business documents, reports, and official correspondence.
 */
export const professionalTheme: PdfcnTheme = {
  colors: {
    accent: "#3b82f6",
    border: "#e4e4e7",
    foreground: "#18181b",
    muted: "#f4f4f5",
    mutedForeground: "#71717a",
    primary: "#18181b",
    primaryForeground: "#ffffff",
    success: "#16a34a",
    warning: "#d97706",
  },
  spacing: {
    page: {
      marginBottom: 56,
      marginLeft: 48,
      marginTop: 56,
    },
    paragraphGap: 10,
    sectionGap: 28,
  },
  typography: {
    body: {
      fontFamily: "Helvetica",
      fontSize: 11,
    },
    heading: {
      fontFamily: "Times-Roman",
      fontSize: {
        h2: 24,
      },
    },
  },
};
