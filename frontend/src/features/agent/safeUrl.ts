export function safeUrl(url: string) {
  if (
    Array.from(url).some(
      (c) => c.charCodeAt(0) <= 32 || c.charCodeAt(0) === 127,
    ) ||
    url.startsWith("//") ||
    url.includes(String.fromCharCode(92))
  )
    return "";
  try {
    const parsed = new URL(url, "https://quotex.invalid");
    return ["http:", "https:", "mailto:"].includes(parsed.protocol) ? url : "";
  } catch {
    return "";
  }
}
