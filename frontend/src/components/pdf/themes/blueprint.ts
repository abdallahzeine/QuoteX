import type { PdfcnTheme } from "../types";

/**
 * Blueprint theme preset.
 *
 * Character: Dark slate palette with cyan accent, JetBrains Mono headings,
 * Source Code Pro body — a technical, precision-first aesthetic.
 * Ideal for API docs, engineering specs, and developer-focused reports.
 */
export const blueprintTheme: PdfcnTheme = {
  colors: {
    accent: "#0891b2",
    border: "#cbd5e1",
    foreground: "#0f172a",
    muted: "#f1f5f9",
    mutedForeground: "#475569",
    primary: "#0f172a",
    primaryForeground: "#f0f9ff",
    success: "#059669",
    warning: "#d97706",
  },
  spacing: {
    page: {
      marginBottom: 52,
      marginLeft: 48,
      marginTop: 52,
    },
    paragraphGap: 10,
    sectionGap: 26,
  },
  typography: {
    body: {
      fontFamily: "Source Code Pro",
      fontSize: 10,
    },
    heading: {
      fontFamily: "JetBrains Mono",
      fontSize: {
        h2: 21,
      },
    },
  },
};
