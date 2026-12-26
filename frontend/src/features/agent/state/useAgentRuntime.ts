import { useMemo } from "react";
import { MessageNotSentError, useExternalMessageConverter, useExternalStoreRuntime, type ThreadMessageLike } from "@assistant-ui/react";
import { runEnd, toThreadMessageLike, type ThreadEntry } from "./assistantMessages";

export type RailConversation = { id: number; title: string };

const convertStep = (message: ThreadMessageLike) => message;

type Options = {
  entries: ThreadEntry[];
  // The run is queued, running or waiting for an approval.
  active: boolean;
  // The latest run's status, for how its unfinished tool calls are shown once it is over.
  runStatus: string | undefined;
  // The selected conversation's history is still loading.
  loading: boolean;
  // No conversation is open, or an action is in flight: the input cannot be used.
  disabled: boolean;
  // Typing is fine but sending is not (run active, or no enabled connection).
  sendBlocked: boolean;
  // Resolves true when the message was accepted by the existing send path.
  onSend: (text: string) => Promise<boolean | undefined>;
  onCancel: () => void;
  // The conversation rail: what the page lists, which one is open, and what the list may do.
  rail: {
    conversations: RailConversation[];
    selected: number | null;
    // The list shows archived conversations: they are offered for restoring, not archiving.
    archived: boolean;
    onSwitch: (id: number) => void;
    onCreate: () => void;
    onArchive: (id: number, archived: boolean) => void;
  };
};

// Maps the page's own thread state onto assistant-ui's external store runtime.
// Polling, reconciliation and the API calls stay in the page and its hooks. Edit, reload and
// branch handlers are left out on purpose: the backend cannot do them, so assistant-ui hides those buttons.
export function useAgentRuntime({ entries, active, runStatus, loading, disabled, sendBlocked, onSend, onCancel, rail }: Options) {
  const stepMessages = useMemo(() => {
    const lastAssistant = entries.findLastIndex(e => e.role === "assistant");
    const ended = runEnd(runStatus);
    return entries.map((entry, index) => toThreadMessageLike(entry, active && index === lastAssistant, ended));
  }, [entries, active, runStatus]);
  // Follow assistant-ui's external-store guide: join model/tool steps before they
  // enter the runtime, so one reply has one message identity and one action bar.
  const messages = useExternalMessageConverter({
    messages: stepMessages,
    callback: convertStep,
    isRunning: active,
    joinStrategy: "concat-content",
  });
  const items = useMemo(() => rail.conversations.map(c => ({ id: String(c.id), title: c.title || undefined })), [rail.conversations]);
  const { archived } = rail;
  return useExternalStoreRuntime({
    messages,
    isRunning: active,
    isLoading: loading,
    isDisabled: disabled,
    isSendDisabled: sendBlocked,
    onNew: async message => {
      const text = message.content.map(part => part.type === "text" ? part.text : "").join("");
      // A rejected send hands the text back to the composer, like the old draft that was kept on failure.
      if (!(await onSend(text))) throw new MessageNotSentError();
    },
    onCancel: async () => onCancel(),
    adapters: {
      threadList: {
        threadId: rail.selected === null ? undefined : String(rail.selected),
        threads: archived ? [] : items.map(item => ({ ...item, status: "regular" as const })),
        archivedThreads: archived ? items.map(item => ({ ...item, status: "archived" as const })) : [],
        onSwitchToThread: id => rail.onSwitch(Number(id)),
        onSwitchToNewThread: () => rail.onCreate(),
        onArchive: id => rail.onArchive(Number(id), true),
        onUnarchive: id => rail.onArchive(Number(id), false)
      }
    }
  });
}
