import js from '@eslint/js'
import globals from 'globals'
import reactHooks from 'eslint-plugin-react-hooks'
import reactRefresh from 'eslint-plugin-react-refresh'
import tseslint from 'typescript-eslint'
import { defineConfig, globalIgnores } from 'eslint/config'

export default defineConfig([
  globalIgnores(['dist']),
  {
    files: ['**/*.{ts,tsx}'],
    extends: [
      js.configs.recommended,
      tseslint.configs.recommended,
      reactHooks.configs.flat.recommended,
      reactRefresh.configs.vite,
    ],
    languageOptions: {
      globals: globals.browser,
    },
  },
  {
    // The PDF document is not rendered by React, so the rules that assume a
    // React component tree and Fast Refresh do not apply.
    files: ['src/components/pdf/**', 'src/features/pdf/{document,render}/**'],
    rules: {
      'react-refresh/only-export-components': 'off',
      'react-hooks/globals': 'off',
    },
  },
])
