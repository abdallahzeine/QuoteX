import { createContext, useContext } from "react";
import type { Connection, Conversation, Run } from "../api";

// What the slots rendered inside the stock Thread (the welcome screen and the row under the
// composer) need from the page, which the Thread's own props cannot carry.
export type AgentChatValue = {
  conversation: Conversation | null;
  connections: Connection[];
  // A run is queued, running or waiting for an approval.
  active: boolean;
  run: Run | null;
  // The history could not be loaded: the empty-conversation prompt would be wrong.
  loadFailed: boolean;
  patch: (patch: Record<string, unknown>) => Promise<unknown>;
  busy: boolean;
};

export const AgentChatContext = createContext<AgentChatValue>({
  conversation: null,
  connections: [],
  active: false,
  run: null,
  loadFailed: false,
  patch: async () => {},
  busy: false
});

export const useAgentChat = () => useContext(AgentChatContext);
