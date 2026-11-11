import { useCallback, useEffect, useRef, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import {
  agentApi,
  type Conversation,
  type Connection,
  type Providers,
  type Message,
  type Run,
  type ToolCall,
} from "../api";
import { useRunStream } from "../state/useRunStream";
import MarkdownView from "../components/MarkdownView";
import ToolCallCard from "../components/ToolCallCard";
import ApprovalPrompt from "../components/ApprovalPrompt";
import { ConfirmDialog } from "../../../components/ui/ConfirmDialog";
import { parseApiError } from "../../../shared/apiError";
import "../agent.css";
export default function AgentChatPage() {
  const { id } = useParams(),
    navigate = useNavigate(),
    selected = id ? Number(id) : null;
  const [providers, setProviders] = useState<Providers | null>(null),
    [connections, setConnections] = useState<Connection[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]),
    [search, setSearch] = useState(""),
    [archived, setArchived] = useState(false),
    [page, setPage] = useState(1),
    [more, setMore] = useState(false);
  const [conversation, setConversation] = useState<Conversation | null>(null),
    [messages, setMessages] = useState<Message[]>([]),
    [run, setRun] = useState<Run | null>(null);
  const [drafts, setDrafts] = useState<Record<number, string>>({}),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [busy, setBusy] = useState(false),
    [reload, setReload] = useState(0),
    [remove, setRemove] = useState(false),
    [rename, setRename] = useState(false),
    [title, setTitle] = useState("");
  const lock = useRef(false),
    epoch = useRef(0);
  const stream = useRunStream(run?.id ?? null);
  const status = run?.status;
  const active = ["queued", "running", "awaiting_approval"].includes(
    status ?? "",
  );
  useEffect(() => {
    let stale = false;
    Promise.all([agentApi.getProviders(), agentApi.listConnections()])
      .then(([p, c]) => {
        if (!stale) {
          setProviders(p);
          setConnections(c);
        }
      })
      .catch((e) => {
        if (!stale) setError(parseApiError(e).message);
      });
    return () => {
      stale = true;
    };
  }, [reload]);
  useEffect(() => {
    let stale = false;
    agentApi
      .listConversations({ search, archived, page })
      .then((p) => {
        if (stale) return;
        setConversations(p.results);
        setMore(p.has_next);
        if (!selected && p.results.length)
          navigate(`/agent/c/${p.results[0].id}/`, { replace: true });
        if (!selected && !p.results.length) setLoading(false);
      })
      .catch((e) => {
        if (!stale) {
          setLoading(false);
          setError(parseApiError(e).message);
        }
      });
    return () => {
      stale = true;
    };
  }, [search, archived, page, selected, navigate, reload]);
  const history = useCallback(async (cid: number, signal?: AbortSignal) => {
    let after = 0;
    const all: Message[] = [];
    for (;;) {
      const p = await agentApi.listMessages(
        cid,
        { after, limit: 200 },
        { signal },
      );
      all.push(...p.results);
      if (!p.has_more) break;
      if (p.next_seq <= after)
        throw new Error("History cursor did not advance");
      after = p.next_seq;
    }
    return all;
  }, []);
  useEffect(() => {
    const current = ++epoch.current;
    const controller = new AbortController();
    queueMicrotask(() => {
      if (!controller.signal.aborted) {
        setConversation(null);
        setRun(null);
        setMessages([]);
        setError("");
        setRename(false);
        setRemove(false);
        setLoading(!!selected);
      }
    });
    if (!selected) return;
    Promise.all([
      agentApi.getConversation(selected),
      history(selected, controller.signal),
    ])
      .then(([c, m]) => {
        if (!controller.signal.aborted && current === epoch.current) {
          setConversation(c);
          setRun(c.latest_run ?? null);
          setMessages(m);
        }
      })
      .catch((e) => {
        if (!controller.signal.aborted)
          setError(parseApiError(e, "Could not load conversation").message);
      })
      .finally(() => {
        if (!controller.signal.aborted && current === epoch.current)
          setLoading(false);
      });
    return () => {
      controller.abort();
    };
  }, [selected, reload, history]);
  const runId = run?.id;
  // Canonical audit rows contain full results, unlike tool.end events. Refresh serially.
  useEffect(() => {
    if (!selected || !runId || !stream.state.received) return;
    let stale = false;
    const current = epoch.current;
    const controller = new AbortController();
    Promise.all([
      history(selected, controller.signal),
      agentApi.getRun(runId, { signal: controller.signal }),
    ])
      .then(([m, r]) => {
        if (!stale && current === epoch.current) {
          setMessages(m);
          setRun(r);
        }
      })
      .catch((e) => {
        if (!stale)
          setError(
            parseApiError(e, "Could not refresh recorded results").message,
          );
      });
    return () => {
      stale = true;
      controller.abort();
    };
  }, [
    selected,
    runId,
    stream.state.cursor,
    stream.state.status,
    stream.state.received,
    history,
  ]);
  async function act(work: () => Promise<void>) {
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    try {
      await work();
    } catch (e) {
      setError(parseApiError(e, "Could not complete action").message);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  async function patch(x: Record<string, unknown>) {
    if (!selected) return;
    const current = epoch.current;
    await act(async () => {
      const c = await agentApi.updateConversation(selected, x);
      if (current !== epoch.current) return;
      setConversation((prev) => ({ ...prev, ...c }));
      setConversations((rows) =>
        rows
          .map((r) => (r.id === selected ? c : r))
          .filter((r) => r.archived === archived),
      );
      setRename(false);
    });
  }
  const draft = selected ? (drafts[selected] ?? "") : "";
  const canonical = new Set(messages.map((m) => m.seq));
  const display = [
    ...messages.map((m) => ({
      seq: m.seq,
      role: m.role,
      text: m.content
        .filter((b) => b.type === "text")
        .map((b) => b.text ?? "")
        .join(""),
      usage: m.usage,
    })),
    ...stream.state.messages
      .filter((m) => !canonical.has(m.seq))
      .map((m) => ({ ...m, role: "assistant" })),
  ].sort((a, b) => a.seq - b.seq);
  const audit = new Map<number, ToolCall>();
  stream.state.toolCalls.forEach((t) => audit.set(t.id, t));
  messages.forEach((m) => m.tool_calls.forEach((t) => audit.set(t.id, t)));
  run?.pending_approvals?.forEach((t) => audit.set(t.id, t));
  const usage = display
    .filter((m) => m.role === "assistant")
    .reduce(
      (u, m) => ({
        input: u.input + (m.usage?.input_tokens ?? 0),
        output: u.output + (m.usage?.output_tokens ?? 0),
      }),
      { input: 0, output: 0 },
    );
  const chosen = connections.find((c) => c.id === conversation?.connection);
  return (
    <div className="agent-root agent-chat">
      <aside className="agent-rail">
        <div className="agent-heading">
          <h1>Agent</h1>
          <Link to="/agent/settings/">Settings</Link>
        </div>
        <button
          className="btn btn-primary w-full"
          disabled={busy}
          onClick={() =>
            void act(async () => {
              const c = await agentApi.createConversation({});
              setConversations((rows) => [c, ...rows]);
              navigate(`/agent/c/${c.id}/`);
              setReload((x) => x + 1);
            })
          }
        >
          New conversation
        </button>
        <label>
          Search conversations
          <input
            className="input w-full"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value);
              setPage(1);
            }}
          />
        </label>
        <label className="agent-check">
          <input
            type="checkbox"
            checked={archived}
            onChange={(e) => {
              setArchived(e.target.checked);
              setPage(1);
            }}
          />
          Archived conversations
        </label>
        <nav aria-label="Conversations">
          {conversations.map((c) => (
            <Link
              key={c.id}
              className={selected === c.id ? "selected" : ""}
              to={`/agent/c/${c.id}/`}
              onClick={(e) => {
                if (busy) e.preventDefault();
              }}
            >
              {c.title || "Untitled conversation"}
            </Link>
          ))}
        </nav>
        {!conversations.length && !loading && (
          <p className="agent-muted">
            Start a conversation to ask about your workspace.
          </p>
        )}
        <div className="agent-actions">
          <button
            className="btn btn-sm"
            disabled={page === 1}
            onClick={() => setPage((p) => p - 1)}
          >
            Previous
          </button>
          <button
            className="btn btn-sm"
            disabled={!more}
            onClick={() => setPage((p) => p + 1)}
          >
            Next
          </button>
        </div>
      </aside>
      <section className="agent-conversation">
        <header className="agent-thread-header">
          <div>
            <h2>{conversation?.title || "New conversation"}</h2>
            <p aria-label="Conversation token usage" className="agent-muted">
              {usage.input} input / {usage.output} output tokens
            </p>
          </div>
          {conversation && (
            <div className="agent-actions">
              <button
                className="btn btn-sm"
                disabled={busy}
                onClick={() => {
                  setTitle(conversation.title);
                  setRename(true);
                }}
              >
                Rename conversation
              </button>
              <button
                className="btn btn-sm"
                disabled={busy}
                onClick={() => void patch({ archived: !conversation.archived })}
              >
                {conversation.archived ? "Unarchive" : "Archive"} conversation
              </button>
              <button
                className="btn btn-sm"
                disabled={busy || active}
                onClick={() => setRemove(true)}
              >
                Delete conversation
              </button>
            </div>
          )}
        </header>
        {rename && (
          <form
            className="agent-inline"
            onSubmit={(e) => {
              e.preventDefault();
              void patch({ title: title.trim() });
            }}
          >
            <label>
              Conversation title
              <input
                autoFocus
                className="input"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </label>
            <button className="btn" disabled={busy || !title.trim()}>
              Save
            </button>
            <button
              type="button"
              className="btn"
              onClick={() => setRename(false)}
            >
              Cancel
            </button>
          </form>
        )}
        {error && (
          <div className="agent-error" role="alert">
            {error}
            <button
              className="btn btn-sm"
              onClick={() => setReload((x) => x + 1)}
            >
              Retry
            </button>
          </div>
        )}
        {stream.error && (
          <div role="alert">
            {stream.error}
            <button className="btn" onClick={stream.retry}>
              Retry updates
            </button>
          </div>
        )}
        {loading && (
          <p role="status" className="agent-loading">
            Loading conversation...
          </p>
        )}
        {providers && connections.length === 0 && (
          <p className="agent-notice">
            {providers.can_manage ? (
              <Link to="/agent/settings/">Add a connection in settings</Link>
            ) : (
              "Ask an administrator to add an agent connection."
            )}
          </p>
        )}
        {conversation && !chosen?.enabled && (
          <p className="agent-notice" role="status">
            {conversation.connection
              ? "The connection is unavailable or disabled. Choose an enabled connection before sending."
              : "The connection was removed. Choose an enabled connection before sending."}
          </p>
        )}
        <div className="agent-thread" aria-label="Messages">
          {!loading && !display.length && (
            <div className="agent-empty">
              <h3>What would you like to work on?</h3>
              <p>
                Ask about quotes, customers or products. Actions that need your
                approval appear here.
              </p>
            </div>
          )}
          {display
            .filter((m) => m.text)
            .map((m) => (
              <article key={m.seq} className={`agent-message ${m.role}`}>
                <h3>{m.role === "assistant" ? "Agent" : "You"}</h3>
                {m.role === "assistant" ? (
                  <MarkdownView content={m.text} />
                ) : (
                  <p className="whitespace-pre-wrap">{m.text}</p>
                )}
              </article>
            ))}
          {[...audit.values()].map((call) => (
            <div key={call.id}>
              <ToolCallCard call={call} />
              {status === "awaiting_approval" && call.status === "pending_approval" &&
                run?.pending_approvals?.some((p) => p.id === call.id) && (
                  <ApprovalPrompt
                    call={call}
                    busy={busy}
                    onDecide={(decision, remember, reason) =>
                      void act(async () => {
                        if (run)
                          setRun(
                            await agentApi.decideApprovals(run.id, [
                              {
                                tool_call_id: call.id,
                                decision,
                                remember,
                                reason,
                              },
                            ]),
                          );
                      })
                    }
                  />
                )}
            </div>
          ))}
          {run?.error && <p role="alert">{run.error}</p>}
          {stream.state.error && stream.state.error !== run?.error && (
            <p role="alert">{stream.state.error}</p>
          )}
          {["failed", "interrupted"].includes(status ?? "") && (
            <button
              className="btn"
              disabled={busy}
              onClick={() =>
                void act(async () => {
                  if (run) {
                    setRun(await agentApi.resumeRun(run.id));
                    stream.retry();
                  }
                })
              }
            >
              Resume
            </button>
          )}
        </div>
        <form
          className="agent-composer"
          onSubmit={(e) => {
            e.preventDefault();
            if (!selected || !draft.trim() || active || !chosen?.enabled) return;
            const cid = selected,
              text = draft.trim(),
              current = epoch.current;
            void act(async () => {
              const r = await agentApi.sendMessage(cid, text);
              setDrafts((d) => ({ ...d, [cid]: "" }));
              if (current === epoch.current) {
                setRun(r);
                setMessages(await history(cid));
              }
            });
          }}
        >
          <label>
            Message
            <textarea
              className="textarea w-full"
              rows={3}
              value={draft}
              disabled={!conversation || busy}
              onChange={(e) => {
                if (selected)
                  setDrafts((d) => ({ ...d, [selected]: e.target.value }));
              }}
            />
          </label>
          <div className="agent-composer-options">
            <label>
              Connection
              <select
                className="select"
                disabled={busy || active || !conversation}
                value={conversation?.connection ?? ""}
                onChange={(e) => {
                  const c = connections.find(
                    (c) => c.enabled && (e.target.value === "__default"
                      ? c.is_default : c.id === Number(e.target.value)),
                  );
                  if (!c) return;
                  void patch({
                    connection: c.id,
                    model: c.default_model,
                  });
                }}
              >
                <option value="" disabled>
                  {conversation?.connection ? "Connection unavailable" : "Connection removed"}
                </option>
                <option value="__default" disabled={!connections.some(c => c.enabled && c.is_default)}>
                  Workspace default
                </option>
                {connections
                  .filter((c) => c.enabled)
                  .map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
              </select>
            </label>
            <label>
              Model
              <select
                className="select"
                disabled={busy || active || !conversation}
                value={conversation?.model || chosen?.default_model || ""}
                onChange={(e) => void patch({ model: e.target.value })}
              >
                {[
                  ...new Set([
                    conversation?.model || chosen?.default_model || "",
                    ...(chosen?.models_cache ?? []).map((m) => m.id),
                  ]),
                ].map((m) => (
                  <option key={m} value={m}>
                    {m || "Default model"}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Permission mode
              <select
                className="select"
                disabled={busy || active || !conversation}
                value={conversation?.permission_mode ?? "auto"}
                onChange={(e) =>
                  void patch({ permission_mode: e.target.value })
                }
              >
                {["ask", "auto", "full_auto"].map((m) => (
                  <option key={m} value={m}>
                    {m.replaceAll("_", " ")}
                  </option>
                ))}
              </select>
            </label>
            <label className="agent-check">
              <input
                type="checkbox"
                disabled={busy || active || !conversation}
                checked={conversation?.use_memory ?? true}
                onChange={(e) => void patch({ use_memory: e.target.checked })}
              />
              Memory
            </label>
            <div className="agent-actions">
              {active && (
                <button
                  type="button"
                  className="btn"
                  disabled={busy || run?.cancel_requested}
                  onClick={() =>
                    void act(async () => {
                      if (run) setRun(await agentApi.cancelRun(run.id));
                    })
                  }
                >
                  Stop
                </button>
              )}
              <button
                className="btn btn-primary"
                disabled={
                  busy ||
                  active ||
                  !draft.trim() ||
                  !conversation ||
                  !chosen?.enabled
                }
              >
                Send
              </button>
            </div>
          </div>
        </form>
      </section>
      <ConfirmDialog
        open={remove}
        error={remove ? error : null}
        title="Delete conversation?"
        busy={busy}
        onCancel={() => setRemove(false)}
        onConfirm={() =>
          void act(async () => {
            if (selected) {
              await agentApi.deleteConversation(selected);
              setRemove(false);
              navigate("/agent/");
              setReload((x) => x + 1);
            }
          })
        }
      >
        This permanently deletes the conversation and its recorded history.
      </ConfirmDialog>
    </div>
  );
}
