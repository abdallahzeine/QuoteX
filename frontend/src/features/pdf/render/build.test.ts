// @vitest-environment node
import { describe, expect, it } from 'vitest'

// Imported through a variable so the app's type check does not load Vite's
// Node types.
const vite = 'vite'

type Server = {
  transformRequest(url: string): Promise<{ code: string } | null>
  close(): Promise<void>
}

const sources = Object.keys(
  import.meta.glob([
    '../../../components/pdf/**/*.{ts,tsx}',
    '../document/**/*.{ts,tsx}',
    './*.{ts,tsx}',
    '!**/*.test.{ts,tsx}',
  ]),
).map((path) =>
  new URL(path, 'file:///src/features/pdf/render/').pathname,
)

describe('vite.config.ts', () => {
  it('keeps React Compiler and Fast Refresh out of the PDF document', async () => {
    const { createServer } = await import(/* @vite-ignore */ vite)
    const server: Server = await createServer({
      logLevel: 'silent',
      server: { middlewareMode: true, hmr: true, watch: null },
      optimizeDeps: { noDiscovery: true },
    })
    try {
      const code = async (url: string) => (await server.transformRequest(url))?.code ?? ''
      // The check means something only if other components are transformed.
      const app = await code('/src/components/layout/AppLayout.tsx')
      expect(app).toContain('react_compiler-runtime')
      expect(app).toContain('$RefreshSig$')

      expect(sources.length).toBeGreaterThan(30)
      for (const url of sources) {
        const output = await code(url)
        expect(output, url).not.toMatch(/compiler-runtime|compiler_runtime|\$RefreshSig\$|\$RefreshReg\$/)
      }
    } finally {
      await server.close()
    }
  }, 30_000)
})
