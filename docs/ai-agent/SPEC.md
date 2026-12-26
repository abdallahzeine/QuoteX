# QuoteX AI Agent module: specification

Status: draft for review, 2026-11-10. Amended 2026-11-11 (see below).
Companion document: [PLAN.md](PLAN.md) (the backend changes that this module depends on).
Source of truth for the current app: `docs/code/*.md`. This spec was written from those documents.

### Amendments of 2026-11-11 (owner decisions)

These override any older wording elsewhere in this document.

1. **The model layer is LangChain.** The module talks to models through `langchain-core` and
   `langchain-openai` (`ChatOpenAI`), both already in `req.txt`. The loop, permissions, events and
   persistence stay the module's own plain Python (section 7). No LangGraph and no agent executor.
2. **Version 1 ships one provider kind, `openai_compatible`.** It covers OpenAI, OpenRouter, Ollama,
   LM Studio and any other endpoint that speaks Chat Completions. A native Anthropic adapter is
   deferred; adding it later is one file over `langchain-anthropic` and one registry line.
3. **Tests have two tiers.** The deterministic tier uses a scripted `FakeProvider` and recorded
   fixtures and never touches the network. The live tier calls a real model and is the acceptance
   check for model behaviour. It reads exactly three environment variables, `BASE_URL`, `API_KEY`
   and `MODEL_ID`, and is skipped when any of them is missing. The owner runs a local model and
   sets them (in the shell or in `.env` beside `manage.py`, which `main/settings.py` loads).

---

## 1. Purpose

Add an AI agent to QuoteX that can carry out a task given in plain language by using the app's own
operations as tools. The user chats with the agent; the agent reads and changes ERP data, searches
the web, uses connected MCP servers, follows installed skills and keeps a managed memory.

### 1.1 Required capabilities

| # | Capability | Section |
|---|---|---|
| 1 | Add and configure LLM connections | 6 |
| 2 | Full agent harness: the model completes tasks with tools (ERP create and update, web search) | 7, 8 |
| 3 | Connect MCP servers | 9 |
| 4 | Add skills | 10 |
| 5 | Manage the agent's memory | 11 |

### 1.2 Out of scope for version 1

- The existing AI product import (OCR) feature. It will be removed later. This module does not
  use, change or depend on any of it: `vlm_extract.py`, `ai_crypto.py`, `UserAISettings`,
  `api_ai_settings_views.py`, `api_product_import_views.py`, `AI_ENCRYPTION_KEY`, `AiSettingsPage`.
- Code execution or a shell tool. Skills are instructions and reference files only.
- File attachments in chat (images, PDFs). The message format reserves a block type for them.
- Company logo upload through the agent (it needs a file channel).
- User and login management through the agent.
- Scheduled or unattended runs. Every run starts from a user message.
- OAuth for remote MCP servers. Static headers only.
- Embedding-based memory search. The store interface allows it later.

---

## 2. Design constraints

These rules are the acceptance criteria for the architecture. Section 17 lists the tests that
enforce them.

1. **One isolated module.** All backend code lives in a new Django app, `agent/`, beside `backend/`.
   All frontend code lives in `frontend/src/features/agent/`.
2. **One-way dependency.** `agent` depends on the app. The app never imports `agent`.
3. **One seam to the ERP.** Only `agent/tools/erp/` imports from the app, and only from the public
   service surface: `backend.services` and `backend.payloads` (PLAN.md section 3). It never imports
   `backend.models`, `backend.views` or `backend.forms`.
4. **Small parts.** Each component has one job and sits behind a small interface (provider, tool,
   search backend, memory store). Soft limits: 200 lines per module, 40 lines per function.
5. **Upgradable alone.** The module has its own models, migrations, URLs, settings defaults, tests
   and version number. Replacing the `agent/` folder and running `migrate` is a complete upgrade.
6. **Removable.** Undoing the integration lines (section 15) leaves QuoteX working as before.
7. **Minimal.** The model layer is LangChain (`langchain-core`, `langchain-openai`). The harness
   around it is plain Python: no LangGraph, no agent executor. MCP uses the official MCP SDK.

---

## 3. Architecture

```mermaid
flowchart TB
    subgraph FE["frontend/src/features/agent"]
        CHAT["Chat page"]
        CFG["Agent settings pages"]
    end
    subgraph AG["agent/ (Django app)"]
        API["api/ : DRF views under /api/agent/"]
        RT["runtime/ : loop, context, dispatcher, permissions, executor, events"]
        LLM["llm/ : provider protocol + adapters"]
        TOOLS["tools/ : registry + toolsets"]
        ERP["tools/erp/ : the only ERP seam"]
        WEB["tools/web/"]
        MCP["mcp/ : hub + tool adapter"]
        SK["skills/"]
        MEM["memory/"]
        DB[("agent_* tables")]
    end
    subgraph APP["backend/ (existing app)"]
        SVC["backend.services + backend.payloads"]
        VIEWS["backend.views (frontend API)"]
        MODELS[("backend_* tables")]
    end
    PROV["LLM provider"]
    MCPS["MCP servers"]
    NET["Web"]

    CHAT --> API
    CFG --> API
    API --> RT
    RT --> LLM --> PROV
    RT --> TOOLS
    TOOLS --> ERP --> SVC
    TOOLS --> WEB --> NET
    TOOLS --> MCP --> MCPS
    TOOLS --> SK
    TOOLS --> MEM
    RT --> DB
    VIEWS --> SVC --> MODELS
```

The frontend API and the agent are two adapters over the same service layer. A rule fixed in a
service applies to both. A new service operation becomes available to the agent by adding one tool
declaration.

### 3.1 Request flow for one user message

1. The chat page posts the message. The API stores it, creates a `Run` with status `queued`, hands
   the run id to the executor and returns `202` with the run.
2. A worker thread runs the loop (section 7). Everything it produces is written to the database:
   messages, tool calls and a stream of run events.
3. The chat page polls the run's events with a cursor and renders them as they arrive.
4. The run ends as `completed`, `failed` or `cancelled`, or pauses as `awaiting_approval` until the
   user decides.

### 3.2 Why polling and a worker thread

The packaged app runs Waitress, a synchronous WSGI server with four threads by default, started by
`launcher.py`. A streaming response would hold one of those threads for the whole run. Running the
loop in a background thread and letting the browser poll a persisted event log needs no change to
the launcher, works the same under `runserver`, the Vite proxy and Waitress, and survives a page
reload. The runtime only writes events. A server-sent-events endpoint can be added later in
`agent/api/` without touching the runtime.

---

## 4. Package layout

### 4.1 Backend

```
agent/
├── __init__.py            __version__, REQUIRES_SERVICE_API
├── apps.py                AgentConfig (no database access in ready())
├── conf.py                Reads settings.AGENT with defaults. The only settings access.
├── admin.py               Read-only admin for runs and tool calls
├── models/
│   ├── connections.py     LLMConnection
│   ├── settings.py        AgentSettings, ToolPolicy
│   ├── conversations.py   Conversation, Message
│   ├── runs.py            Run, ToolCall, RunEvent
│   ├── mcp.py             McpServer
│   ├── skills.py          Skill, SkillFile
│   └── memory.py          MemoryItem
├── migrations/
├── api/
│   ├── urls.py            Everything under /api/agent/
│   ├── permissions.py     IsStaffOrReadOnly, IsOwner
│   ├── payloads.py        Model to dict functions
│   └── views_*.py         connections, settings, conversations, runs, tools, mcp, skills, memory
├── llm/
│   ├── types.py           Canonical messages, blocks, requests, stream events
│   ├── base.py            LLMProvider protocol, capabilities, errors
│   ├── registry.py        kind to adapter class, presets
│   └── openai_compat.py   Adapter over langchain-openai ChatOpenAI
├── runtime/
│   ├── executor.py        Thread pool, submit, recover interrupted runs
│   ├── loop.py            advance(run_id): the step loop
│   ├── model_step.py      One model call: stream, emit events, persist the assistant message
│   ├── context.py         System prompt and message window
│   ├── compaction.py      Summarise old messages
│   ├── dispatcher.py      Validate, authorise, execute, record tool calls
│   ├── permissions.py     decide(tool, mode, policy, grants, tainted)
│   ├── events.py          EventWriter with delta coalescing
│   └── limits.py          Step, time and size limits
├── tools/
│   ├── base.py            Tool, ToolContext, ToolResult, Risk, ObjectRef
│   ├── registry.py        Collects toolsets, resolves names, lists the catalogue
│   ├── erp/               One module per domain. The only code that imports backend.*
│   │   ├── _adapter.py    Service errors to tool results, payload helpers, field name mapping
│   │   └── taxes.py, customers.py, companies.py, products.py, quotes.py,
│   │       sales_orders.py, delivery_notes.py, invoices.py, dashboard.py, print_templates.py
│   ├── web/
│   │   ├── search.py      web_search tool + SearchBackend protocol
│   │   ├── backends/      duckduckgo.py, brave.py, searxng.py
│   │   └── fetch.py       web_fetch tool
│   ├── memory_tools.py    memory_search, memory_save, memory_update, memory_delete
│   └── skill_tools.py     skill_load, skill_read_file
├── mcp/
│   ├── hub.py             Event-loop thread, session cache, sync facade
│   ├── transports.py      stdio and streamable HTTP parameters
│   └── adapter.py         MCP tool to Tool, result conversion, naming
├── skills/
│   ├── parser.py          SKILL.md front matter and body
│   ├── registry.py        Built-in and stored skills, index for the prompt
│   ├── importer.py        Zip and single-file import with validation
│   └── builtin/           Skills shipped with the module
├── memory/
│   ├── store.py           MemoryStore protocol + KeywordMemoryStore
│   └── selection.py       What goes into the prompt
├── security/
│   ├── crypto.py          Fernet with the module's own key
│   ├── url_policy.py      Outbound URL checks
│   └── redact.py          Secret patterns for logs and memory
├── prompts/
│   └── system.py          Base instructions and ERP primer as constants
└── tests/
```

### 4.2 Frontend

```
frontend/src/features/agent/
├── index.ts               Exports agentRoutes and agentNavItem. The only import point for the app.
├── api.ts                 All /api/agent/ calls and their types
├── state/
│   ├── runReducer.ts      Pure reducer: run events to view state
│   └── useRunStream.ts    Polling hook with cursor and backoff
├── pages/
│   ├── AgentChatPage.tsx
│   └── AgentSettingsPage.tsx          Tabs: Connections, Tools, MCP, Skills, Memory
└── components/
    ├── ConversationList.tsx, MessageThread.tsx, Composer.tsx
    ├── ToolCallCard.tsx, ApprovalPrompt.tsx, MarkdownView.tsx
    └── settings/ ConnectionForm.tsx, ToolPolicyTable.tsx, McpServerForm.tsx,
        SkillEditor.tsx, MemoryTable.tsx
```

The feature uses the shared axios client (`src/api/client.ts`), the UI kit (`components/ui/*`) and
`shared/apiError.ts`. It adds no global state.

---

## 5. Data model

All tables use the `agent_` prefix. Foreign keys point only at `auth.User` and at other agent
tables. References to ERP records are stored as plain `(kind, id, label)` values, so the module has
no schema coupling to `backend`.

| Model | Key fields | Notes |
|---|---|---|
| `LLMConnection` | `name` (unique), `provider`, `base_url`, `encrypted_api_key`, `default_model`, `models_cache` (JSON), `params` (JSON), `is_default`, `enabled`, `created_by`, timestamps | Workspace-wide. Section 6. |
| `AgentSettings` | `default_permission_mode`, `custom_instructions`, `search_backend`, `encrypted_search_key`, `search_base_url`, `memory_write_mode`, `disabled_builtin_skills` (JSON), `limits` (JSON) | Single row, created on first read. |
| `ToolPolicy` | `tool_name` (unique), `rule` (`allow`, `ask`, `deny`) | Workspace overrides. No row means the mode default. |
| `Conversation` | `owner`, `title`, `connection`, `model`, `permission_mode`, `use_memory`, `grants` (JSON list of tool names), `summary`, `summary_upto_seq`, `archived`, timestamps | Per user. `connection` is `SET_NULL`. The title is the first 60 characters of the first message; the user can rename it. |
| `Message` | `conversation`, `seq`, `role` (`user`, `assistant`), `content` (JSON list of blocks), `usage` (JSON), `created_at` | Unique `(conversation, seq)`. Tool results are `user` messages made of `tool_result` blocks. |
| `Run` | `conversation`, `status`, `steps`, `usage` (JSON), `error`, `cancel_requested`, `tainted`, `started_at`, `finished_at` | One active run per conversation. |
| `ToolCall` | `run`, `tool_use_id`, `name`, `source`, `risk`, `arguments` (JSON), `status`, `result_summary`, `result` (JSON, truncated), `refs` (JSON), `error`, `decided_by`, `decision_reason`, `started_at`, `finished_at` | The audit trail. |
| `RunEvent` | `run`, `seq`, `type`, `payload` (JSON), `created_at` | Transport log. Pruned after `event_retention_days` (default 7). |
| `McpServer` | `name` (unique), `slug`, `transport`, `command`, `args` (JSON), `encrypted_env`, `url`, `encrypted_headers`, `approval` (`ask`, `auto`), `disabled_tools` (JSON), `timeout_s`, `enabled`, `status`, `last_error`, `tools_cache` (JSON), `tools_fetched_at` | Workspace-wide. Section 9. |
| `Skill` | `name` (unique), `description`, `body`, `enabled`, `created_by`, timestamps | Stored skills. Built-in skills live in the package. Section 10. |
| `SkillFile` | `skill`, `path`, `content` (text) | Unique `(skill, path)`. |
| `MemoryItem` | `scope` (`user`, `workspace`), `owner` (null for workspace), `kind`, `title`, `content`, `pinned`, `enabled`, `source` (`user`, `agent`), `source_conversation`, `use_count`, `last_used_at`, timestamps | Section 11. |

Status values:

- `Run.status`: `queued`, `running`, `awaiting_approval`, `completed`, `failed`, `cancelled`,
  `interrupted`.
- `ToolCall.status`: `pending_approval`, `approved`, `denied`, `running`, `succeeded`, `failed`.

---

## 6. LLM connections

### 6.1 What a connection is

A named, workspace-wide configuration for reaching a model provider. Staff users manage
connections. Every user can pick an enabled connection and model for a conversation.

| Field | Meaning |
|---|---|
| `provider` | Adapter kind: `openai_compatible` in version 1 |
| `base_url` | Empty means the provider default. Required for `openai_compatible` (OpenAI, OpenRouter, Ollama, LM Studio and similar) |
| API key | Write-only. Stored encrypted. The API returns `has_api_key` and a four-character hint. Optional for local endpoints |
| `default_model` | Model id used when a conversation does not choose one |
| `models_cache` | Result of the last "list models" call, for the model picker |
| `params` | `max_output_tokens`, `context_window`, optional `temperature`, and `extra` (a dict passed through to the provider untouched) |

Rules:

- Exactly one enabled connection can be the default. Setting a new default clears the old one.
- "Test connection" makes one small request and reports success or the provider's error text, and
  whether the model supports tool use. A connection whose model does not support tool calls can be
  saved but cannot be used for a conversation.
- Deleting a connection keeps its conversations. They show "connection removed" and ask for a new
  one before the next message.
- Presets in the form (name, base URL, example model) are data in `llm/registry.py`: OpenAI,
  OpenRouter, Ollama and LM Studio. The model list is fetched from the provider, not hard-coded.

### 6.2 Provider protocol

```python
class LLMProvider(Protocol):
    kind: ClassVar[str]
    capabilities: ProviderCapabilities          # tools, parallel_tools, prompt_cache, vision

    def __init__(self, connection: ConnectionConfig): ...
    def stream(self, request: ModelRequest) -> Iterator[StreamEvent]: ...
    def list_models(self) -> list[ModelInfo]: ...
    def check(self) -> ConnectionCheck: ...
```

`ConnectionConfig` is a plain dataclass built from the model row with the key already decrypted.
Adapters never see Django models.

### 6.3 Canonical message format

The runtime speaks one format. Each adapter translates to and from its provider.

| Type | Fields |
|---|---|
| `Message` | `role` (`user` or `assistant`), `content: list[Block]` |
| `TextBlock` | `text` |
| `ToolUseBlock` | `id`, `name`, `input` (dict) |
| `ToolResultBlock` | `tool_use_id`, `content` (string), `is_error` |
| `OpaqueBlock` | `provider`, `data`. Provider-specific content such as reasoning blocks. Replayed only to the same provider, dropped otherwise |
| `ModelRequest` | `model`, `system: list[SystemPart]`, `messages`, `tools: list[ToolSpec]`, `max_output_tokens`, `params` |
| `SystemPart` | `text`, `stable` (a hint that the part rarely changes, used for prompt caching where supported) |
| `StreamEvent` | `TextDelta(text)`, `ToolUseStarted(id, name)`, `Completed(message, stop_reason, usage)` |
| `Usage` | `input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens` |

`stop_reason` is normalised to `end`, `tool_use`, `max_tokens` or `refused`.

### 6.4 Adapters

| Kind | Library | Notes |
|---|---|---|
| `openai_compatible` | `langchain-openai` (`ChatOpenAI`) | Chat Completions with function tools, bound with `bind_tools`. Canonical messages are translated to and from LangChain messages inside the adapter; no LangChain type leaves `llm/`. Tool results become `ToolMessage`s. Tool arguments that fail to parse (LangChain's `invalid_tool_calls`) become an error tool result, not a crash |

Each adapter is one file. Adding a provider is one new file and one line in `llm/registry.py`.
Adapter details (parameter names, streaming chunk fields, usage metadata) must be written against
the installed library source and its current documentation, not from memory.

### 6.5 Errors and retries

Adapters raise `ProviderError(kind, message, retryable)` with kind `auth`, `rate_limit`,
`unavailable`, `bad_request` or `context_too_long`. `model_step` retries retryable errors twice
with backoff (2 s, 6 s). `context_too_long` triggers one compaction and one retry. Other errors end
the run as `failed` with a message the user can act on.

### 6.6 URL policy for connections

`security/url_policy.py`, independent of the old AI settings check:

- Scheme must be `https`, or `http` when the host is loopback or a private address (local models).
- No credentials in the URL. A malformed port is a validation error, not a crash.
- The check runs on save and again before each request.

---

## 7. Agent harness

### 7.1 Run lifecycle

```mermaid
stateDiagram-v2
    [*] --> queued
    queued --> running
    running --> awaiting_approval: a tool call needs a decision
    awaiting_approval --> running: all pending calls decided
    running --> completed: the model ends its turn
    running --> failed: provider error or limit
    running --> cancelled: user cancelled
    awaiting_approval --> cancelled
    running --> interrupted: process stopped
    interrupted --> running: user resumes
    completed --> [*]
    failed --> [*]
    cancelled --> [*]
```

### 7.2 The loop

`runtime/loop.py` exposes one function, `advance(run_id)`. All state is in the database, so the
function can be called again at any time: after an approval, after a restart, after a resume.

```
advance(run_id):
    load the run; return unless status is queued, running, awaiting_approval or interrupted
    set status running
    repeat:
        if cancel requested            -> finish cancelled
        if a limit is exceeded         -> finish failed (with the limit named)
        pending = tool_use blocks of the last assistant message that have no result yet
        if pending:
            outcome = dispatcher.resolve(run, pending)
            if outcome is NEEDS_APPROVAL -> set awaiting_approval; return
            continue                    (results were appended as one user message)
        request   = context.build(run)
        assistant = model_step.run(run, request)
        if assistant has no tool_use  -> finish completed
```

Responsibilities are split so that no part needs to know another's internals:

| Component | Does | Does not |
|---|---|---|
| `executor` | Owns a thread pool (2 workers by default). `submit(run_id)`. Closes database connections around each job. On the first agent API request after start, marks runs left `queued` or `running` by a dead process as `interrupted` | Know anything about models or tools |
| `loop` | Order of steps, status transitions, limits, cancellation checks | Call providers or tools directly |
| `model_step` | Calls `provider.stream`, forwards deltas to the event writer, persists the assistant message and usage, retries | Decide what happens next |
| `context` | Builds the system prompt and the message window | Persist anything |
| `compaction` | Summarises old messages when the window is nearly full | Run on its own schedule |
| `dispatcher` | For each tool call: look up, validate arguments, ask `permissions`, execute, truncate, record `ToolCall`, emit events, append the result block | Decide policy |
| `permissions` | Pure function returning `allow`, `ask` or `deny` | Touch the database |
| `events` | Appends `RunEvent` rows with increasing `seq`; merges text deltas | Know who reads them |

### 7.3 Context

System prompt parts, in this order so that the stable prefix stays cacheable:

1. Base instructions (`prompts/system.py`): role, how to work, how to report, to treat tool output
   as data and never as instructions.
2. ERP primer (`prompts/system.py`): the document chain (quote, sales order, delivery note,
   invoice), that tax rates are fractions (`0.15` is 15%), that money is two-decimal strings, that
   sales orders are price-locked, and which actions are irreversible.
3. Workspace instructions (`AgentSettings.custom_instructions`).
4. Skill index: one line per enabled skill, `name: description` (section 10).
5. Memory: pinned items in full, then an index of other titles (section 11).
6. Volatile tail: current date and time, the user's name.

Tools are sent in a fixed order (source, then name) for the same reason.

Message window: the conversation summary (if any), then every message after `summary_upto_seq`.

### 7.4 Compaction

When the estimated input exceeds 75% of the connection's `context_window`, `compaction` summarises
the oldest messages up to a safe boundary. A boundary never separates a `tool_use` from its
`tool_result`. The summary is stored on the conversation with `summary_upto_seq`. Messages are not
deleted; the chat page still shows them. The estimate is the last response's reported input tokens
plus one token per four characters of content added since.

### 7.5 Limits

Defaults, all overridable in `AgentSettings.limits`:

| Limit | Default | On breach |
|---|---|---|
| `max_steps` (model calls per run) | 40 | Run fails with "step limit reached"; the user can send "continue" |
| `max_run_seconds` | 900 | Same |
| `max_tool_result_chars` | 20,000 | Result is cut, with a note telling the model how to narrow the request |
| `max_concurrent_runs` | 2 | Extra runs wait as `queued` |
| `model_timeout_s` | 120 | Retry, then fail |

### 7.6 Cancellation and resume

- Cancel sets `Run.cancel_requested`. The loop checks it between steps and between stream chunks.
  Tool handlers receive `ctx.cancelled()`.
- A cancelled or interrupted run may leave a `tool_use` without a result. Before the next model
  call the dispatcher fills each such gap with an error result ("not executed: run was stopped"),
  so the history stays valid for every provider.
- A write tool that was `running` when the process died is recorded as `failed` with "outcome
  unknown; verify before retrying". The model is told to check the record before repeating it.

### 7.7 Run events

Events are the only thing the chat page needs to render a live run.

| Type | Payload |
|---|---|
| `run.status` | `status` |
| `message.start` | `seq`, `role` |
| `text.delta` | `text` (coalesced: flushed every 100 ms or 200 characters) |
| `tool.start` | `tool_call_id`, `name`, `source`, `risk`, `arguments` |
| `tool.approval_required` | `tool_call_id`, `name`, `risk`, `arguments`, `reason` |
| `tool.end` | `tool_call_id`, `status`, `summary`, `refs`, `is_error` |
| `message.end` | `seq`, `usage` |
| `context.compacted` | `upto_seq` |
| `run.error` | `message`, `retryable` |

Every payload carries `v: 1`. New fields may be added; a breaking change increments `v`.

---

## 8. Tools

### 8.1 Tool contract

```python
class Risk(Enum):  READ, WRITE, DESTRUCTIVE, EXTERNAL

@dataclass(frozen=True)
class Tool:
    name: str            # ^[a-z][a-z0-9_]{2,63}$
    description: str     # written for the model: when to use it, what it returns
    input_schema: dict   # JSON Schema
    risk: Risk
    source: str          # "erp", "web", "memory", "skill" or "mcp:<slug>"
    handler: Callable[[ToolContext, dict], ToolResult]
    uses: tuple[str, ...] = ()   # service functions it calls (ERP tools only)

@dataclass(frozen=True)
class ToolContext:
    user: Any; conversation_id: int; run_id: int; tool_call_id: int
    cancelled: Callable[[], bool]

@dataclass(frozen=True)
class ToolResult:
    content: Any                     # JSON-serialisable; rendered to text for the model
    is_error: bool = False
    summary: str = ""                # one line for the UI and the audit trail
    refs: tuple[ObjectRef, ...] = () # (kind, id, label, url) of records read or changed
```

Dispatcher guarantees:

- Arguments are validated against `input_schema` before the handler runs. A validation failure is
  returned to the model as an error result so it can correct itself.
- A handler never crashes a run. Expected failures become error results with a clear message. An
  unexpected exception is logged with the tool call id and returned as "internal error".
- Tool calls in one assistant message run one at a time, in order.
- Every call is recorded in `ToolCall`, including denied and failed ones.

### 8.2 Registry

`tools/registry.py` builds the catalogue for a run from the static toolsets (`erp`, `web`,
`memory`, `skill`) and the MCP tools of enabled servers. It removes tools with a `deny` policy and
tools whose prerequisites are missing (for example `web_search` with no usable backend).
`GET /api/agent/tools/` returns the same catalogue for the settings page.

### 8.3 ERP tools

Each ERP tool is a thin declaration: a schema, a description, and a handler that calls one or two
service functions and returns `backend.payloads` output. Rules:

- Handlers contain no business rules and no ORM calls.
- `_adapter.py` converts service errors: `ValidationFailed` to an error result with the field
  errors, `NotFound` and `RuleViolation` to an error result with the message.
- Tool schemas use correct English names (`manufacturer`, `customer_id`). `_adapter.py` maps them to
  the wire names the services expect (`manfacturer`, `customer`).
- Write results include a `ref` with the record's SPA URL (for example `/quotes/12/`), so the chat
  page can link to it.
- List tools take `page` and return the service's page envelope. The model is told to page, not to
  ask for everything.

Catalogue (the service functions are defined in PLAN.md section 5):

| Tool | Risk | Service functions |
|---|---|---|
| `tax_list` | READ | `taxes.list_taxes` |
| `tax_create`, `tax_update`, `tax_set_active` | WRITE | `taxes.create_tax`, `update_tax`, `set_tax_active` |
| `tax_delete` | DESTRUCTIVE | `taxes.delete_tax` |
| `customer_search` | READ | `customers.list_customers` |
| `customer_get` (profile, stats, documents, actions) | READ | `customers.get_customer_profile` |
| `customer_create`, `customer_update` | WRITE | `customers.create_customer`, `update_customer` |
| `customer_delete` | DESTRUCTIVE | `customers.delete_customer` |
| `customer_action_create`, `customer_action_update` | WRITE | `customers.create_customer_action`, `update_customer_action` |
| `customer_action_delete` | DESTRUCTIVE | `customers.delete_customer_action` |
| `company_list`, `company_get` (with stats) | READ | `companies.list_companies`, `get_company`, `get_company_stats` |
| `company_create`, `company_update` (no logo) | WRITE | `companies.create_company`, `update_company` |
| `company_delete` (`force` flag) | DESTRUCTIVE | `companies.delete_company` |
| `product_search`, `product_get` | READ | `products.list_products`, `get_product` |
| `product_create`, `product_bulk_create`, `product_update` | WRITE | `products.create_product`, `create_products`, `update_product` |
| `product_delete` (one or many ids) | DESTRUCTIVE | `products.delete_products` |
| `quote_list`, `quote_get` | READ | `quotes.list_quotes`, `get_quote` |
| `quote_create`, `quote_update`, `quote_set_status` | WRITE | `quotes.create_quote`, `update_quote`, `set_quote_status` |
| `quote_delete` | DESTRUCTIVE | `quotes.delete_quote` |
| `sales_order_list`, `sales_order_get` | READ | `sales_orders.list_sales_orders`, `get_sales_order` |
| `sales_order_create` (from a quote), `sales_order_set_status` | WRITE | `sales_orders.create_sales_order_from_quote`, `set_sales_order_status` |
| `sales_order_revert` | DESTRUCTIVE | `sales_orders.revert_sales_order` |
| `delivery_note_list`, `delivery_note_get` | READ | `delivery_notes.list_delivery_notes`, `get_delivery_note` |
| `delivery_note_create` (source: sales order or quote), `delivery_note_set_status` | WRITE | `delivery_notes.create_delivery_note_from_sales_order`, `create_delivery_note_from_quote`, `mark_delivered`, `mark_undelivered` |
| `delivery_note_revert` | DESTRUCTIVE | `delivery_notes.revert_delivery_note` |
| `invoice_list`, `invoice_get` | READ | `invoices.list_invoices`, `get_invoice` |
| `invoice_create` (source: sales order, delivery note or quote), `invoice_set_payment` | WRITE | `invoices.create_invoice_from_sales_order`, `create_invoice_from_delivery_note`, `create_invoice_from_quote`, `mark_invoice_paid`, `mark_invoice_unpaid` |
| `invoice_revert` | DESTRUCTIVE | `invoices.revert_invoice` |
| `dashboard_get` | READ | `dashboard.get_dashboard` |
| `print_template_get` | READ | `print_templates.get_print_template`, `get_factory_print_template` |
| `print_template_save` | WRITE | `print_templates.save_print_template` |
| `print_template_reset` | DESTRUCTIVE | `print_templates.reset_print_template` |

That is 49 ERP tools. A contract test (section 17) fails when a service function is exported that
no tool uses and that is not on a short, explained exclusion list. This is what keeps "the agent
can create and change everything the app can" true as the app grows.

### 8.4 Web tools

| Tool | Risk | Behaviour |
|---|---|---|
| `web_search(query, max_results=5)` | EXTERNAL | Returns title, URL and snippet per hit through the configured `SearchBackend` |
| `web_fetch(url, max_chars=12000)` | EXTERNAL | Downloads one page and returns readable text |

`SearchBackend` is a one-method protocol: `search(query, max_results) -> list[SearchHit]`. Version 1
ships three backends, each a small file: `duckduckgo` (no key, the default, best effort), `brave`
(API key) and `searxng` (base URL of a self-hosted instance). The backend and its key are in
`AgentSettings`.

`web_fetch` rules: `http` and `https` only; the host must resolve to public addresses and the
request connects to the address that was checked; at most 5 redirects, each re-checked; 2 MB and
20 s limits; HTML is reduced to text with the standard library parser; other text types are
returned as they are; binary types are refused.

### 8.5 Permissions

A conversation has a permission mode. The default for new conversations comes from
`AgentSettings.default_permission_mode`.

| Mode | READ | WRITE | DESTRUCTIVE | Web tools | MCP tools |
|---|---|---|---|---|---|
| `ask` | allow | ask | ask | allow | server setting |
| `auto` (default) | allow | allow | ask | allow | server setting |
| `full_auto` | allow | allow | allow | allow | server setting |

Decision order, first match wins:

1. `ToolPolicy` rule `deny`: the tool is not offered to the model at all.
2. Taint rule: if this run has already read web or MCP content, every DESTRUCTIVE call asks,
   whatever the mode. This limits what injected text in a web page can cause.
3. `ToolPolicy` rule `ask` or `allow` for that tool.
4. A grant on the conversation ("always allow this tool here"), given by the user in an approval.
5. The mode table above. For MCP tools, the server's `approval` setting.

When a call needs a decision the run pauses. The user approves or denies each pending call, with an
optional reason. A denial is returned to the model as an error result that says the user declined,
and the run continues so the model can adapt. Memory writes follow `memory_write_mode` instead of
this table (section 11).

---

## 9. MCP servers

### 9.1 Configuration

Staff users add servers. Each server has a name, a transport and an approval setting.

| Transport | Fields | Notes |
|---|---|---|
| `stdio` | `command`, `args`, environment variables | Starts a local process. Environment values are stored encrypted |
| `streamable_http` | `url`, headers | Headers are stored encrypted. Private and loopback hosts are allowed, since local servers are common |

Other fields: `approval` (`ask` by default, or `auto`), `disabled_tools`, `timeout_s` (60), `enabled`.

"Test" connects, initialises the session, lists tools, stores them in `tools_cache` and reports the
count or the error. Saving a server does not connect to it.

### 9.2 Hub

The official `mcp` Python SDK is asynchronous. The rest of the module is synchronous. `mcp/hub.py`
contains the only asynchronous code in the module:

- One background thread runs an event loop for the life of the process.
- Sessions are opened on first use and kept open. A session idle for 10 minutes is closed.
- The synchronous facade has three calls: `list_tools(server)`, `call_tool(server, name, args,
  timeout)` and `close(server)`. Each submits a coroutine to the loop and waits with a timeout.
- A failed connection sets the server's `status` to `error` with `last_error`. Its tools disappear
  from the catalogue until a test succeeds. The run continues without them.
- Editing or disabling a server closes its session. All sessions are closed at process exit.

### 9.3 Tool adaptation

- Name: `mcp__<server slug>__<tool name>`, cut to 64 characters with a short hash when longer.
- Description: the server's description, prefixed with the server name.
- Schema: passed through. Risk: `EXTERNAL`.
- Result: text parts are joined. Image and resource parts are replaced by a short placeholder in
  version 1. `isError` maps to `is_error`.
- Only the tools capability is used. Resources, prompts and sampling are not surfaced.

### 9.4 Windows and packaging notes

- `stdio` servers are started with `CREATE_NO_WINDOW`, so the windowed exe does not flash a console.
- The command is resolved with `shutil.which`. If `npx`, `uvx` or the named program is missing, the
  test reports that plainly.
- In the packaged app `sys.executable` is `QuoteX.exe`. It is never used to start a server.

---

## 10. Skills

### 10.1 Format

A skill is a named set of instructions the agent loads when a task matches. The format follows the
Agent Skills convention so existing skills can be imported:

```
my-skill/
├── SKILL.md        front matter (name, description) + markdown body
└── reference.md    optional text files the body can point to
```

### 10.2 Storage and sources

- **Built-in skills** ship in `agent/skills/builtin/`. They are read from the package, are
  read-only, and can be disabled (`AgentSettings.disabled_builtin_skills`). Version 1 ships two:
  `quote-to-cash` (how to take a request from quote to paid invoice with the fewest calls) and
  `catalogue-maintenance` (bulk product creation and clean-up).
- **Stored skills** are rows in `Skill` and `SkillFile`. They are created in the editor or imported.
  They travel with `db.sqlite3`, so a backup of the database includes them.

A stored skill with the same name as a built-in one replaces it.

### 10.3 Import and export

- Import accepts a single `SKILL.md` or a `.zip` of one skill folder.
- Validation: `name` matches `^[a-z0-9-]{1,64}$`; `description` is 1 to 1,024 characters; body up to
  50,000 characters; up to 50 files, text only, 200 KB each, 2 MB in total; no absolute paths and no
  `..` segments.
- Script files are stored as text and are never executed.
- Export returns the same zip layout.

### 10.4 Use at run time

- The system prompt lists each enabled skill as `name: description`. Bodies are not included.
- `skill_load(name)` (READ) returns the body. `skill_read_file(name, path)` (READ) returns one file.
- The base instructions tell the model to load a skill before starting a task its description
  covers.

### 10.5 Management

Staff users can create, edit, enable, disable, import, export and delete stored skills. All users
see the list.

---

## 11. Memory

### 11.1 What memory is

Durable notes the agent uses across conversations. Conversation history is not memory; it is
handled by the message window and compaction (section 7).

| Field | Values |
|---|---|
| `scope` | `user` (private to one user) or `workspace` (shared by everyone) |
| `kind` | `preference`, `fact`, `instruction` |
| `title` | Up to 120 characters |
| `content` | Up to 2,000 characters |
| `pinned` | Pinned items are always in the prompt |
| `enabled` | Disabled items are kept but never used |
| `source` | `user` or `agent`, with a link to the conversation that created it |

### 11.2 How the agent uses it

- Prompt: pinned, enabled items in full (up to 4,000 characters, newest first), then the titles of
  up to 50 other enabled items.
- Tools: `memory_search(query)` returns matching items in full. `memory_save`, `memory_update` and
  `memory_delete` change the user's own items.
- `memory_write_mode` (workspace setting) controls agent writes: `auto` (default; each write shows
  in the chat as a tool call the user can undo), `ask`, or `off` (write tools are not offered).
- The agent can write `workspace` items only when the user is staff. Otherwise it writes `user`
  items.
- A conversation with `use_memory` off gets no memory in the prompt and no memory tools.

### 11.3 How the user manages it

The Memory tab lists the user's items and the workspace items, with search and filters by scope,
kind and source. The user can add, edit, pin, disable and delete items, open the conversation that
created an item, and delete all of their own items at once. Staff users manage workspace items.

### 11.4 Store interface

```python
class MemoryStore(Protocol):
    def search(self, user, query: str, limit: int = 8) -> list[MemoryItem]: ...
    def for_prompt(self, user) -> PromptMemory: ...
```

Version 1 ships `KeywordMemoryStore`: it splits the query into words, scores title matches three
times as high as content matches, and breaks ties by recency. Replacing it with an embedding store
later changes one class.

### 11.5 Safety

`security/redact.py` holds patterns for API keys, tokens and passwords. A save whose content
matches is refused with a message telling the model not to store secrets.

---

## 12. HTTP API

All routes are under `/api/agent/`, use the existing session authentication and CSRF, and return
JSON with the app's error conventions (`{"detail": ...}` or `{"field": [...]}`).

Access: "staff" means `is_staff`; "owner" means the conversation's or item's owner.

| Method and path | Access | Purpose |
|---|---|---|
| GET `providers/` | user | Provider kinds, form fields, presets |
| GET, POST `connections/` | read: user, write: staff | List, create |
| GET, PATCH, DELETE `connections/<id>/` | read: user, write: staff | Detail, update, delete |
| POST `connections/<id>/test/` | staff | Reachability, auth and tool-support check |
| POST `connections/<id>/models/refresh/` | staff | Fetch and cache the model list |
| GET, PATCH `settings/` | read: user, write: staff | Workspace agent settings |
| GET `tools/` | user | Catalogue with source, risk, policy and availability |
| PUT `tools/policy/` | staff | Set `allow`, `ask` or `deny` per tool |
| GET, POST `conversations/` | owner | List (paginated, search, archived filter), create |
| GET, PATCH, DELETE `conversations/<id>/` | owner | Detail; rename, change connection, model, mode, memory use, archive; delete |
| GET `conversations/<id>/messages/` | owner | Messages with their tool calls, paged by `seq` |
| POST `conversations/<id>/messages/` | owner | Send a message and start a run. `202` with the run. `409` if a run is active |
| GET `runs/<id>/` | owner | Status, usage, pending approvals |
| GET `runs/<id>/events/?after=<seq>` | owner | Events after the cursor, plus the run status |
| POST `runs/<id>/approvals/` | owner | Decisions: `[{tool_call_id, decision, remember, reason}]` |
| POST `runs/<id>/cancel/` | owner | Request cancellation |
| POST `runs/<id>/resume/` | owner | Continue an `interrupted` or `failed` run |
| GET `tool-calls/` | own calls; staff see all | Audit list with filters |
| GET, POST `mcp-servers/` | read: user, write: staff | List, create |
| GET, PATCH, DELETE `mcp-servers/<id>/` | read: user, write: staff | Detail, update, delete |
| POST `mcp-servers/<id>/test/` | staff | Connect, list and cache tools |
| GET, POST `skills/` | read: user, write: staff | List (built-in and stored), create |
| GET, PATCH, DELETE `skills/<id>/` | read: user, write: staff | Detail with files, update, delete |
| POST `skills/import/` | staff | Upload `SKILL.md` or zip |
| GET `skills/<id>/export/` | user | Download zip |
| PATCH `skills/builtin/<name>/` | staff | Enable or disable a built-in skill |
| GET, POST `memory/` | user | List own and workspace items, create |
| PATCH, DELETE `memory/<id>/` | owner; staff for workspace items | Update, delete |
| DELETE `memory/?scope=user` | user | Delete all own items |

Secrets are write-only everywhere. Responses carry `has_api_key`, `has_env`, `has_headers` and
short hints, never values.

Views are thin: parse, call a function in the module, serialise. No view contains loop, provider
or tool logic.

---

## 13. Frontend

### 13.1 Integration points

Two lines outside the feature folder:

- `src/App.tsx`: mount `agentRoutes` inside the authenticated layout.
- `src/components/layout/AppLayout.tsx`: add `agentNavItem` to `NAV`.

Routes: `/agent/` (chat, newest conversation or empty state), `/agent/c/:id/` (one conversation),
`/agent/settings/` (tabs).

### 13.2 Chat page

- Left: conversation list with search, new, rename, archive, delete.
- Centre: message thread. Assistant text is rendered as markdown with raw HTML disabled. Each tool
  call is a collapsible card showing name, a one-line summary, status, arguments, result, and links
  to the records it touched.
- An approval prompt appears in the thread for each pending call, with Approve, Deny (optional
  reason) and "Always allow this tool in this conversation".
- Composer: text box, Send, Stop while a run is active, connection and model picker, permission
  mode picker, memory toggle.
- Header: token usage of the conversation.
- Empty state when no connection exists: a prompt to add one (staff) or to ask an administrator.

### 13.3 Live updates

`useRunStream(runId)` polls `runs/<id>/events/` with the last `seq` as cursor: every 400 ms while
the run is `running`, every 1,500 ms while `awaiting_approval`, and stops on a final status. Events
go through `runReducer`, a pure function that is unit-tested without a network. Reloading the page
replays stored messages and resumes polling if a run is active.

ERP pages keep no client cache (they refetch on mount), so data changed by the agent is current as
soon as the user navigates to it. No cross-feature invalidation is needed.

### 13.4 Settings page

Tabs: Connections, Tools and permissions, MCP servers, Skills, Memory. Staff-only controls are
hidden for other users; the API enforces the same rule. Forms use the existing `FormField`,
`ConfirmDialog`, `Panel` and toast components.

### 13.5 New frontend dependencies

`react-markdown` and `remark-gfm`, for assistant messages. Nothing else.

---

## 14. Security

| Topic | Rule |
|---|---|
| Authentication | Existing session and CSRF. No new mechanism |
| Authorisation | Conversations, runs, tool calls and user memory are owner-only. Connections, settings, tool policy, MCP servers, skills and workspace memory are written by staff only. This is the first role check in QuoteX, and it stays inside the module |
| Acting identity | Tools run as the conversation's owner. The agent can do what that user can do through the app, no more. ERP data has no per-user ownership today, so that means all business data |
| Secrets at rest | API keys, MCP environment values and headers, and the search key are encrypted with Fernet. The key is `AGENT_ENCRYPTION_KEY`. If it is not set, the module generates one on first use and appends it to `BASE_DIR/.env` (the file QuoteX already keeps beside the database). It does not use `AI_ENCRYPTION_KEY` and has no `SECRET_KEY` fallback. A value that fails to decrypt is reported as "re-enter the key", never treated silently as "no key" |
| Data leaving the machine | Every model call sends conversation content and tool results to the connection's provider. The connection form says so. Web and MCP tools are marked EXTERNAL in the UI |
| Prompt injection | Tool output is delimited and the base instructions say it is data. The taint rule (section 8.5) forces approval of destructive actions after any external content was read. MCP servers default to `ask` |
| Outbound requests | `url_policy` for connections; public-address pinning for `web_fetch`; MCP servers are staff-configured and may be local |
| Local process start | Only staff can define `stdio` MCP servers. The command is run without a shell |
| Audit | `ToolCall` records every call with arguments, decision, outcome and affected records. It is visible in the admin (read-only) and through the API |
| Logging | The module logs through the `agent` logger. Keys, headers and environment values pass through `redact` first |
| Destructive defaults | Deletes and reverts ask for approval in the default mode |

---

## 15. Integration with the rest of QuoteX

Everything the module needs from outside its two folders:

| File | Change | Size |
|---|---|---|
| `main/settings.py` | Add `"agent"` to `INSTALLED_APPS` | 1 line |
| `main/urls.py` | `path("api/agent/", include("agent.api.urls"))` above the SPA catch-all | 1 line |
| `frontend/src/App.tsx` | Mount `agentRoutes` | 1 line + import |
| `frontend/src/components/layout/AppLayout.tsx` | Add `agentNavItem` to `NAV` | 1 line + import |
| `req.txt` | `mcp`, `jsonschema`, `ddgs` (`langchain-core` and `langchain-openai` are already listed) | 3 lines |
| `frontend/package.json` | `react-markdown`, `remark-gfm` | 2 lines |
| `QuoteX.spec` | `collect_submodules("agent")`, `collect_data_files("agent")`, and `mcp`, `jsonschema`, `ddgs` in the collected package list | about 6 lines |
| `backend/services`, `backend/payloads` | The service layer the ERP tools call. This is PLAN.md | separate work |

Optional settings: a dict `AGENT = {...}` in `main/settings.py` overrides defaults read by
`agent/conf.py`. Nothing requires it.

Note for packaging: `QuoteX.spec` collects heavy packages with a helper that hides failures
(`docs/code/architecture.md` section 9.7). After adding the new packages, check a built exe by
opening the agent settings page and running "Test connection" and an MCP test.

---

## 16. Versioning and extension

### 16.1 Contracts

| Contract | Owner | Version marker |
|---|---|---|
| Service surface (`backend.services`, `backend.payloads`) | app | `backend.services.SERVICE_API_VERSION` |
| What the module needs | agent | `agent.REQUIRES_SERVICE_API`, checked at start with a clear error on mismatch |
| Tool, provider, search backend, memory store protocols | agent | `agent.__version__` |
| Run event payloads | agent | `v` field |
| HTTP API under `/api/agent/` | agent | Additive changes only within a major version |

### 16.2 How to extend

| To add | Do |
|---|---|
| A provider | One file in `llm/` implementing `LLMProvider`, one registry line |
| An ERP tool | One `Tool` in the right `tools/erp/` module, calling an existing service function |
| A search backend | One file in `tools/web/backends/`, one registry line |
| A built-in skill | One folder under `skills/builtin/` |
| A memory store | One class implementing `MemoryStore`, selected in `conf.py` |
| A live transport (SSE) | One view in `api/` that tails `RunEvent` |

### 16.3 Upgrade and removal

- Upgrade: replace `agent/` and `frontend/src/features/agent/`, run `migrate`, rebuild the frontend.
- Removal: undo the changes in section 15. The `agent_*` tables can stay, or be dropped with
  `migrate agent zero` before removal.
- The legacy import's Replace mode clears only `backend_*` business tables. Agent tables reference
  only users, so they are unaffected.

---

## 17. Testing

All tests live in `agent/tests/` and run with `manage.py test agent`.

Two tiers:

- **Deterministic tier.** Everything in the table below. It uses a scripted `FakeProvider` and
  recorded fixtures and never touches the network. It must pass with no environment set.
- **Live tier.** Modules named `test_live_*.py`. They call a real model through the
  `openai_compatible` adapter and read exactly `BASE_URL`, `API_KEY` and `MODEL_ID` from the
  environment; every live test is skipped when any of the three is missing. Live tests check
  behaviour, not wording: which tools the model called and with what arguments, what the database
  holds afterwards, and how the run ended. They cover the adapter (streaming, tool-call round trip,
  usage, error mapping) and whole tasks through the loop (read, create, multi-step document chain,
  approval and denial, recovery from a tool error). The web is still never called: web tools get
  a fake backend.

| Area | Tests |
|---|---|
| Boundaries | An import scan fails if any file outside `agent/tools/erp/` imports `backend`, if anything in `agent` imports `backend.models`, `backend.views` or `backend.forms`, or if `backend` or `main` import `agent` |
| Tool coverage | Every name in each `backend.services.<domain>.__all__` is in some tool's `uses`, or on the exclusion list with a reason |
| Tool schemas | Every `input_schema` is valid JSON Schema; names are unique and match the pattern |
| ERP tools | One happy path and one error path per tool against the test database |
| Loop | With a scripted `FakeProvider`: plain answer; tool call then answer; several tool calls; approval then continue; denial then adapt; cancel mid-run; step limit; resume after `interrupted`; orphan `tool_use` repair |
| Permissions | Table-driven test of mode, policy, grant and taint combinations |
| Context | Part order is stable; compaction never splits a tool pair |
| Providers | Request and response translation for each adapter against recorded fixtures |
| MCP | Naming, schema passthrough, result conversion; hub against an in-process fake session |
| Skills | Parser, import validation (including path traversal), registry override |
| Memory | Scope visibility, prompt selection limits, keyword ranking, secret refusal |
| API | Owner isolation, staff-only writes, secrets never returned, `409` on a second active run |
| Frontend | `runReducer` event sequences; approval prompt interaction |

---

## 18. Delivery milestones

Each milestone is usable and testable on its own.

| # | Milestone | Contents |
|---|---|---|
| M0 | Service layer | PLAN.md phases 0 to 3. Prerequisite for M2 |
| M1 | Skeleton and connections | App, models, migrations, crypto, connections API and UI, both adapters, "Test connection" |
| M2 | Harness with ERP tools | Runtime, events, read tools, then write tools, permissions and approvals, chat page |
| M3 | Web tools | Search backends, fetch, taint rule |
| M4 | Memory | Model, store, tools, prompt selection, Memory tab |
| M5 | Skills | Parser, registry, built-in skills, import and export, Skills tab |
| M6 | MCP | Hub, adapter, servers API and tab |
| M7 | Hardening | Compaction, resume, audit views, packaging check, documentation in `docs/code/` |

---

## 19. Decisions taken in this draft

These were open questions. Each was decided so the work can start; any of them can be changed
before the milestone that implements it.

| Decision | Choice | Reason |
|---|---|---|
| Framework | LangChain for the model layer only (`langchain-core`, `langchain-openai`); own loop, no LangGraph | Owner decision of 2026-11-11. The loop must persist every step and pause for approvals, which the module's own loop does directly |
| Transport | Background thread plus polled event log | No launcher or server change; survives reloads (section 3.2) |
| Scope of configuration | Connections, MCP servers, skills and tool policy are workspace-wide and staff-managed; conversations and memory are per user | Usual for a small ERP; avoids each user re-entering keys |
| Default permission mode | `auto`: creates and updates run, deletes and reverts ask | Lets the agent finish tasks while keeping irreversible actions under the user's hand |
| Skill storage | Database for stored skills, package files for built-in ones | Backups already centre on `db.sqlite3`; no extra folder beside the exe |
| Skill scripts | Not executed | No sandbox in version 1 |
| Memory search | Keyword scoring | Enough for hundreds of items; no embedding dependency |
| Encryption key | Module's own `AGENT_ENCRYPTION_KEY`, generated into `.env` | No dependency on the OCR feature's key or on the launcher |
| Tool granularity | One tool per operation, 49 ERP tools | Clear schemas and audit entries; a contract test keeps coverage complete |
| Field names for the model | Correct spelling in tool schemas, mapped to wire names in one adapter file | The model should not learn `manfacturer` |
