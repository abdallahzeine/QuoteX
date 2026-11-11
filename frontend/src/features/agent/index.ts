import { createElement } from "react";
import AgentChatPage from "./pages/AgentChatPage";
import AgentSettingsPage from "./pages/AgentSettingsPage";
export const agentRoutes = [
  { path: "/agent/", element: createElement(AgentChatPage) },
  { path: "/agent/c/:id/", element: createElement(AgentChatPage) },
  { path: "/agent/settings/", element: createElement(AgentSettingsPage) },
];
export const agentNavItem = {
  to: "/agent/",
  label: "Agent",
  d: "M8 10h8M8 14h5M5 3h14a2 2 0 012 2v12a2 2 0 01-2 2H9l-6 3V5a2 2 0 012-2z",
};
