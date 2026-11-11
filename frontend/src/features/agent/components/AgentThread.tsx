import type { ComponentProps } from "react";
import { Thread } from "./assistant-ui/thread.aui";
import ComposerOptions from "./ComposerOptions";
import { useAgentChat } from "./agentChatContext";

// The stock welcome screen with QuoteX's copy. It stays away when the history failed to load,
// because an empty conversation is not what happened.
function AgentWelcome() {
  const { loadFailed } = useAgentChat();
  if (loadFailed) return null;
  return <div className="aui-thread-welcome-root mb-6 flex flex-col gap-1 px-2">
      <p className="aui-thread-welcome-message-inner fade-in slide-in-from-bottom-1 animate-in fill-mode-both text-2xl font-medium tracking-tight duration-200">
        What would you like to work on?
      </p>
      <p className="text-muted-foreground text-sm">
        Ask about quotes, customers or products. Actions that need your approval appear here.
      </p>
    </div>;
}

// Defined once so the Thread does not remount its slots on every render.
const components: NonNullable<ComponentProps<typeof Thread>["components"]> = {
  Welcome: AgentWelcome,
  ComposerFooter: ComposerOptions
};

export default function AgentThread() {
  const { busy, run } = useAgentChat();
  // A second Stop while one is in flight or already requested would do nothing.
  return <Thread components={components} autoFocus={false} stopDisabled={busy || !!run?.cancel_requested} />;
}
