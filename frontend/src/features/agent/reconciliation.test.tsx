import { act, cleanup, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { afterEach, expect, it, vi } from 'vitest';
import AgentChatPage from './pages/AgentChatPage';
import { agentApi } from './api';
import { chatHandlers, conversation, run, call, providers, connection, page, renderPage, wire, deferred, eventPage, event, flush } from './testSupport';
let transport: ReturnType<typeof wire> | undefined;
let spies: Array<ReturnType<typeof vi.spyOn>> = [];
afterEach(() => {
  cleanup();
  transport?.restore();
  transport = undefined;
  spies.forEach(s => s.mockRestore());
  spies = [];
  vi.useRealTimers();
});
it('keeps Stop response after an older canonical read resolves', async () => {
  const pending = deferred<typeof run>();
  const activeRun = {
    ...run,
    status: 'running',
    pending_approvals: []
  };
  let fetched = false,
    cancelled = false;
  transport = wire({
    ...chatHandlers(activeRun),
    'GET /api/agent/runs/12/events/': () => eventPage([], 'running'),
    'GET /api/agent/runs/12/': () => {
      if (fetched) return {
        ...activeRun,
        cancel_requested: cancelled
      };
      fetched = true;
      return pending.promise;
    },
    'POST /api/agent/runs/12/cancel/': () => {
      cancelled = true;
      return {
        ...activeRun,
        cancel_requested: true
      };
    }
  });
  renderPage(<AgentChatPage />);
  await waitFor(() => expect(fetched).toBe(true));
  const stop = screen.getByRole('button', {
    name: /^stop generating$/i
  });
  await userEvent.setup().click(stop);
  await waitFor(() => expect(stop).toBeDisabled());
  await act(async () => pending.resolve(activeRun));
  await waitFor(() => expect(stop).toBeDisabled());
});
it('does not traverse history for each text delta', async () => {
  vi.useFakeTimers();
  let cursor = 0,
    reads = 0;
  spies.push(vi.spyOn(agentApi, 'getProviders').mockResolvedValue(providers), vi.spyOn(agentApi, 'listConnections').mockResolvedValue([connection]), vi.spyOn(agentApi, 'listConversations').mockResolvedValue(page([conversation])), vi.spyOn(agentApi, 'getConversation').mockResolvedValue({
    ...conversation,
    latest_run: {
      ...run,
      status: 'running',
      pending_approvals: []
    }
  }), vi.spyOn(agentApi, 'listMessages').mockImplementation(async () => {
    reads++;
    return {
      results: [],
      has_more: false,
      next_seq: 0
    };
  }), vi.spyOn(agentApi, 'getRun').mockResolvedValue({
    ...run,
    status: 'running',
    pending_approvals: []
  }), vi.spyOn(agentApi, 'getRunEvents').mockImplementation(async () => eventPage([event(++cursor, 'text.delta', {
    text: '.'
  })], 'running')));
  renderPage(<AgentChatPage />);
  await flush();
  for (let i = 0; i < 5; i++) {
    await act(async () => {
      await vi.advanceTimersByTimeAsync(400);
    });
    await flush();
  }
  expect(reads).toBe(2);
  expect(agentApi.getRun).toHaveBeenCalledTimes(1);
  expect(agentApi.getRunEvents).toHaveBeenCalledTimes(6);
});
it('keeps approval response after a delayed awaiting-approval snapshot', async () => {
  const pending = deferred<typeof run>();
  let reads = 0;
  const approved = {
    ...run,
    status: 'running',
    pending_approvals: []
  };
  transport = wire({
    ...chatHandlers(run),
    'GET /api/agent/runs/12/': () => ++reads === 1 ? pending.promise : approved,
    'POST /api/agent/runs/12/approvals/': () => approved
  });
  renderPage(<AgentChatPage />);
  await waitFor(() => expect(reads).toBe(1));
  await userEvent.setup().click(screen.getByRole('button', {
    name: /^approve$/i
  }));
  await waitFor(() => expect(screen.queryByRole('button', {
    name: /^approve$/i
  })).toBeNull());
  await act(async () => pending.resolve({
    ...run,
    pending_approvals: [call]
  }));
  await waitFor(() => expect(reads).toBe(2));
  expect(screen.queryByRole('button', {
    name: /^approve$/i
  })).toBeNull();
});
