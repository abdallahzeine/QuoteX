import type { PdfcnTheme } from "../types";

/**
 * Vivid theme preset.
 *
 * Character: Deep violet/purple palette, Nunito rounded sans-serif, playful
 * but still professional. High-energy creative accent.
 * Ideal for creative agencies, startups, marketing decks, and pitch docs.
 */
export const vividTheme: PdfcnTheme = {
  colors: {
    accent: "#8b5cf6",
    border: "#ddd6fe",
    foreground: "#1e1b4b",
    muted: "#f5f3ff",
    mutedForeground: "#7c3aed",
    primary: "#6d28d9",
    primaryForeground: "#ffffff",
    success: "#16a34a",
    warning: "#d97706",
  },
  spacing: {
    page: {
      marginBottom: 48,
      marginLeft: 44,
      marginTop: 48,
    },
    paragraphGap: 10,
    sectionGap: 26,
  },
  typography: {
    body: {
      fontFamily: "Nunito",
      fontSize: 11,
    },
    heading: {
      fontFamily: "Nunito",
      fontSize: {
        h2: 24,
      },
    },
  },
};
