import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { agentApi, type Connection, type Providers } from "../api";
import { useConversationAction } from "../state/useConversationAction";
import { useConversationDiscovery } from "../state/useConversationDiscovery";
import { useConversationHistory } from "../state/useConversationHistory";
import { useCanonicalRun } from "../state/useCanonicalRun";
import { useRunStream } from "../state/useRunStream";
import ConversationList from "../components/ConversationList";
import Composer from "../components/Composer";
import MessageThread from "../components/MessageThread";
import { threadModel } from "../state/threadModel";
import ConversationManagement from "../components/ConversationManagement";
import { parseApiError } from "../../../shared/apiError";
import "../agent.css";
export default function AgentChatPage() {
  const {
      id
    } = useParams(),
    navigate = useNavigate(),
    selected = id ? Number(id) : null;
  const [providers, setProviders] = useState<Providers | null>(null),
    [connections, setConnections] = useState<Connection[]>([]);
  const [reload, setReload] = useState(0);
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
    setConversations,
    archived
  } = discovery;
  const [drafts, setDrafts] = useState<Record<number, string>>({});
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
      if (!stale) {
        setProviders(p);
        setConnections(c);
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
  async function patch(x: Record<string, unknown>) {
    if (!selected) return;
    const current = epoch.current;
    return act(async () => {
      const c = await agentApi.updateConversation(selected, x);
      if (current !== epoch.current) return;
      setConversation(prev => ({
        ...prev,
        ...c
      }));
      setConversations(rows => rows.map(r => r.id === selected ? c : r).filter(r => r.archived === archived));
    });
  }
  const draft = selected ? drafts[selected] ?? "" : "";
  const {
    display,
    audit,
    usage
  } = threadModel(messages, stream.state, run);
  const chosen = connections.find(c => c.id === conversation?.connection);
  return <div className="agent-root agent-chat">
      <ConversationList discovery={discovery} selected={selected} busy={busy} loading={loading} onCreate={() => void act(async () => {
      const c = await agentApi.createConversation({});
      setConversations(rows => [c, ...rows]);
      navigate(`/agent/c/${c.id}/`);
      setReload(x => x + 1);
    })} />
      <section className="agent-conversation">
        <header className="agent-thread-header">
          <div>
            <h2>{conversation?.title || "New conversation"}</h2>
            <p aria-label="Conversation token usage" className="agent-muted">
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
        {error && <div className="agent-error" role="alert">
            {error}
            <button className="btn btn-sm" onClick={() => setReload(x => x + 1)}>
              Retry
            </button>
          </div>}
        {stream.error && <div className="agent-error" role="alert">
            {stream.error}
            <button className="btn btn-sm" onClick={stream.retry}>
              Retry updates
            </button>
          </div>}
        {loading && <p role="status" className="agent-loading">
            Loading conversation...
          </p>}
        {providers && connections.length === 0 && <p className="agent-notice">
            {providers.can_manage ? <Link to="/agent/settings/">Add a connection in settings</Link> : "Ask an administrator to add an agent connection."}
          </p>}
        {conversation && !chosen?.enabled && <p className="agent-notice" role="status">
            {conversation.connection ? "The connection is unavailable or disabled. Choose an enabled connection before sending." : "The connection was removed. Choose an enabled connection before sending."}
          </p>}
        <MessageThread {...{
        display,
        audit,
        usage,
        loading,
        error,
        busy,
        run
      }} stream={stream.state} onDecide={(id, decision, remember, reason) => void act(async () => {
        if (run) await mutateRun(() => agentApi.decideApprovals(run.id, [{
          tool_call_id: id,
          decision,
          remember,
          reason
        }]));
      })} onResume={() => void act(async () => {
        if (run) {
          await mutateRun(() => agentApi.resumeRun(run.id));
          stream.retry();
        }
      })} />
        <Composer {...{
        conversation,
        connections,
        draft,
        busy,
        active,
        run,
        patch
      }} onDraft={text => {
        if (selected) setDrafts(d => ({
          ...d,
          [selected]: text
        }));
      }} onStop={() => void act(async () => {
        if (run) await mutateRun(() => agentApi.cancelRun(run.id));
      })} onSend={() => {
        if (!selected || !draft.trim() || active || !chosen?.enabled) return;
        const cid = selected,
          text = draft.trim();
        void act(async () => {
          await mutateRun(() => agentApi.sendMessage(cid, text));
          setDrafts(d => ({
            ...d,
            [cid]: ""
          }));
        });
      }} />
      </section>
    </div>;
}
