import { api } from "../../api/client";
import type { AxiosRequestConfig } from "axios";
export type Usage = {
  input_tokens?: number;
  output_tokens?: number;
  cache_read_tokens?: number;
  cache_write_tokens?: number;
};
export type ToolCall = {
  id: number;
  name: string;
  status: string;
  source?: string;
  risk?: string;
  arguments?: unknown;
  result?: unknown;
  result_summary?: string;
  summary?: string;
  refs?: { url: string; label: string; kind?: string; id?: number }[];
  error?: string;
  message_seq?: number;
};
export type Run = {
  id: number;
  status: string;
  pending_approvals: ToolCall[];
  error?: string;
  cancel_requested?: boolean;
};
export type Conversation = {
  id: number;
  title: string;
  connection: number | null;
  model: string;
  permission_mode: string;
  // "" leaves thinking to the model; otherwise one of the model's thinking levels.
  thinking: string;
  use_memory: boolean;
  archived: boolean;
  latest_run?: Run | null;
};
export type Message = {
  seq: number;
  role: string;
  content: { type: string; text?: string }[];
  usage?: Usage;
  tool_calls: ToolCall[];
};
export type Event = {
  seq: number;
  type: string;
  payload: Record<string, unknown>;
};
export type EventPage = {
  events: Event[];
  status: string;
  next_seq: number;
  has_more: boolean;
};
export type Page<T> = {
  results: T[];
  has_next: boolean;
  page: number;
  num_pages: number;
  count: number;
};
export type Connection = {
  id: number;
  name: string;
  provider: string;
  base_url: string;
  default_model: string;
  params: Record<string, unknown>;
  enabled: boolean;
  is_default: boolean;
  models_cache: ModelInfo[];
  has_api_key: boolean;
  api_key_hint: string;
  last_check_message: string;
  last_check_ok: boolean | null;
};
// One model the connection's server lists, with what its metadata says about it.
export type ModelInfo = {
  id: string;
  label: string;
  context_window: number | null;
  max_output_tokens?: number | null;
  supports_tools?: boolean | null;
  // The thinking levels advertised for the model, including extended server efforts; empty when it
  // does not reason or the server does not say.
  thinking?: string[];
  details?: Record<string, unknown> & {
    thinking_style?: string;
    thinking_budget_presets?: Record<string, number>;
    llamacpp?: { thinking_controls_version?: number };
  };
};
export type Preset = {
  name: string;
  kind: string;
  base_url: string;
  needs_api_key: boolean;
};
export type Providers = {
  can_manage: boolean;
  kinds: string[];
  kind_labels: Record<string, string>;
  default_base_url: string;
  presets: Preset[];
  fields: string[];
};
export type Settings = {
  default_permission_mode: string;
  custom_instructions: string;
  search_backend: string;
  search_base_url: string;
  memory_write_mode: string;
  limits: Record<string, number>;
  has_search_key: boolean;
  search_key_hint: string;
  disabled_builtin_skills: string[];
};
export type Server = {
  id: number;
  name: string;
  slug: string;
  transport: string;
  command: string;
  args: string[];
  url: string;
  approval: string;
  disabled_tools: string[];
  timeout_s: number;
  enabled: boolean;
  status: string;
  last_error: string;
  has_env: boolean;
  env_hint: Record<string, string>;
  has_headers: boolean;
  headers_hint: Record<string, string>;
  tools_cache: unknown[];
};
export type Skill = {
  name: string;
  description: string;
  source: string;
  enabled: boolean;
  skill_id: number | null;
  files: string[];
  overrides_builtin: boolean;
};
export type SkillDetail = {
  id: number;
  name: string;
  description: string;
  body: string;
  enabled: boolean;
  files: { path: string; content: string }[];
};
export type Memory = {
  id: number;
  scope: string;
  kind: string;
  title: string;
  content: string;
  pinned: boolean;
  enabled: boolean;
  source: string;
};
export type Tool = {
  name: string;
  description: string;
  risk: string;
  source: string;
  policy: string | null;
  available: boolean;
  reason: string;
};
type Input = Record<string, unknown>;
const get = async <T>(
  path: string,
  params?: object,
  options?: AxiosRequestConfig,
) => (await api.get<T>("/api/agent/" + path, { params, ...options })).data;
const post = async <T>(path: string, input: unknown = {}) =>
  (await api.post<T>("/api/agent/" + path, input)).data;
const patch = async <T>(path: string, input: unknown) =>
  (await api.patch<T>("/api/agent/" + path, input)).data;
const del = async (path: string, params?: object) =>
  (await api.delete("/api/agent/" + path, { params })).data;
export const agentApi = {
  getProviders: () => get<Providers>("providers/"),
  listConnections: () => get<Connection[]>("connections/"),
  createConnection: (x: Input) => post<Connection>("connections/", x),
  updateConnection: (id: number, x: Input) =>
    patch<Connection>(`connections/${id}/`, x),
  deleteConnection: (id: number) => del(`connections/${id}/`),
  testConnection: (id: number) =>
    post<{
      ok: boolean;
      message: string;
      supports_tools: boolean;
      model: string;
    }>(`connections/${id}/test/`),
  refreshModels: (id: number) =>
    post<Connection["models_cache"]>(`connections/${id}/models/refresh/`),
  getSettings: () => get<Settings>("settings/"),
  updateSettings: (x: Input) => patch<Settings>("settings/", x),
  listTools: () => get<Tool[]>("tools/"),
  setToolPolicies: async (x: unknown) =>
    (await api.put("/api/agent/tools/policy/", x)).data,
  listConversations: (x: object = {}) =>
    get<Page<Conversation>>("conversations/", x),
  getConversation: (id: number) => get<Conversation>(`conversations/${id}/`),
  createConversation: (x: Input) => post<Conversation>("conversations/", x),
  updateConversation: (id: number, x: Input) =>
    patch<Conversation>(`conversations/${id}/`, x),
  deleteConversation: (id: number) => del(`conversations/${id}/`),
  listMessages: (id: number, x: object = {}, options?: AxiosRequestConfig) =>
    get<{ results: Message[]; has_more: boolean; next_seq: number }>(
      `conversations/${id}/messages/`,
      x,
      options,
    ),
  sendMessage: (id: number, text: string) =>
    post<Run>(`conversations/${id}/messages/`, { text }),
  getRun: (id: number, options?: AxiosRequestConfig) =>
    get<Run>(`runs/${id}/`, undefined, options),
  getRunEvents: (id: number, after: number, options?: AxiosRequestConfig) =>
    get<EventPage>(`runs/${id}/events/`, { after }, options),
  decideApprovals: (id: number, x: unknown) =>
    post<Run>(`runs/${id}/approvals/`, x),
  cancelRun: (id: number) => post<Run>(`runs/${id}/cancel/`),
  resumeRun: (id: number) => post<Run>(`runs/${id}/resume/`),
  listToolCalls: (x: object = {}) => get<Page<ToolCall>>("tool-calls/", x),
  listMcpServers: () => get<Server[]>("mcp-servers/"),
  createMcpServer: (x: Input) => post<Server>("mcp-servers/", x),
  updateMcpServer: (id: number, x: Input) =>
    patch<Server>(`mcp-servers/${id}/`, x),
  deleteMcpServer: (id: number) => del(`mcp-servers/${id}/`),
  testMcpServer: (id: number) =>
    post<{ ok: boolean; tool_count: number; error: string }>(
      `mcp-servers/${id}/test/`,
    ),
  listSkills: () => get<Skill[]>("skills/"),
  getSkill: (id: number) => get<SkillDetail>(`skills/${id}/`),
  createSkill: (x: Input) => post<SkillDetail>("skills/", x),
  updateSkill: (id: number, x: Input) => patch<SkillDetail>(`skills/${id}/`, x),
  deleteSkill: (id: number) => del(`skills/${id}/`),
  importSkill: (file: File) => {
    const x = new FormData();
    x.append("file", file);
    return post<SkillDetail>("skills/import/", x);
  },
  exportSkill: (id: number) =>
    get<Blob>(`skills/${id}/export/`, undefined, { responseType: "blob" }),
  setBuiltinSkillEnabled: (name: string, enabled: boolean) =>
    patch(`skills/builtin/${encodeURIComponent(name)}/`, { enabled }),
  listMemory: (x: object = {}) => get<Page<Memory>>("memory/", x),
  createMemory: (x: Input) => post<Memory>("memory/", x),
  updateMemory: (id: number, x: Input) => patch<Memory>(`memory/${id}/`, x),
  deleteMemory: (id: number) => del(`memory/${id}/`),
  clearOwnMemory: () => del("memory/", { scope: "user" }),
};
