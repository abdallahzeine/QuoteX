import { useEffect, useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { AssistantRuntimeProvider } from "@assistant-ui/react";
import { agentApi, type Connection, type Providers } from "../api";
import { useConversationAction } from "../state/useConversationAction";
import { useConversationDiscovery } from "../state/useConversationDiscovery";
import { useConversationHistory } from "../state/useConversationHistory";
import { useCanonicalRun } from "../state/useCanonicalRun";
import { useRunStream } from "../state/useRunStream";
import { toThreadEntries } from "../state/assistantMessages";
import { useAgentRuntime } from "../state/useAgentRuntime";
import ConversationList from "../components/ConversationList";
import AgentThread from "../components/AgentThread";
import ComposerDrafts from "../components/ComposerDrafts";
import { threadModel } from "../state/threadModel";
import ConversationManagement from "../components/ConversationManagement";
import { AgentChatContext } from "../components/agentChatContext";
import { AgentThreadContext } from "../components/agentThreadContext";
import { ChatPortalContext } from "../components/chatPortal";
import { Alert, AlertDescription } from "../components/ui/alert";
import { Button } from "../components/ui/button";
import { parseApiError } from "../../../shared/apiError";
import "../agent.css";
import "../agentChat.css";
export default function AgentChatPage() {
  const {
      id
    } = useParams(),
    navigate = useNavigate(),
    selected = id ? Number(id) : null;
  const [providers, setProviders] = useState<Providers | null>(null),
    [connections, setConnections] = useState<Connection[]>([]);
  const [reload, setReload] = useState(0);
  // The themed root, which popovers portal into.
  const [themeRoot, setThemeRoot] = useState<HTMLElement | null>(null);
  const {
    conversation,
    setConversation,
    messages,
    setMessages,
    run,
    setRun,
    error,
    setError,
    loading,
    setLoading,
    epoch
  } = useConversationHistory(selected, reload);
  const discovery = useConversationDiscovery(selected, reload, setLoading, setError);
  const {
    conversations,
    setConversations,
    archived
  } = discovery;
  const {
    busy,
    act
  } = useConversationAction(epoch, setError);
  const stream = useRunStream(run?.id ?? null);
  const status = run?.status;
  const active = ["queued", "running", "awaiting_approval"].includes(status ?? "");
  useEffect(() => {
    let stale = false;
    Promise.all([agentApi.getProviders(), agentApi.listConnections()]).then(([p, c]) => {
      if (stale) return;
      setProviders(p);
      setConnections(c);
      // Reuse catalogues; enrich older llama.cpp caches once for thinking controls.
      for (const connection of c.filter(x => p.can_manage && x.enabled && (
        !x.models_cache.length || x.models_cache.some(m => m.details?.owned_by === "llamacpp"
          && m.details.llamacpp?.thinking_controls_version !== 1)
      ))) {
        agentApi.refreshModels(connection.id).then(models => {
          if (!stale) setConnections(rows => rows.map(r => r.id === connection.id ? {
            ...r,
            models_cache: models
          } : r));
        }).catch(() => {});
      }
    }).catch(e => {
      if (!stale) setError(parseApiError(e).message);
    });
    return () => {
      stale = true;
    };
  }, [reload, setError]);
  const mutateRun = useCanonicalRun({
    selected,
    run,
    stream: stream.state,
    messages,
    epoch,
    setMessages,
    setRun,
    setError
  });
  async function patchConversation(target: number, x: Record<string, unknown>) {
    const current = epoch.current;
    return act(async () => {
      const c = await agentApi.updateConversation(target, x);
      if (target === selected) {
        if (current !== epoch.current) return;
        setConversation(prev => ({
          ...prev,
          ...c
        }));
      }
      setConversations(rows => rows.map(r => r.id === target ? c : r).filter(r => r.archived === archived));
    });
  }
  async function patch(x: Record<string, unknown>) {
    if (!selected) return;
    return patchConversation(selected, x);
  }
  const model = useMemo(() => threadModel(messages, stream.state, run), [messages, stream.state, run]);
  const {
    display,
    audit,
    usage
  } = model;
  const entries = useMemo(() => toThreadEntries(display, audit), [display, audit]);
  const chosen = connections.find(c => c.id === conversation?.connection);
  const runtime = useAgentRuntime({
    entries,
    active,
    runStatus: status,
    loading,
    disabled: !conversation || busy,
    sendBlocked: active || !chosen?.enabled,
    onSend: async text => {
      if (!selected || !text.trim() || active || !chosen?.enabled) return false;
      const cid = selected;
      return act(async () => {
        await mutateRun(() => agentApi.sendMessage(cid, text.trim()));
      });
    },
    onCancel: () => void act(async () => {
      if (run && !run.cancel_requested) await mutateRun(() => agentApi.cancelRun(run.id));
    }),
    rail: {
      conversations,
      selected,
      archived,
      onSwitch: target => {
        if (!busy) navigate(`/agent/c/${target}/`);
      },
      onCreate: () => void act(async () => {
        const c = await agentApi.createConversation({});
        setConversations(rows => [c, ...rows]);
        navigate(`/agent/c/${c.id}/`);
        setReload(x => x + 1);
      }),
      onArchive: (target, value) => void patchConversation(target, {
        archived: value
      })
    }
  });
  const decideable = useMemo(() => new Set<number>(status === "awaiting_approval" ? run?.pending_approvals?.map(p => p.id) : []), [status, run]);
  const threadValue = {
    calls: audit,
    pendingIds: decideable,
    busy,
    onDecide: (target: number, decision: "approve" | "deny", remember: boolean, reason: string) => void act(async () => {
      if (run) await mutateRun(() => agentApi.decideApprovals(run.id, [{
        tool_call_id: target,
        decision,
        remember,
        reason
      }]));
    })
  };
  const chatValue = {
    conversation,
    connections,
    active,
    run,
    loadFailed: !!error,
    patch,
    busy
  };
  return <div ref={setThemeRoot} className="agent-chat-theme">
    <ChatPortalContext.Provider value={themeRoot}>
    <div className="bg-background text-foreground grid min-w-0 grid-cols-1 overflow-hidden rounded-xl border md:h-[calc(100dvh-114px)] md:min-h-[560px] md:grid-cols-[240px_minmax(0,1fr)]">
      <AssistantRuntimeProvider runtime={runtime}>
        <ComposerDrafts selected={selected} />
        <AgentThreadContext.Provider value={threadValue}>
          <AgentChatContext.Provider value={chatValue}>
            <ConversationList discovery={discovery} selected={selected} busy={busy} loading={loading} />
            <section className="flex min-h-0 min-w-0 flex-col">
              <header className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b px-4 py-3 md:px-6">
                <div className="min-w-0">
                  <h2 className="truncate text-base font-semibold">{conversation?.title || "New conversation"}</h2>
                  <p aria-label="Conversation token usage" className="text-muted-foreground text-xs">
                    {usage.input} input / {usage.output} output tokens
                  </p>
                </div>
                {conversation && <ConversationManagement key={conversation.id} {...{
                conversation,
                busy,
                active,
                error
              }} onPatch={patch} onDelete={() => act(async () => {
                if (selected) {
                  await agentApi.deleteConversation(selected);
                  navigate("/agent/");
                  setReload(x => x + 1);
                }
              })} />}
              </header>
              <div className="flex shrink-0 flex-col gap-2 px-4 pt-3 empty:hidden md:px-6">
                {error && <Alert variant="destructive">
                    <AlertDescription className="text-destructive flex flex-wrap items-center justify-between gap-2">
                      {error}
                      <Button size="sm" variant="outline" onClick={() => setReload(x => x + 1)}>
                        Retry
                      </Button>
                    </AlertDescription>
                  </Alert>}
                {stream.error && <Alert variant="destructive">
                    <AlertDescription className="text-destructive flex flex-wrap items-center justify-between gap-2">
                      {stream.error}
                      <Button size="sm" variant="outline" onClick={stream.retry}>
                        Retry updates
                      </Button>
                    </AlertDescription>
                  </Alert>}
                {providers && connections.length === 0 && <Alert role="status">
                    <AlertDescription>
                      {providers.can_manage ? <Link className="underline underline-offset-2" to="/agent/settings/">Add a connection in settings</Link> : "Ask an administrator to add an agent connection."}
                    </AlertDescription>
                  </Alert>}
                {conversation && !chosen?.enabled && <Alert role="status">
                    <AlertDescription>
                      {conversation.connection ? "The connection is unavailable or disabled. Choose a model from an enabled connection before sending." : "The connection was removed. Choose a model from an enabled connection before sending."}
                    </AlertDescription>
                  </Alert>}
                {run?.error && <Alert variant="destructive">
                    <AlertDescription className="text-destructive">{run.error}</AlertDescription>
                  </Alert>}
                {["failed", "interrupted"].includes(status ?? "") && <div>
                    <Button variant="outline" disabled={busy} onClick={() => void act(async () => {
                    if (run) {
                      await mutateRun(() => agentApi.resumeRun(run.id));
                      stream.retry();
                    }
                  })}>
                      Resume
                    </Button>
                  </div>}
              </div>
              <div className="h-[40rem] min-h-0 md:h-auto md:flex-1">
                <AgentThread />
              </div>
            </section>
          </AgentChatContext.Provider>
        </AgentThreadContext.Provider>
      </AssistantRuntimeProvider>
    </div>
    </ChatPortalContext.Provider>
  </div>;
}
