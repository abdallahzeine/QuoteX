import { cleanup, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it } from 'vitest';
import AgentSettingsPage from './pages/AgentSettingsPage';
import { connection, memory, page, providers, renderPage, settings, wire } from './testSupport';
let transport: ReturnType<typeof wire>;
afterEach(() => {
  cleanup();
  transport?.restore();
});
it('pinning memory reloads only its own domain', async () => {
  const counts: Record<string, number> = {};
  const resources = {
    providers: {
      ...providers,
      can_manage: true
    },
    connections: [connection],
    settings,
    tools: [],
    'mcp-servers': [],
    skills: [],
    memory: page([memory])
  };
  const handlers = Object.fromEntries(Object.entries(resources).map(([name, value]) => [`GET /api/agent/${name}/`, () => {
    counts[name] = (counts[name] ?? 0) + 1;
    return value;
  }]));
  transport = wire({
    ...handlers,
    'PATCH /api/agent/memory/4/': () => ({
      ...memory,
      pinned: true
    })
  });
  renderPage(<AgentSettingsPage />, '/agent/settings/');
  await screen.findByRole('button', {
    name: /add connection/i
  });
  await userEvent.setup().click(screen.getByRole('tab', {
    name: 'Memory'
  }));
  const pin = await screen.findByRole('checkbox', {
    name: 'Pinned My note'
  });
  const before = {
    ...counts
  };
  await userEvent.setup().click(pin);
  await waitFor(() => expect(counts.memory).toBe(before.memory + 1));
  for (const name of ['providers', 'connections', 'settings', 'tools', 'mcp-servers', 'skills']) expect(counts[name]).toBe(before[name]);
});
