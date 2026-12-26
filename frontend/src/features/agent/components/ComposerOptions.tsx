import type { Connection } from "../api";
import ModelPicker from "./ModelPicker";
import { NativeSelect } from "./ui/native-select";
import { useAgentChat } from "./agentChatContext";

const LEVEL_LABELS: Record<string, string> = {
  off: "Off", minimal: "Minimal", low: "Low", medium: "Medium", high: "High", xhigh: "Extra high", max: "Maximum"
};
const modelFor = (c: Connection | undefined, model = "") => model || c?.default_model || c?.models_cache[0]?.id || "";
const key = (connection: number, model: string) => `${connection}|${model}`;

export default function ComposerOptions() {
  const { conversation, connections, busy, active, patch } = useAgentChat();
  const chosen = connections.find(c => c.id === conversation?.connection);
  const locked = busy || active || !conversation;
  const model = modelFor(chosen, conversation?.model);
  const info = chosen?.models_cache.find(m => m.id === model);
  const levels = info?.thinking ?? [];
  const budgets = info?.details?.thinking_budget_presets;
  const hint = (level: string) => {
    const tokens = budgets?.[level];
    return tokens === -1 ? "Unlimited thinking budget" : tokens === 0 ? "Thinking disabled"
      : tokens === undefined ? "Use the model/server default" : `Maximum ${tokens.toLocaleString()} thinking tokens`;
  };
  const options = connections.filter(c => c.enabled).flatMap(c => {
    const models = [...c.models_cache];
    const fallback = modelFor(c);
    if (fallback && !models.some(m => m.id === fallback)) models.unshift({ id: fallback, label: "", context_window: null });
    return models.map(m => ({ value: key(c.id, m.id), label: m.label || m.id, search: m.id, group: c.name }));
  });
  return <div className="mt-2 flex flex-col gap-1.5 px-1">
    <div className="text-muted-foreground flex flex-wrap items-start gap-x-4 gap-y-2 text-xs">
      <ModelPicker key={conversation?.id} label="Model" disabled={locked} options={options}
        value={chosen && model ? key(chosen.id, model) : ""} fallback={model || "Choose a model"}
        onChange={value => {
          const [id, ...rest] = value.split("|");
          void patch({ connection: Number(id), model: rest.join("|") });
        }} />
      <label className="flex items-center gap-1.5">
        Permission mode
        <NativeSelect size="sm" disabled={locked} value={conversation?.permission_mode ?? "auto"}
          onChange={e => void patch({ permission_mode: e.target.value })}>
          {["ask", "auto", "full_auto"].map(m => <option key={m} value={m}>{m.replaceAll("_", " ")}</option>)}
        </NativeSelect>
      </label>
      {levels.length > 0 && <label className="flex items-center gap-1.5">
        Thinking
        <NativeSelect size="sm" disabled={locked} value={conversation?.thinking ?? ""}
          title={budgets ? hint(conversation?.thinking ?? "") : undefined}
          onChange={e => void patch({ thinking: e.target.value })}>
          <option value="">Default</option>
          {levels.map(level => <option key={level} value={level} title={budgets ? hint(level) : undefined}>
            {budgets && level === "max" ? "Max" : LEVEL_LABELS[level] ?? level}
          </option>)}
        </NativeSelect>
      </label>}
    </div>
    {active && <p className="text-muted-foreground text-xs">Settings are locked while a run is active.</p>}
  </div>;
}
