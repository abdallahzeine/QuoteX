import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { fetchAiSettings, updateAiSettings } from '../api/aiSettings'
import { AsyncState } from '../components/ui/AsyncState'
import { FormField } from '../components/ui/FormField'
import { PageHeader } from '../components/ui/PageHeader'
import { Panel } from '../components/ui/Panel'
import { btnPrimary, btnSecondary, inputClass } from '../components/ui/classes'
import { useToast } from '../components/ui/ToastProvider'
import { apiErrorMessage } from '../shared/apiError'

const PRESETS = [
  {
    id: 'openai',
    label: 'OpenAI',
    base_url: 'https://api.openai.com/v1',
    model_id: 'gpt-4o',
  },
  {
    id: 'openrouter',
    label: 'OpenRouter',
    base_url: 'https://openrouter.ai/api/v1',
    model_id: 'openai/gpt-4o',
  },
  {
    id: 'custom',
    label: 'Custom',
    base_url: '',
    model_id: '',
  },
] as const

type PresetId = (typeof PRESETS)[number]['id']

function matchPreset(baseUrl: string): PresetId {
  const normalized = baseUrl.trim().replace(/\/+$/, '')
  for (const p of PRESETS) {
    if (p.id === 'custom') continue
    if (normalized === p.base_url.replace(/\/+$/, '')) return p.id
  }
  return 'custom'
}

export default function AiSettingsPage() {
  const toast = useToast()
  const [preset, setPreset] = useState<PresetId>('openai')
  const [baseUrl, setBaseUrl] = useState('')
  const [modelId, setModelId] = useState('')
  const [apiKey, setApiKey] = useState('')
  const [hasApiKey, setHasApiKey] = useState(false)
  const [apiKeyHint, setApiKeyHint] = useState('')
  const [loading, setLoading] = useState(true)
  const [loaded, setLoaded] = useState(false)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    queueMicrotask(() => {
      if (cancelled) return
      setLoading(true)
      setError(null)
      fetchAiSettings()
        .then((res) => {
          if (cancelled) return
          setBaseUrl(res.data.base_url)
          setModelId(res.data.model_id)
          setHasApiKey(res.data.has_api_key)
          setApiKeyHint(res.data.api_key_hint)
          setPreset(matchPreset(res.data.base_url))
          setLoaded(true)
        })
        .catch((err: unknown) => {
          if (!cancelled) {
            const message = apiErrorMessage(err, 'Failed to load AI settings.')
            setError(message)
            toast.error(message)
          }
        })
        .finally(() => {
          if (!cancelled) setLoading(false)
        })
    })
    return () => {
      cancelled = true
    }
  }, [toast])

  function applyPreset(id: PresetId) {
    setPreset(id)
    const p = PRESETS.find((x) => x.id === id)
    if (!p || id === 'custom') return
    setBaseUrl(p.base_url)
    setModelId(p.model_id)
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    setSubmitting(true)
    setError(null)
    try {
      const payload: { base_url: string; model_id: string; api_key?: string } = {
        base_url: baseUrl,
        model_id: modelId,
      }
      if (apiKey.trim()) payload.api_key = apiKey
      const res = await updateAiSettings(payload)
      setBaseUrl(res.data.base_url)
      setModelId(res.data.model_id)
      setHasApiKey(res.data.has_api_key)
      setApiKeyHint(res.data.api_key_hint)
      setPreset(matchPreset(res.data.base_url))
      setApiKey('')
      toast.success('AI settings saved.')
    } catch (err) {
      toast.error(apiErrorMessage(err, 'Failed to save AI settings.'))
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return <AsyncState loading>{null}</AsyncState>
  }

  if (!loaded) {
    return (
      <div className="py-16 text-center space-y-4">
        <p className="text-quotex-text-muted">{error ?? 'Failed to load AI settings.'}</p>
        <Link to="/products/" className={btnSecondary}>
          Back to Products
        </Link>
      </div>
    )
  }

  const keyHint = hasApiKey
    ? apiKeyHint
      ? `Configured (${apiKeyHint})`
      : 'Configured'
    : 'Not configured'

  const isCustom = preset === 'custom'
  const selected = PRESETS.find((p) => p.id === preset)

  return (
    <div className="space-y-8">
      <PageHeader
        title="AI Settings"
        description="OpenAI-compatible endpoint for product import"
      />

      <Panel
        header={
          <>
            <h2 className="text-lg font-semibold text-quotex-text">Model Configuration</h2>
            <p className="text-quotex-text-muted mt-1">
              Pick a preset or enter a custom OpenAI-compatible endpoint. Leave API key blank to
              keep the saved key.
            </p>
          </>
        }
        bodyClassName="p-6"
      >
        <form onSubmit={onSubmit} className="space-y-6 max-w-2xl">
          <FormField label="Provider" htmlFor="provider_preset">
            <div className="flex flex-wrap gap-2" role="group" aria-label="Provider preset">
              {PRESETS.map((p) => (
                <button
                  key={p.id}
                  id={p.id === preset ? 'provider_preset' : undefined}
                  type="button"
                  onClick={() => applyPreset(p.id)}
                  className={`btn btn-sm ${
                    preset === p.id
                      ? 'bg-primary text-quotex-surface border-primary'
                      : 'border border-quotex-border text-quotex-text hover:bg-quotex-bg'
                  }`}
                >
                  {p.label}
                </button>
              ))}
            </div>
          </FormField>

          <FormField label="Base URL" htmlFor="base_url" required>
            <input
              id="base_url"
              type="url"
              required
              value={baseUrl}
              readOnly={!isCustom}
              onChange={(e) => {
                setBaseUrl(e.target.value)
                setPreset(matchPreset(e.target.value))
              }}
              placeholder={
                isCustom
                  ? 'https://your-provider.example/v1'
                  : selected?.base_url || 'https://api.openai.com/v1'
              }
              autoComplete="off"
              className={`${inputClass} ${isCustom ? '' : 'opacity-80'}`}
            />
          </FormField>

          <FormField
            label="Model ID"
            htmlFor="model_id"
            required
            hint={
              selected && selected.id !== 'custom'
                ? `Example: ${selected.model_id}`
                : 'Any vision-capable model ID your provider supports'
            }
          >
            <input
              id="model_id"
              type="text"
              required
              value={modelId}
              onChange={(e) => setModelId(e.target.value)}
              placeholder={selected && selected.id !== 'custom' ? selected.model_id : 'model-id'}
              autoComplete="off"
              className={inputClass}
            />
          </FormField>

          <FormField
            label="API Key"
            htmlFor="api_key"
            required={!hasApiKey}
            hint={`${keyHint}. Leave blank to keep the existing key.`}
          >
            <input
              id="api_key"
              type="password"
              required={!hasApiKey}
              value={apiKey}
              onChange={(e) => setApiKey(e.target.value)}
              placeholder={hasApiKey ? '••••••••' : 'Enter API key'}
              autoComplete="new-password"
              className={inputClass}
            />
          </FormField>

          <div className="flex justify-end gap-3 pt-4 border-t border-quotex-border">
            <Link
              to="/products/"
              className={btnSecondary}
            >
              Cancel
            </Link>
            <button
              type="submit"
              disabled={submitting}
              aria-busy={submitting}
              className={btnPrimary}
            >
              {submitting ? (
                <span className="loading loading-spinner loading-sm" aria-hidden />
              ) : (
                'Save Settings'
              )}
            </button>
          </div>
        </form>
      </Panel>
    </div>
  )
}
