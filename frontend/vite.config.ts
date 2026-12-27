import { defineConfig } from 'vite'
import react, { reactCompilerPreset } from '@vitejs/plugin-react'
import babel from '@rolldown/plugin-babel'
import tailwindcss from '@tailwindcss/vite'

const nodeModules = /[\\/]node_modules[\\/]/
// The PDF document is drawn by Takumi's serializer, which calls its components
// as plain functions. React Compiler and Fast Refresh would add React hooks to
// them, so both leave these folders alone.
const pdfDocument =
  /[\\/]src[\\/](components[\\/]pdf|features[\\/]pdf[\\/](document|render))[\\/]/

// https://vite.dev/config/
export default defineConfig({
  plugins: [
    tailwindcss(),
    react({ exclude: [nodeModules, pdfDocument] }),
    babel({ exclude: [nodeModules, pdfDocument], presets: [reactCompilerPreset()] }),
  ],
  // The PDF worker loads its parts on demand, which needs an ES module worker.
  worker: { format: 'es' },
  optimizeDeps: {
    // Only the worker imports these. Listing them stops the dev server from
    // finding them on the first PDF and reloading the page.
    include: ['takumi-pdf/no-init', 'takumi-pdf/primitives'],
  },
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
      '/admin': 'http://127.0.0.1:8000',
      '/static': 'http://127.0.0.1:8000',
      '/media': 'http://127.0.0.1:8000',
    },
  },
})
