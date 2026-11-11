import { Checkbox } from "./ui/checkbox";
import { NativeSelect } from "./ui/native-select";
import { useAgentChat } from "./agentChatContext";

// The row under the stock composer: which connection, model and permission mode the conversation
// uses, and whether it may use memory. Locked while a run is active, as before.
export default function ComposerOptions() {
  const { conversation, connections, busy, active, patch } = useAgentChat();
  const chosen = connections.find(c => c.id === conversation?.connection);
  const locked = busy || active || !conversation;
  return <div className="mt-2 flex flex-col gap-1.5 px-1">
      <div className="text-muted-foreground flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
        <label className="flex items-center gap-1.5">
          Connection
          <NativeSelect size="sm" disabled={locked} value={conversation?.connection ?? ""} onChange={e => {
          const c = connections.find(c => c.enabled && (e.target.value === "__default" ? c.is_default : c.id === Number(e.target.value)));
          if (!c) return;
          void patch({
            connection: c.id,
            model: c.default_model
          });
        }}>
            <option value="" disabled>
              {conversation?.connection ? "Connection unavailable" : "Connection removed"}
            </option>
            <option value="__default" disabled={!connections.some(c => c.enabled && c.is_default)}>
              Workspace default
            </option>
            {connections.filter(c => c.enabled).map(c => <option key={c.id} value={c.id}>
                {c.name}
              </option>)}
          </NativeSelect>
        </label>
        <label className="flex items-center gap-1.5">
          Model
          <NativeSelect size="sm" disabled={locked} value={conversation?.model || chosen?.default_model || ""} onChange={e => void patch({
          model: e.target.value
        })}>
            {[...new Set([conversation?.model || chosen?.default_model || "", ...(chosen?.models_cache ?? []).map(m => m.id)])].map(m => <option key={m} value={m}>
                {m || "Default model"}
              </option>)}
          </NativeSelect>
        </label>
        <label className="flex items-center gap-1.5">
          Permission mode
          <NativeSelect size="sm" disabled={locked} value={conversation?.permission_mode ?? "auto"} onChange={e => void patch({
          permission_mode: e.target.value
        })}>
            {["ask", "auto", "full_auto"].map(m => <option key={m} value={m}>
                {m.replaceAll("_", " ")}
              </option>)}
          </NativeSelect>
        </label>
        <label className="flex items-center gap-1.5">
          <Checkbox disabled={locked} checked={conversation?.use_memory ?? true} onCheckedChange={checked => void patch({
          use_memory: checked === true
        })} />
          Memory
        </label>
      </div>
      {active && <p className="text-muted-foreground text-xs">
          Settings are locked while a run is active.
        </p>}
    </div>;
}
