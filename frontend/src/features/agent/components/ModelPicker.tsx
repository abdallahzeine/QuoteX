import { useRef, useState } from "react";
import { CheckIcon, ChevronsUpDownIcon } from "lucide-react";
import { Button } from "./ui/button";
import { Command, CommandInput, CommandList, CommandGroup, CommandItem, CommandEmpty } from "./ui/command";
import { Popover, PopoverTrigger, PopoverContent } from "./ui/popover";
import { useChatPortalContainer } from "./chatPortal";

type ModelOption = { value: string; label: string; group?: string; search?: string };

// A shadcn Command popover anchored to the model button, with bounded results.
export default function ModelPicker({
  id, label, value, options, onChange, disabled = false, fallback = "Choose a model", showLabel = true,
}: {
  id?: string;
  label: string;
  value: string;
  options: ModelOption[];
  onChange: (value: string) => void;
  disabled?: boolean;
  fallback?: string;
  showLabel?: boolean;
}) {
  const trigger = useRef<HTMLButtonElement>(null);
  const chatContainer = useChatPortalContainer();
  const [settingsContainer, setSettingsContainer] = useState<HTMLElement | null>(null);
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const selected = options.find(option => option.value === value);
  const words = search.trim().toLowerCase().split(/\s+/).filter(Boolean);
  const matches = options.filter(option => words.every(word =>
    `${option.label} ${option.search ?? ""} ${option.group ?? ""}`.toLowerCase().includes(word)));
  // Keep the selected model reachable even deep in a large catalogue.
  const ranked = !words.length && selected ? [selected, ...matches.filter(option => option !== selected)] : matches;
  const shown = ranked.slice(0, 30);
  const groups = new Map<string, ModelOption[]>();
  for (const option of shown) {
    const group = option.group ?? "";
    if (!groups.has(group)) groups.set(group, []);
    groups.get(group)!.push(option);
  }
  const expanded = open && !disabled;

  function close() {
    setOpen(false);
    setSearch("");
  }

  function changeOpen(next: boolean) {
    setOpen(next);
    setSearch("");
    if (next) setSettingsContainer(trigger.current?.closest<HTMLElement>(".agent-root") ?? null);
  }

  return <div className="agent-model-picker">
    <Popover open={expanded} onOpenChange={changeOpen}>
    <PopoverTrigger asChild>
    <Button ref={trigger} id={id} type="button" disabled={disabled} variant="outline" size="sm"
      aria-label={`${label} ${selected?.label ?? fallback}`}
      className="agent-model-trigger">
      {showLabel && <span className="text-muted-foreground font-normal">{label}</span>}
      <span className="agent-model-value">{selected?.label ?? fallback}</span>
      <ChevronsUpDownIcon className="size-3.5 shrink-0 opacity-50" aria-hidden="true" />
    </Button>
    </PopoverTrigger>
    <PopoverContent align="start" sideOffset={6} collisionPadding={12}
      container={chatContainer ?? settingsContainer} className="agent-model-results" onKeyDown={event => {
      // Both pickers live in forms. Searching must never submit one.
      if (event.key === "Enter") { event.preventDefault(); event.stopPropagation(); }
    }}>
      <Command label={`Search ${label.toLowerCase()}`} shouldFilter={false} defaultValue={JSON.stringify(value)} loop
        className="agent-model-command rounded-lg">
        <CommandInput aria-label={`Search ${label.toLowerCase()}`} placeholder="Search models…"
          value={search} onValueChange={setSearch} />
        <CommandList label={label} className="max-h-52">
          <CommandEmpty>{options.length ? "No models match your search." : "No models available. Refresh models in settings."}</CommandEmpty>
          {[...groups].map(([group, rows]) => <CommandGroup key={group} heading={group || undefined}>
            {rows.map(option => <CommandItem key={option.value} value={JSON.stringify(option.value)}
              onSelect={() => { onChange(option.value); close(); }}>
              <CheckIcon aria-hidden="true" className={option.value === value ? "opacity-100" : "opacity-0"} />
              <span className="truncate" title={option.search ?? option.label}>{option.label}</span>
            </CommandItem>)}
          </CommandGroup>)}
        </CommandList>
      </Command>
      {matches.length > shown.length && <p>Showing {shown.length} of {matches.length} models. Search to narrow.</p>}
    </PopoverContent>
    </Popover>
  </div>;
}
