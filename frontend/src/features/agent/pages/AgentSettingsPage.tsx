import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  agentApi as api,
  type Connection,
  type Providers,
  type Settings,
  type Server,
  type Skill,
  type SkillDetail,
  type Memory,
  type Tool,
} from "../api";
import EntityForm, { type Field } from "../components/settings/EntityForm";
import { Panel } from "../../../components/ui/Panel";
import { ConfirmDialog } from "../../../components/ui/ConfirmDialog";
import { useToast } from "../../../components/ui/ToastProvider";
import { parseApiError } from "../../../shared/apiError";
import "../agent.css";
const tabs = [
  "Connections",
  "Tools and permissions",
  "MCP servers",
  "Skills",
  "Memory",
];
type Data = Record<string, unknown>;
type Editor = { kind: string; id?: number; data: Data };
const text = (
  key: string,
  label: string,
  type: Field["type"] = "text",
): Field => ({ key, label, type });
const select = (key: string, label: string, options: string[]): Field => ({
  key,
  label,
  options,
});
export default function AgentSettingsPage() {
  const toast = useToast(),
    lock = useRef(false);
  const [tab, setTab] = useState(0),
    [providers, setProviders] = useState<Providers | null>(null),
    [connections, setConnections] = useState<Connection[]>([]),
    [settings, setSettings] = useState<Settings | null>(null),
    [tools, setTools] = useState<Tool[]>([]),
    [servers, setServers] = useState<Server[]>([]),
    [skills, setSkills] = useState<Skill[]>([]),
    [memory, setMemory] = useState<Memory[]>([]);
  const [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [notice, setNotice] = useState(""),
    [version, setVersion] = useState(0),
    [editor, setEditor] = useState<Editor | null>(null),
    [preset, setPreset] = useState(""),
    [refs, setRefs] = useState<SkillDetail["files"]>([]);
  const [search, setSearch] = useState(""),
    [scope, setScope] = useState(""),
    [kind, setKind] = useState(""),
    [source, setSource] = useState(""),
    [page, setPage] = useState(1),
    [hasNext, setHasNext] = useState(false);
  const [confirm, setConfirm] = useState<{
    title: string;
    work: () => Promise<unknown>;
  } | null>(null);
  const staff = providers?.can_manage === true;
  useEffect(() => {
    let stale = false;
    queueMicrotask(() => {
      if (!stale) {
        setLoading(true);
        setError("");
      }
    });
    Promise.all([
      api.getProviders(),
      api.listConnections(),
      api.getSettings(),
      api.listTools(),
      api.listMcpServers(),
      api.listSkills(),
    ])
      .then(([p, c, s, t, m, k]) => {
        if (!stale) {
          setProviders(p);
          setConnections(c);
          setSettings(s);
          setTools(t);
          setServers(m);
          setSkills(k);
        }
      })
      .catch((e) => {
        if (!stale) setError(parseApiError(e).message);
      })
      .finally(() => {
        if (!stale) setLoading(false);
      });
    return () => {
      stale = true;
    };
  }, [version]);
  useEffect(() => {
    if (tab !== 4) return;
    let stale = false;
    api
      .listMemory({
        ...(search ? { search } : {}),
        ...(scope ? { scope } : {}),
        ...(kind ? { kind } : {}),
        ...(source ? { source } : {}),
        page,
      })
      .then((p) => {
        if (!stale) {
          setMemory(p.results);
          setHasNext(p.has_next);
        }
      })
      .catch((e) => {
        if (!stale) setError(parseApiError(e).message);
      });
    return () => {
      stale = true;
    };
  }, [tab, search, scope, kind, source, page, version]);
  async function act(work: () => Promise<unknown>, refresh = true) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await work();
      if (refresh) setVersion((v) => v + 1);
    } catch (e) {
      setError(parseApiError(e, "Could not save changes").message);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  function edit(kind: string, data: Data = {}, id?: number) {
    setNotice("");
    setPreset("");
    setEditor({ kind, data, id });
  }
  function remove(title: string, work: () => Promise<unknown>) {
    setConfirm({ title, work });
  }
  const connectionFields: Field[] = [
    text("name", "Name"),
    select("provider", "Provider", providers?.kinds ?? []),
    text("base_url", "Base URL"),
    text("default_model", "Default model"),
    {
      ...text("api_key", "API key", "secret"),
      hint: "Leave blank to keep the saved key.",
    },
    text("params", "Provider parameters (JSON)", "json"),
    text("enabled", "Enabled", "check"),
    text("is_default", "Workspace default", "check"),
  ];
  const serverFields: Field[] = [
    text("name", "Name"),
    text("slug", "Slug"),
    select("transport", "Transport", ["stdio", "streamable_http"]),
    text("command", "Command"),
    text("args", "Arguments (one per line)", "lines"),
    text("url", "URL"),
    {
      ...text("env", "Environment (JSON)", "secret"),
      hint: "Leave blank to retain saved environment variables.",
    },
    {
      ...text("headers", "Headers (JSON)", "secret"),
      hint: "Leave blank to retain saved headers.",
    },
    select("approval", "Approval", ["ask", "auto"]),
    text("disabled_tools", "Disabled tools (one per line)", "lines"),
    text("timeout_s", "Timeout (seconds)", "number"),
    text("enabled", "Enabled", "check"),
  ];
  const settingsFields: Field[] = [
    select("default_permission_mode", "Default permission mode", [
      "ask",
      "auto",
      "full_auto",
    ]),
    text("custom_instructions", "Custom instructions", "textarea"),
    select("search_backend", "Search backend", [
      "duckduckgo",
      "brave",
      "searxng",
    ]),
    text("search_base_url", "Search base URL"),
    {
      ...text("search_key", "Search key", "secret"),
      hint: settings?.has_search_key
        ? "A key is saved. Leave blank to retain it."
        : "No saved key.",
    },
    select("memory_write_mode", "Memory write mode", ["auto", "ask", "off"]),
    text("limits", "Limits (JSON)", "json"),
  ];
  const memoryFields: Field[] = [
    {
      ...select("scope", "Scope", staff ? ["user", "workspace"] : ["user"]),
      disabled: Boolean(editor?.id),
      hint: editor?.id
        ? "The scope of an existing memory cannot change."
        : undefined,
    },
    select("kind", "Kind", ["preference", "fact", "instruction"]),
    text("title", "Title"),
    text("content", "Content", "textarea"),
    text("pinned", "Pinned", "check"),
    text("enabled", "Enabled", "check"),
  ];
  async function save(data: Data) {
    if (!editor) return;
    const e = editor;
    await act(async () => {
      if (e.kind === "connection")
        await (e.id
          ? api.updateConnection(e.id, data)
          : api.createConnection(data));
      if (e.kind === "server")
        await (e.id
          ? api.updateMcpServer(e.id, data)
          : api.createMcpServer(data));
      if (e.kind === "settings") await api.updateSettings(data);
      if (e.kind === "skill")
        await (e.id
          ? api.updateSkill(e.id, { ...data, files: refs })
          : api.createSkill({ ...data, files: refs }));
      if (e.kind === "memory") {
        if (e.id) delete data.scope;
        await (e.id ? api.updateMemory(e.id, data) : api.createMemory(data));
      }
      setEditor(null);
      toast.success("Changes saved");
    });
  }
  async function exportSkill(id: number, name: string) {
    await act(async () => {
      const blob = await api.exportSkill(id),
        url = URL.createObjectURL(blob),
        a = document.createElement("a");
      a.href = url;
      a.download = name + ".zip";
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    }, false);
  }
  return (
    <div className="agent-root agent-settings">
      <header className="agent-heading">
        <div>
          <h1>Agent settings</h1>
          <p className="agent-muted">
            Connections, capabilities and workspace knowledge.
          </p>
        </div>
        <Link to="/agent/">Back to chat</Link>
      </header>
      <div className="agent-tabs" role="tablist" aria-label="Agent settings">
        {tabs.map((name, i) => (
          <button
            key={name}
            role="tab"
            disabled={busy}
            id={`agent-tab-${i}`}
            aria-controls="agent-tabpanel"
            aria-selected={tab === i}
            onKeyDown={(e) => {
              if (["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) {
                e.preventDefault();
                const next =
                  e.key === "Home"
                    ? 0
                    : e.key === "End"
                      ? tabs.length - 1
                      : (i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) %
                        tabs.length;
                setTab(next);
                setEditor(null);
                document.getElementById(`agent-tab-${next}`)?.focus();
              }
            }}
            onClick={() => {
              setTab(i);
              setEditor(null);
              setError("");
              setNotice("");
            }}
          >
            {name}
          </button>
        ))}
      </div>
      {loading && (
        <p role="status" className="agent-loading">
          Loading settings...
        </p>
      )}
      {error && (
        <div className="agent-error" role="alert">
          {error}
          <button
            className="btn btn-sm"
            onClick={() => setVersion((v) => v + 1)}
          >
            Retry
          </button>
        </div>
      )}
      {notice && (
        <div className="agent-notice" role="status">
          {notice}
        </div>
      )}
      <section
        id="agent-tabpanel"
        role="tabpanel"
        aria-labelledby={`agent-tab-${tab}`}
      >
        <Panel padded>
          {editor ? (
            <>
              <h2>
                {editor.id ? "Edit" : "Configure"} {editor.kind}
              </h2>
              <EntityForm
                key={`${editor.kind}-${editor.id}-${preset}`}
                initial={editor.data}
                fields={
                  editor.kind === "connection"
                    ? connectionFields
                    : editor.kind === "server"
                      ? serverFields
                      : editor.kind === "settings"
                        ? settingsFields
                        : editor.kind === "memory"
                          ? memoryFields
                          : [
                              text("name", "Name"),
                              text("description", "Description"),
                              text("body", "Body / instructions", "textarea"),
                              text("enabled", "Enabled", "check"),
                            ]
                }
                busy={busy}
                onSave={(data) => void save(data)}
                onCancel={() => setEditor(null)}
                extra={
                  <>
                    {editor.kind === "connection" && (
                      <>
                        <p className="agent-muted">
                          Conversation content and tool results are sent to this provider.
                        </p>
                        <label>
                          Preset
                          <select
                            className="select w-full"
                            value={preset}
                            onChange={(ev) => {
                              const p = providers?.presets.find(
                                (p) => p.name === ev.target.value,
                              );
                              setPreset(ev.target.value);
                              if (p)
                                setEditor((e) =>
                                  e
                                    ? {
                                        ...e,
                                        data: {
                                          ...e.data,
                                          name: p.name,
                                          provider: p.kind,
                                          base_url: p.base_url,
                                          default_model: p.example_model,
                                        },
                                      }
                                    : e,
                                );
                            }}
                          >
                            <option value="">Custom connection</option>
                            {providers?.presets.map((p) => (
                              <option key={p.name}>{p.name}</option>
                            ))}
                          </select>
                        </label>
                        {Boolean(editor.data.has_api_key) && (
                          <p className="agent-muted">
                            Saved key: {String(editor.data.api_key_hint)}
                          </p>
                        )}
                      </>
                    )}
                    {editor.kind === "server" && (
                      <p className="agent-muted">
                        Saved environment:{" "}
                        {Object.entries((editor.data.env_hint ?? {}) as Data)
                          .map(([k, v]) => `${k}: ${v}`)
                          .join(", ") || "none"}
                        . Saved headers:{" "}
                        {Object.entries(
                          (editor.data.headers_hint ?? {}) as Data,
                        )
                          .map(([k, v]) => `${k}: ${v}`)
                          .join(", ") || "none"}
                        .
                      </p>
                    )}
                    {editor.kind === "skill" && (
                      <section>
                        <h3>Reference files</h3>
                        {refs.map((f, i) => (
                          <div key={i} className="agent-reference">
                            <label>
                              File path
                              <input
                                className="input w-full"
                                value={f.path}
                                onChange={(e) =>
                                  setRefs((r) =>
                                    r.map((x, j) =>
                                      j === i
                                        ? { ...x, path: e.target.value }
                                        : x,
                                    ),
                                  )
                                }
                              />
                            </label>
                            <label>
                              {f.path || "File content"}
                              <textarea
                                className="textarea w-full"
                                rows={4}
                                value={f.content}
                                onChange={(e) =>
                                  setRefs((r) =>
                                    r.map((x, j) =>
                                      j === i
                                        ? { ...x, content: e.target.value }
                                        : x,
                                    ),
                                  )
                                }
                              />
                            </label>
                            <button
                              type="button"
                              className="btn btn-sm"
                              onClick={() =>
                                setRefs((r) => r.filter((_, j) => i !== j))
                              }
                            >
                              Remove file {f.path}
                            </button>
                          </div>
                        ))}
                        <button
                          type="button"
                          className="btn"
                          onClick={() =>
                            setRefs((r) => [...r, { path: "", content: "" }])
                          }
                        >
                          Add reference file
                        </button>
                        <p className="agent-muted">
                          Name and description form the skill frontmatter. Body
                          contains its Markdown instructions.
                        </p>
                      </section>
                    )}
                  </>
                }
              />
            </>
          ) : (
            <>
              {tab === 0 && (
                <>
                  <div className="agent-heading">
                    <h2>Connections</h2>
                    {staff && (
                      <button
                        className="btn btn-primary"
                        disabled={busy}
                        onClick={() =>
                          edit("connection", {
                            provider: providers?.kinds[0],
                            params: {},
                            enabled: true,
                            is_default: false,
                          })
                        }
                      >
                        Add connection
                      </button>
                    )}
                  </div>
                  {!connections.length && (
                    <p>
                      No connections yet.{" "}
                      {staff
                        ? "Add a compatible model endpoint."
                        : "Ask an administrator to add one."}
                    </p>
                  )}
                  {connections.map((c) => (
                    <section className="agent-row" key={c.id}>
                      <div>
                        <h3>
                          {c.name}
                          {c.is_default ? " / Default" : ""}
                        </h3>
                        <p>
                          {c.default_model || "Default model"} /{" "}
                          {c.enabled ? "Enabled" : "Disabled"}
                        </p>
                        <p className="agent-muted">{c.base_url}</p>
                        <p className="agent-muted">
                          {c.has_api_key
                            ? "Key saved " + c.api_key_hint
                            : "No API key"}
                          {c.last_check_message
                            ? " / " + c.last_check_message
                            : ""}
                        </p>
                        {c.models_cache.length > 0 && (
                          <p className="agent-muted">
                            Models:{" "}
                            {c.models_cache
                              .map((m) => m.label || m.id)
                              .join(", ")}
                          </p>
                        )}
                      </div>
                      {staff && (
                        <div className="agent-actions">
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() => edit("connection", { ...c }, c.id)}
                          >
                            Edit {c.name}
                          </button>
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() =>
                              void act(async () => {
                                const r = await api.testConnection(c.id);
                                setNotice(
                                  r.message +
                                    (r.supports_tools === false
                                      ? " / Tool calling unavailable"
                                      : ""),
                                );
                              })
                            }
                          >
                            Test connection {c.name}
                          </button>
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() =>
                              void act(async () => {
                                const r = await api.refreshModels(c.id);
                                setConnections((cs) =>
                                  cs.map((x) =>
                                    x.id === c.id
                                      ? { ...x, models_cache: r }
                                      : x,
                                  ),
                                );
                                setNotice(`Refreshed ${r.length} models`);
                              }, false)
                            }
                          >
                            Refresh models
                          </button>
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() =>
                              remove("Delete connection?", () =>
                                api.deleteConnection(c.id),
                              )
                            }
                          >
                            Delete {c.name}
                          </button>
                        </div>
                      )}
                    </section>
                  ))}
                </>
              )}
              {tab === 1 && (
                <>
                  <div className="agent-heading">
                    <h2>Tools and permissions</h2>
                    {staff && (
                      <button
                        className="btn"
                        onClick={() => edit("settings", { ...settings })}
                      >
                        Edit workspace settings
                      </button>
                    )}
                  </div>
                  <p className="agent-muted">
                    Allow runs automatically, request approval, or deny
                    individual tools.
                  </p>
                  {tools.map((t) => (
                    <div className="agent-row" key={t.name}>
                      <div>
                        <h3>{t.name}</h3>
                        <p>{t.description}</p>
                        <p className="agent-muted">
                          {t.source} / {t.risk} /{" "}
                          {t.available
                            ? "Available"
                            : t.reason || "Unavailable"}
                        </p>
                      </div>
                      {staff ? (
                        <label>
                          Policy for {t.name}
                          <select
                            className="select"
                            disabled={busy}
                            value={t.policy ?? ""}
                            onChange={(e) => {
                              const rule = e.target.value;
                              void act(async () => {
                                await api.setToolPolicies([
                                  { tool_name: t.name, rule },
                                ]);
                                setTools(await api.listTools());
                              }, false);
                            }}
                          >
                            <option value="" disabled>Mode default</option>
                            {["allow", "ask", "deny"].map((r) => (
                              <option key={r}>{r}</option>
                            ))}
                          </select>
                        </label>
                      ) : (
                        <p>{t.policy ?? "Mode default"}</p>
                      )}
                    </div>
                  ))}
                  {!tools.length && <p>No tools are available.</p>}
                </>
              )}
              {tab === 2 && (
                <>
                  <div className="agent-heading">
                    <h2>MCP servers</h2>
                    {staff && (
                      <button
                        className="btn btn-primary"
                        onClick={() =>
                          edit("server", {
                            transport: "stdio",
                            approval: "ask",
                            args: [],
                            disabled_tools: [],
                            timeout_s: 30,
                            enabled: true,
                          })
                        }
                      >
                        Add server
                      </button>
                    )}
                  </div>
                  {!servers.length && (
                    <p>
                      Add an MCP server to make its tools available to the
                      agent.
                    </p>
                  )}
                  {servers.map((s) => (
                    <section className="agent-row" key={s.id}>
                      <div>
                        <h3>{s.name}</h3>
                        <p>
                          {s.transport} / {s.status} / {s.tools_cache.length}{" "}
                          tools
                        </p>
                        <p className="agent-muted">
                          {s.last_error || s.url || s.command}
                        </p>
                      </div>
                      {staff && (
                        <div className="agent-actions">
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() => edit("server", { ...s }, s.id)}
                          >
                            Edit {s.name}
                          </button>
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() =>
                              void act(async () => {
                                const r = await api.testMcpServer(s.id);
                                setNotice(
                                  `${r.ok ? `${r.tool_count} tools discovered` : "Server test failed"}${r.error ? " / " + r.error : ""}`,
                                );
                              })
                            }
                          >
                            Test server {s.name}
                          </button>
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() =>
                              remove("Delete MCP server?", () =>
                                api.deleteMcpServer(s.id),
                              )
                            }
                          >
                            Delete {s.name}
                          </button>
                        </div>
                      )}
                    </section>
                  ))}
                </>
              )}
              {tab === 3 && (
                <>
                  <div className="agent-heading">
                    <h2>Skills</h2>
                    {staff && (
                      <div className="agent-actions">
                        <button
                          className="btn btn-primary"
                          disabled={busy}
                          onClick={() => {
                            setRefs([]);
                            edit("skill", { enabled: true, body: "" });
                          }}
                        >
                          Add skill
                        </button>
                        <label className="btn">
                          Import skill file
                          <input
                            className="max-w-48"
                            disabled={busy}
                            type="file"
                            accept=".md,.zip"
                            onChange={(e) => {
                              const f = e.target.files?.[0];
                              if (f)
                                void act(async () => {
                                  await api.importSkill(f);
                                  setNotice("Skill imported");
                                });
                              e.target.value = "";
                            }}
                          />
                        </label>
                      </div>
                    )}
                  </div>
                  {!skills.length && <p>No skills are installed.</p>}
                  {skills.map((s) => (
                    <section
                      className="agent-row"
                      key={`${s.source}-${s.name}`}
                    >
                      <div>
                        <h3>{s.name}</h3>
                        <p>{s.description}</p>
                        <p className="agent-muted">
                          {s.source}
                          {s.overrides_builtin
                            ? " / Overrides built-in"
                            : ""} / {s.files.length} reference files
                        </p>
                      </div>
                      <div className="agent-actions">
                        {staff && (
                          <label className="agent-check">
                            <input
                              type="checkbox"
                              aria-label={`Enabled ${s.name}`}
                              checked={s.enabled}
                              disabled={busy}
                              onChange={(e) => {
                                const enabled = e.target.checked;
                                void act(async () => {
                                  if (s.skill_id)
                                    await api.updateSkill(s.skill_id, {
                                      enabled,
                                    });
                                  else
                                    await api.setBuiltinSkillEnabled(
                                      s.name,
                                      enabled,
                                    );
                                });
                              }}
                            />
                            Enabled
                          </label>
                        )}
                        {s.skill_id && (
                          <>
                            <button
                              className="btn btn-sm"
                              disabled={busy}
                              onClick={() =>
                                void exportSkill(s.skill_id!, s.name)
                              }
                            >
                              Export {s.name}
                            </button>
                            {staff && (
                              <>
                                <button
                                  className="btn btn-sm"
                                  disabled={busy}
                                  onClick={() =>
                                    void act(async () => {
                                      const d = await api.getSkill(s.skill_id!);
                                      setRefs(d.files);
                                      edit("skill", { ...d }, d.id);
                                    }, false)
                                  }
                                >
                                  Edit {s.name}
                                </button>
                                <button
                                  className="btn btn-sm"
                                  disabled={busy}
                                  onClick={() =>
                                    remove("Delete skill?", () =>
                                      api.deleteSkill(s.skill_id!),
                                    )
                                  }
                                >
                                  Delete {s.name}
                                </button>
                              </>
                            )}
                          </>
                        )}
                      </div>
                    </section>
                  ))}
                </>
              )}
              {tab === 4 && (
                <>
                  <div className="agent-heading">
                    <h2>Memory</h2>
                    <div className="agent-actions">
                      <button
                        className="btn btn-primary"
                        disabled={busy}
                        onClick={() =>
                          edit("memory", {
                            scope: "user",
                            kind: "fact",
                            enabled: true,
                            pinned: false,
                          })
                        }
                      >
                        Add memory
                      </button>
                      <button
                        className="btn"
                        disabled={busy}
                        onClick={() =>
                          remove("Clear my memory?", () => api.clearOwnMemory())
                        }
                      >
                        Clear my memory
                      </button>
                    </div>
                  </div>
                  <div className="agent-filters">
                    <label>
                      Search memory
                      <input
                        className="input"
                        value={search}
                        onChange={(e) => {
                          setSearch(e.target.value);
                          setPage(1);
                        }}
                      />
                    </label>
                    {[
                      {
                        name: "Scope",
                        value: scope,
                        set: setScope,
                        values: ["user", "workspace"],
                      },
                      {
                        name: "Kind",
                        value: kind,
                        set: setKind,
                        values: ["preference", "fact", "instruction"],
                      },
                      {
                        name: "Source",
                        value: source,
                        set: setSource,
                        values: ["user", "agent"],
                      },
                    ].map((f) => (
                      <label key={f.name}>
                        {f.name}
                        <select
                          className="select"
                          value={f.value}
                          onChange={(e) => {
                            f.set(e.target.value);
                            setPage(1);
                          }}
                        >
                          <option value="">All</option>
                          {f.values.map((v) => (
                            <option key={v}>{v}</option>
                          ))}
                        </select>
                      </label>
                    ))}
                  </div>
                  {!memory.length && (
                    <p>
                      No matching memory. Add a fact or preference to reuse in
                      conversations.
                    </p>
                  )}
                  {memory.map((m) => (
                    <section className="agent-row" key={m.id}>
                      <div>
                        <h3>{m.title}</h3>
                        <p className="whitespace-pre-wrap">{m.content}</p>
                        <p className="agent-muted">
                          {m.scope} / {m.kind} / {m.source}
                        </p>
                      </div>
                      {(staff || m.scope === "user") && (
                        <div className="agent-actions">
                          <label className="agent-check">
                            <input
                              type="checkbox"
                              checked={m.pinned}
                              disabled={busy}
                              onChange={(e) => {
                                const pinned = e.target.checked;
                                void act(() =>
                                  api.updateMemory(m.id, { pinned }),
                                );
                              }}
                            />
                            Pinned {m.title}
                          </label>
                          <label className="agent-check">
                            <input
                              type="checkbox"
                              checked={m.enabled}
                              disabled={busy}
                              onChange={(e) => {
                                const enabled = e.target.checked;
                                void act(() =>
                                  api.updateMemory(m.id, { enabled }),
                                );
                              }}
                            />
                            Enabled {m.title}
                          </label>
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() => edit("memory", { ...m }, m.id)}
                          >
                            Edit {m.title}
                          </button>
                          <button
                            className="btn btn-sm"
                            disabled={busy}
                            onClick={() =>
                              remove("Delete memory?", () =>
                                api.deleteMemory(m.id),
                              )
                            }
                          >
                            Delete {m.title}
                          </button>
                        </div>
                      )}
                    </section>
                  ))}
                  <div className="agent-actions">
                    <button
                      className="btn"
                      disabled={page === 1}
                      onClick={() => setPage((p) => p - 1)}
                    >
                      Previous
                    </button>
                    <span>Page {page}</span>
                    <button
                      className="btn"
                      disabled={!hasNext}
                      onClick={() => setPage((p) => p + 1)}
                    >
                      Next
                    </button>
                  </div>
                </>
              )}
            </>
          )}
        </Panel>
      </section>
      <ConfirmDialog
        open={!!confirm}
        error={confirm ? error : null}
        title={confirm?.title ?? "Confirm deletion"}
        confirmLabel={confirm?.title.startsWith("Clear") ? "Clear" : "Delete"}
        busy={busy}
        onCancel={() => setConfirm(null)}
        onConfirm={() =>
          void act(async () => {
            await confirm?.work();
            setConfirm(null);
          })
        }
      >
        This action permanently removes the selected data.
      </ConfirmDialog>
    </div>
  );
}
