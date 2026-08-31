import { api } from './client'

export type AiSettings = {
  base_url: string
  model_id: string
  has_api_key: boolean
  api_key_hint: string
}

export type AiSettingsPayload = {
  base_url: string
  model_id: string
  api_key?: string
}

export function fetchAiSettings() {
  return api.get<AiSettings>('/api/ai-settings/')
}

export function updateAiSettings(data: AiSettingsPayload) {
  return api.put<AiSettings>('/api/ai-settings/', data)
}
