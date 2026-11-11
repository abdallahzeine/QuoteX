import { createContext, useContext } from "react";

// The chat's themed root element. Popovers (tooltips, menus) portal into it instead of document.body,
// so they keep the chat tokens and utilities, which exist only inside `.agent-chat-theme`.
export const ChatPortalContext = createContext<HTMLElement | null>(null);

export const useChatPortalContainer = () => useContext(ChatPortalContext);
