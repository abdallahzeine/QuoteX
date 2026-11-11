import { useState } from "react";
import { Link } from "react-router-dom";
import type { useConversationDiscovery } from "../state/useConversationDiscovery";
import { ThreadListItems, ThreadListNew, ThreadListRoot, ThreadListSearch } from "./assistant-ui/thread-list.aui";
import { Button } from "./ui/button";
import { Checkbox } from "./ui/checkbox";
import { ChevronDownIcon } from "lucide-react";

// The conversation rail: assistant-ui's stock thread list (switch, new, archive) between QuoteX's own
// server-side search, archived toggle and pager. Must render inside the assistant-ui runtime provider.
export default function ConversationList({
  discovery,
  selected,
  busy,
  loading
}: {
  discovery: ReturnType<typeof useConversationDiscovery>;
  selected: number | null;
  busy: boolean;
  loading: boolean;
}) {
  const {
    conversations,
    search,
    setSearch,
    archived,
    setArchived,
    page,
    setPage,
    more
  } = discovery;
  const [toggled, setToggled] = useState<{
    for: number | null;
    open: boolean;
  } | null>(null);
  const open = toggled && toggled.for === selected ? toggled.open : selected === null;
  return <aside className="bg-muted/30 flex min-h-0 min-w-0 flex-col gap-3 border-b p-3 md:border-r md:border-b-0">
      <div className="flex items-center justify-between gap-4 px-1">
        <h1 className="text-lg font-semibold">Agent</h1>
        <Link className="text-muted-foreground hover:text-foreground text-sm underline underline-offset-2" to="/agent/settings/">Settings</Link>
      </div>
      <ThreadListRoot className="min-h-0 flex-1 gap-3">
        <ThreadListNew disabled={busy}/>
        <Button type="button" variant="outline" className="w-full justify-between md:hidden" aria-expanded={open} aria-controls="agent-rail-list" onClick={() => setToggled({
        for: selected,
        open: !open
      })}>
          Conversations
          <ChevronDownIcon aria-hidden className={open ? "rotate-180" : ""} />
        </Button>
        <div id="agent-rail-list" data-open={open} className="flex min-h-0 flex-1 flex-col gap-3 data-[open=false]:max-md:hidden">
          <ThreadListSearch aria-label="Search conversations" placeholder="Search conversations" value={search} onValueChange={value => {
          setSearch(value);
          setPage(1);
        }} />
          <label className="flex items-center gap-2 px-1 text-sm">
            <Checkbox checked={archived} onCheckedChange={checked => {
            setArchived(checked === true);
            setPage(1);
          }} />
            Archived conversations
          </label>
          <ThreadListItems archived={archived} className="max-h-[50vh] overflow-auto md:max-h-none md:min-h-0 md:flex-1" />
          {!conversations.length && !loading && <p className="text-muted-foreground px-1 text-sm">
              Start a conversation to ask about your workspace.
            </p>}
          {(page > 1 || more) && <div className="flex gap-2">
              <Button variant="outline" size="sm" disabled={page === 1} onClick={() => setPage(p => p - 1)}>
                Previous
              </Button>
              <Button variant="outline" size="sm" disabled={!more} onClick={() => setPage(p => p + 1)}>
                Next
              </Button>
            </div>}
        </div>
      </ThreadListRoot>
    </aside>;
}
