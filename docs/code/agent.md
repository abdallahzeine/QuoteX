# AI agent module

Source reference, 2026-11-11. The November 11 SPEC amendments apply: the shipped model layer uses LangChain Core/OpenAI and one `openai_compatible` provider. The module owns its loop, persistence, approvals and recovery; it does not use an agent executor or LangGraph. `docs/ai-agent/PLAN.md` describes the completed backend extraction, not this module's delivery phases.

## Boundaries and integration

`agent/` is a Django app, registered in `INSTALLED_APPS` with `agent.api.urls` included under `/api/agent/` before the SPA fallback. The client lives under `frontend/src/features/agent/`. Its index exports `agentRoutes` and `agentNavItem`, mounted inside the authenticated AppLayout at `/agent/`, `/agent/c/:id/` and `/agent/settings/`. The legacy AI Settings navigation remains available. Backend operations cross only `agent/tools/erp/`, through `backend.services` and `backend.payloads`; agent code never imports backend models/views/forms. MCP SDK and asyncio imports remain in `agent/mcp/`. ERP tools execute as the conversation owner.

`agent.__version__` is 0.1.0; `REQUIRES_SERVICE_API` is 1. App startup checks the backend service API version and installs secret redaction; it performs no database recovery in `AppConfig.ready`. The first agent API request invokes idempotent process-local startup recovery. The executor uses a bounded thread pool, with fresh/closed Django connections per job. `RUN_INLINE` exists for tests.

Models and migrations are under `agent/models/` and `agent/migrations/`. Connections, settings, skills, memory and MCP configuration are persisted alongside conversations, canonical messages, runs, audit tool calls and versioned run events. A conditional unique constraint permits one active run per conversation. Provider-facing types in `agent/llm/types.py` have no Django dependency.

## Configuration and security

Only `agent/conf.py` reads Django's optional `AGENT` dict; unknown keys fail clearly and nested defaults merge one level. Current defaults include limits of 40 model steps, 900 active seconds, 20,000 tool-result characters, two concurrent runs and 120 seconds per model request. Connection parameters supply `context_window` and `max_output_tokens`, defaulting to 32,000 and 4,096. Compaction threshold is 0.75. Normal retryable model calls use 2/6-second backoff; summary calls never retry automatically. Delta events coalesce at 100 ms or 200 characters; final-run events can be pruned after seven days.

Other settings cover web size/time/redirect limits, MCP timeout/idle/tool-description bounds, skill bundle/index bounds, memory prompt limits and the dotted `MEMORY_STORE` class (default `agent.memory.store.KeywordMemoryStore`). Workspace `AgentSettings` provides custom instructions, limits, permission mode, search configuration and disabled built-in skills. Inspect `agent/conf.py` for the complete defaults.

Session authentication and CSRF use QuoteX's existing mechanisms. Conversation/run/tool-call and personal-memory access is owner scoped. Configuration, MCP, skills and workspace memory writes require staff. Secrets are encrypted with Fernet using `AGENT_ENCRYPTION_KEY` or `AGENT['ENCRYPTION_KEY']`; first use can generate and append the key to `AGENT['ENV_FILE']` or `BASE_DIR/.env`. Preserve this key during upgrades/backups. There is no `SECRET_KEY` fallback. Secret serializer fields are write-only; unreadable ciphertext requests re-entry. All module logging uses `agent` and its redaction filter.

External web/MCP content taints a run, causing destructive actions to require approval under the taint policy. Compaction does not reset taint. Connection URLs pass the connection policy; fetched web addresses are public-address pinned. Staff may configure local MCP endpoints/processes. Stdio commands run without a shell; packaged `sys.executable` must never launch an MCP Python server.

## Runtime, compaction and recovery

`runtime/loop.py` conditionally claims queued/approval-ready runs and delegates to context, model step, dispatcher and limits. Pending tool results are resolved before checking budgets or calling the model. Context assembles stable system instructions, ERP primer, custom instructions, skill index and memory, followed by volatile time/user information. Tools are canonical catalogue specs. Tool calls and results remain canonical blocks with provider IDs and actual message sequence numbers.

`needs_compaction` compares the context estimate strictly greater than threshold times the connection window; explicit zero is valid. The estimate uses the latest unsummarized assistant's reported input usage plus one token per four newly added characters; without reported usage it estimates the remaining content and summary. Compaction runs before normal calls and once when `context_too_long` triggers a rebuilt request retry.

`safe_boundary` retains at least the final four rows. It tracks parallel tool IDs through all result batches, rolling the candidate cutoff before any crossing exchange. Completed exchanges may reuse provider IDs. Orphan, duplicate, mismatched, wrong-role and malformed blocks fail conservatively with no boundary; interleaved text before pending results also fails. An unfinished exchange cannot be summarized. The cutoff uses actual `seq`, not row count.

`compact` sends exactly one tools-empty provider stream with the shared safety rules and `SUMMARY_INSTRUCTIONS`, the conversation model (or connection default), the previous summary once and only the newly covered prefix. Summary instructions require source attribution and prohibit promoting external claims into user decisions or authorization. Original canonical blocks are preserved in that request. It requires Completed with assistant-role, nonempty plain text and END stop; refused, truncated, tool-bearing or incomplete streams raise ProviderError. Deltas remain private. Persisted cancellation is checked before the call, at each stream event and inside the commit; RunCancelled propagates and the stream closes on success, failure or cancellation. A blocked provider iterator cannot be interrupted until it yields/errors or its configured timeout expires. The loop rechecks persisted cancellation and step/time budgets after summary generation and before starting a normal call, forced summary or context-overflow retry; an exhausted budget preserves any completed summary and usage but fails the run without starting another request.

The short `_compaction_commit.py` transaction locks/reloads the run and conversation, checks cancellation and compares the summary, old boundary, unsummarized row snapshot and run status with the pre-call state. Stale state fails without overwriting it. It writes summary/boundary, accumulated usage and `context.compacted` atomically, with the existing SQLite locked-operation retry policy. Network I/O is outside that retry; the provider call is never replayed. Summary generation adds no chat message or normal step and changes no original message or taint field. Failed summaries leave history, summary, usage and compaction events unchanged. Request windows subsequently expose the summary plus the untouched tail, merging an initial user tail into the synthetic summary user message.

Startup recovery marks queued/running work interrupted; resume or a new message repairs open tool exchanges. A write already running when its worker disappeared becomes a failed audit result with `outcome unknown` and instructions to verify before retrying. It is never executed again merely by recovery. The existing summary survives recovery/resume. Resume accepts only the latest failed/interrupted run, repairs gaps, clears cancellation/error and resets step/active-time budgets while retaining accumulated usage and taint. A cancelled run is continued by sending a new message, which also repairs gaps. Approval waiting time and process downtime do not consume active-time budget.

## HTTP API and events

All paths below are relative to `/api/agent/`; see `agent/api/urls.py` and serializers for exact fields. `providers/`, `connections/` and connection detail/test/model-refresh routes manage model endpoints. `settings/`, `tools/` and `tools/policy/` expose configuration/catalogue/policy. `conversations/`, detail and `conversations/<id>/messages/` manage chat; message POST starts a run (202), refusing a second active run (409). `runs/<id>/` exposes status; POST to `approvals/`, `cancel/` and `resume/` controls it. `tool-calls/` supplies audit records. MCP server list/detail/test, skill list/detail/import/export/builtin, and memory list/detail routes complete the module. Secrets never appear in returned configuration.

`runs/<id>/events/?after=<seq>` polls ordered RunEvents (up to 500). Every payload includes `v: 1`. Event types are `run.status` (status), `run.error` (message/retryable), `message.start` (seq/role), `text.delta` (text), `message.end` (seq/usage), `tool.start`, `tool.approval_required`, `tool.end`, and `context.compacted` (upto_seq). Tool event IDs are audit row IDs, not provider tool IDs. A message.start lacking message.end is uncommitted streamed text; a retry restarts that seq. Compaction emits no message or delta events. Read-only Run and ToolCall Django admin detail views permit inspection and reject add/change/delete, including forged POSTs. Audit data includes arguments, decisions, results/errors and record references.

## Frontend

The feature uses the shared Axios session/CSRF client, shared error formatter, FormField, Panel, ConfirmDialog and toast components. The global user/auth contract is unchanged. Providers GET adds boolean `can_manage` from `request.user.is_staff`; conversation detail GET adds `latest_run` (or null), ordered by created_at then id within the owner's conversation. Other conversation responses retain their existing shape.

Chat provides searchable, paginated active/archived conversations, creation, rename, archive/unarchive and confirmed deletion. It loads all canonical message pages, displays only text content as conversation prose, renders assistant GFM with raw HTML disabled, and presents inert expandable tool arguments/results/errors/reference links. Approvals support optional denial reasons and per-conversation grants. The composer persists connection/model/permission/memory changes, guards active and duplicate sends, keeps failed drafts, and exposes Stop and failed/interrupted Resume. Token counts deduplicate canonical assistant sequences and do not add run totals or cache counters twice.

`runReducer` consumes ordered v1 event payloads using event cursors, canonical assistant sequence numbers and audit row IDs. Repeated batches are idempotent; message retries replace abandoned partials. `useRunStream` polls queued/running runs at 400 ms and approval waits at 1500 ms, drains terminal envelopes with more pages, aborts on switch/unmount, and provides bounded transport backoff plus manual retry without overlapping event requests. Detail reload discovers the latest run without browser storage. Canonical history/run refreshes obtain full audit results after live events.

Chat is composed from `ConversationList`, `ConversationManagement`, `MessageThread` and `Composer`. `useConversationDiscovery` owns list routing/filtering; `useConversationHistory` owns paginated bootstrap and conversation epochs; `useConversationAction` serializes actions. `useCanonicalRun` reconciles one coalesced read at a time on message/tool boundaries and status changes, invalidates reads around mutations, and re-reads the active assistant prefix so changed audit rows retain full results. Text deltas do not trigger canonical reads. `threadModel` merges canonical/live messages, audit rows and usage.

Settings domains own their resources and forms: `ConnectionsTab`/`ConnectionForm`, `ToolPolicyTable`/`WorkspaceForm`, `McpServersTab`/`McpServerForm`, `SkillsTab`/`SkillEditor`, and `MemoryTable`/`MemoryForm`/`MemoryFilters`. `useSettingsDomain` supplies local mutation/confirmation/error lifecycle; there is no global editor-kind switch or refresh-all mutation. Memory changes reload only the filtered memory list. The settings page owns capability discovery and tab composition.

Settings provides five tabs: Connections, Tools and permissions, MCP servers, Skills, Memory. Workspace mutations use `can_manage`; nonstaff can manage their own memory and read workspace memory. Connection presets, parameters, default/enabled state, tests and model refresh use the real contracts. Blank edit credentials remain omitted. Tools expose risk, availability and policy; workspace configuration includes instructions, search, limits and memory write mode. MCP supports stdio/streamable_http, arguments, encrypted env/headers, approval and disabled tools, distinguishing partial discovery warnings from failed tests. Skills support built-in enablement, stored CRUD, body/name/description editing, preserved editable reference files, multipart import and ZIP export. Memory supports scoped search/filter/pagination, CRUD, pin/enabled controls and confirmed own-memory clearing.

Only react-markdown and remark-gfm were added as runtime dependencies. Visual styles stay inside the feature (`agent.css`) and inherit the QuoteX shell and warm surfaces. Brand colour comes from `var(--color-primary)` and the shared `components/ui/classes.ts` field and button classes, never from literals, so the agent screens always match the colour the rest of the app renders. A pending approval scrolls itself into view when it mounts. Below 768 px the conversation list collapses behind a "Conversations" toggle while a conversation is selected, and the page is the only scroll container. Row actions show short visible text ("Edit", "Delete"); the entity name is in `aria-label`. Deterministic frontend tests and intercepted-fixture browser captures validate this implementation; they do not establish live model or frozen executable acceptance. Independent code review and visual review are complete; their fixes are covered by `reviewFixes.test.tsx` and `visualFixes.test.tsx`.

## Packaging check only

The current owner-edited `QuoteX.spec` collects backend/Django and existing LangChain/OpenAI/httpx dependencies, but does not explicitly collect `agent`, MCP, ddgs or their newly required families. `build_exe.ps1` checks only its existing build dependencies; its missing-dependency hint is not a full runtime requirements check. Neither file nor `docs/packaging.md` was changed for Phase 8. No executable was built or launched; frozen behavior remains unverified.

The following integration block belongs before `Analysis` in the spec. These are proposed exact additions for the packaging owner, not applied changes. The current imports already provide the three collect helpers; add `copy_metadata`. Keep the existing heavy-package collection too.

```python
from PyInstaller.utils.hooks import copy_metadata

hiddenimports += collect_submodules('agent',
    filter=lambda name: not name.startswith('agent.tests'))
datas += collect_data_files('agent', includes=['skills/builtin/**/*'])

for pkg in (
    'mcp', 'mcp_types', 'httpx2', 'httpcore2', 'truststore',
    'jsonschema', 'jsonschema_specifications', 'referencing', 'rpds',
    'ddgs', 'primp', 'lxml', 'yaml', 'anyio', 'sniffio',
    'starlette', 'sse_starlette', 'uvicorn', 'jwt', 'multipart',
    'opentelemetry', 'typing_inspection',
):
    hiddenimports += collect_submodules(pkg)
    datas += collect_data_files(pkg)
    binaries += collect_dynamic_libs(pkg)

for distribution in ('mcp', 'mcp-types', 'httpx2', 'httpcore2',
                     'ddgs', 'primp', 'langchain-core', 'langchain-openai'):
    datas += copy_metadata(distribution, recursive=True)

hiddenimports += ['win32api', 'win32con', 'win32event', 'win32process',
                  'win32job', 'win32pipe', 'win32file', 'pywintypes', 'pythoncom']
```

`collect_submodules('agent')` includes migrations, lazy ERP modules, provider/search registries and the default memory class. Third-party classes selected by dotted configuration need their own hidden imports/data; bundling agent cannot discover arbitrary installed plugins. The built-in SKILL.md files currently live under `catalogue-maintenance/` and `quote-to-cash/`; their paths must survive `importlib.resources` lookup under `agent/skills/builtin/`.

Installed requirements were inspected: MCP 2.3.0 directly uses `mcp_types`, `httpx2`, Windows pywin32 and anyio; `httpx2` needs `httpcore2` and `truststore`, separately from existing httpx/httpcore. ddgs lazily loads its implementation and discovers engine classes dynamically; collect all engines. `primp`/lxml and rpds contain native extensions; their extension modules and dependent DLLs must reach the bundle. PyInstaller's pywin32 hooks must include pywintypes/pythoncom DLLs. JSON Schema specification data and recursive distribution metadata matter as well. Optional HTTP extras (h2/socks/compression) and any future provider/search/memory plugins require additional installed packages/hooks if configured. External stdio MCP server executables are not bundled by collecting the client SDK; deployment must provide their configured command.

The `_safe_collect` wrapper hides collection errors and `collect_submodules` may warn and skip unavailable optional modules. Review build warnings and archive contents for migrations, skills, engine modules and native DLLs. A future frozen smoke test must verify agent connection test, skill loading and MCP transport/process cleanup before claiming packaging acceptance. Helper usage follows the [PyInstaller hook documentation](https://pyinstaller.org/en/stable/hooks.html).

## Upgrade, removal and testing

For the currently implemented backend, back up the database and encryption key, replace the module, apply agent migrations through the application's normal deployment path, and package with the additions above. Upgrade the frontend feature together with the backend and rebuild the frontend. The service API check must match. No production migrations were run for Phase 8. To remove the module, remove its app/URL and packaging/dependency integrations, plus frontend mounts once implemented; leave agent tables for retention, or migrate agent to zero before removing its code. Preserve shared backend services and dependencies used elsewhere.

Use `.venv/Scripts/python.exe`. Deterministic test commands must keep all three live keys present but empty, because deleting environment keys lets dotenv load real credentials:

```powershell
& 'C:\Program Files\Git\bin\bash.exe' -lc 'BASE_URL= API_KEY= MODEL_ID= .venv/Scripts/python.exe manage.py test agent --noinput'
& 'C:\Program Files\Git\bin\bash.exe' -lc 'BASE_URL= API_KEY= MODEL_ID= .venv/Scripts/python.exe manage.py test backend --noinput'
```

Compaction tests are `test_compaction`, `test_compaction_boundaries`, `test_compaction_integration`, `test_compaction_audit` and the opt-in `test_compaction_live`. They cover thresholds, retention, parallel/malformed exchanges, atomic failure, cancellation closure, automatic/forced loop calls, unknown-write recovery/resume and read-only admin HTTP details. Full agent tests also enforce import/service contracts and exercise the existing runtime, tools, policies, web, skills, memory, MCP and API. Run Django check, makemigrations --check --dry-run and git diff --check as deployment checks. Live tests are explicitly gated by BASE_URL/API_KEY/MODEL_ID; run `agent.tests.test_compaction_live` separately only when authorized. It makes one summary request and one final-answer request and checks record-ID preservation; it does not establish frozen packaging or all-provider correctness.
