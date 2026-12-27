import type { PdfcnTheme } from "../types";

/**
 * Elegant theme preset.
 *
 * Character: Warm cream-adjacent whites, amber/gold accent, Playfair Display
 * headings paired with Lora body — a classic editorial combination.
 * Ideal for design portfolios, luxury brands, and high-end editorial PDFs.
 */
export const elegantTheme: PdfcnTheme = {
  colors: {
    accent: "#b45309",
    border: "#d6d3d1",
    foreground: "#1c1917",
    muted: "#fafaf9",
    mutedForeground: "#78716c",
    primary: "#78350f",
    primaryForeground: "#fffbeb",
    success: "#16a34a",
    warning: "#d97706",
  },
  spacing: {
    page: {
      marginBottom: 60,
      marginLeft: 52,
      marginTop: 60,
    },
    paragraphGap: 12,
    sectionGap: 30,
  },
  typography: {
    body: {
      fontFamily: "Lora",
      fontSize: 11,
    },
    heading: {
      fontFamily: "Playfair Display",
      fontSize: {
        h2: 26,
      },
    },
  },
};
