import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { agentApi, type Providers } from "../api";
import { Panel } from "../../../components/ui/Panel";
import { parseApiError } from "../../../shared/apiError";
import ConnectionsTab from "../components/settings/ConnectionsTab";
import ToolPolicyTable from "../components/settings/ToolPolicyTable";
import McpServersTab from "../components/settings/McpServersTab";
import SkillsTab from "../components/settings/SkillsTab";
import MemoryTable from "../components/settings/MemoryTable";
import "../agent.css";
const tabs = ["Connections", "Tools and permissions", "MCP servers", "Skills", "Memory"];
const domains = [ConnectionsTab, ToolPolicyTable, McpServersTab, SkillsTab, MemoryTable];
export default function AgentSettingsPage() {
  const [tab, setTab] = useState(0),
    [providers, setProviders] = useState<Providers | null>(null),
    [error, setError] = useState(""),
    [version, setVersion] = useState(0);
  useEffect(() => {
    let stale = false;
    agentApi.getProviders().then(p => {
      if (!stale) {
        setProviders(p);
        setError("");
      }
    }).catch(e => {
      if (!stale) setError(parseApiError(e).message);
    });
    return () => {
      stale = true;
    };
  }, [version]);
  const Domain = domains[tab];
  return <div className="agent-root agent-settings">
 <header className="agent-heading"><div><h1>Agent settings</h1><p className="agent-muted">Connections, capabilities and workspace knowledge.</p></div><Link to="/agent/">Back to chat</Link></header>
 <div className="agent-tabs" role="tablist" aria-label="Agent settings">{tabs.map((name, i) => <button key={name} role="tab" id={`agent-tab-${i}`} aria-controls="agent-tabpanel" aria-selected={tab === i} onClick={() => setTab(i)} onKeyDown={e => {
        if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(e.key)) return;
        e.preventDefault();
        const next = e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : (i + (e.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length;
        setTab(next);
        document.getElementById(`agent-tab-${next}`)?.focus();
      }}>{name}</button>)}</div>
 {!providers && !error && <p role="status" className="agent-loading">Loading settings...</p>}
 {error && <div role="alert" className="agent-error">{error}<button className="btn btn-sm" onClick={() => setVersion(v => v + 1)}>Retry</button></div>}
 <section id="agent-tabpanel" role="tabpanel" aria-labelledby={`agent-tab-${tab}`}>{providers && <Panel padded><Domain key={tab} providers={providers} /></Panel>}</section>
 </div>;
}
