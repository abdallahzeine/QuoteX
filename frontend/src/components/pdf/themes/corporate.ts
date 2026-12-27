import type { PdfcnTheme } from "../types";

/**
 * Corporate theme preset.
 *
 * Character: Blue-gray palette, Lato sans-serif throughout, structured and
 * dependable. Sky-blue accent adds clarity without distraction.
 * Ideal for business proposals, project plans, and client-facing reports.
 */
export const corporateTheme: PdfcnTheme = {
  colors: {
    accent: "#0ea5e9",
    border: "#e2e8f0",
    foreground: "#1e293b",
    muted: "#f8fafc",
    mutedForeground: "#64748b",
    primary: "#0f4c81",
    primaryForeground: "#ffffff",
    success: "#22c55e",
    warning: "#f59e0b",
  },
  spacing: {
    page: {
      marginBottom: 52,
      marginLeft: 44,
      marginTop: 52,
    },
    paragraphGap: 9,
    sectionGap: 24,
  },
  typography: {
    body: {
      fontFamily: "Lato",
      fontSize: 11,
    },
    heading: {
      fontFamily: "Lato",
      fontSize: {
        h2: 22,
      },
    },
  },
};
