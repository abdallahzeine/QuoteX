import type { PdfcnTheme } from "../types";

/**
 * Forest theme preset.
 *
 * Character: Natural deep greens, Merriweather headings for gravitas, Inter
 * body for readability. Earthy and trustworthy.
 * Ideal for sustainability reports, environmental docs, and wellness brands.
 */
export const forestTheme: PdfcnTheme = {
  colors: {
    accent: "#16a34a",
    border: "#bbf7d0",
    foreground: "#14532d",
    muted: "#f0fdf4",
    mutedForeground: "#4d7c5f",
    primary: "#15803d",
    primaryForeground: "#ffffff",
    success: "#15803d",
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
      fontFamily: "Inter",
      fontSize: 11,
    },
    heading: {
      fontFamily: "Merriweather",
      fontSize: {
        h2: 24,
      },
    },
  },
};
