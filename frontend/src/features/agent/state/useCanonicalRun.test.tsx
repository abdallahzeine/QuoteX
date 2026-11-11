import { act, cleanup, renderHook } from '@testing-library/react';
import { useRef, useState } from 'react';
import { afterEach, expect, it, vi } from 'vitest';
import { agentApi, type Message, type Run } from '../api';
import { deferred, flush, message, run, event, eventPage } from '../testSupport';
import { initialRunState, runReducer } from './runReducer';
import { useCanonicalRun } from './useCanonicalRun';
afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});
it('coalesces slow boundaries without aborting, refreshes the active prefix and receives full tool results', async () => {
  const pending = deferred<{
    results: Message[];
    has_more: boolean;
    next_seq: number;
  }>();
  const history = vi.spyOn(agentApi, 'listMessages').mockReturnValueOnce(pending.promise).mockResolvedValue({
    results: [{
      ...message(8, 'recorded'),
      tool_calls: [{
        id: 1,
        name: 'tool',
        status: 'done',
        result: {
          full: true
        }
      }]
    }],
    has_more: false,
    next_seq: 8
  });
  vi.spyOn(agentApi, 'getRun').mockResolvedValue({
    ...run,
    status: 'completed'
  });
  const {
    result,
    rerender
  } = renderHook(({
    boundary
  }) => {
    const [messages, setMessages] = useState<Message[]>([message(2, 'older'), message(8, 'active')]);
    const [value, setRun] = useState<Run | null>(run);
    const epoch = useRef(1);
    useCanonicalRun({
      selected: 7,
      run: value,
      messages,
      setMessages,
      setRun,
      epoch,
      setError: vi.fn(),
      stream: {
        ...initialRunState(12),
        received: true,
        status: 'running',
        boundary
      }
    });
    return messages;
  }, {
    initialProps: {
      boundary: 1
    }
  });
  await flush();
  rerender({
    boundary: 2
  });
  await flush();
  rerender({
    boundary: 3
  });
  await flush();
  expect(history).toHaveBeenCalledTimes(1);
  expect(history.mock.calls[0][1]).toEqual({
    after: 7,
    limit: 200
  });
  expect(history.mock.calls[0][2]?.signal?.aborted).toBe(false);
  await act(async () => pending.resolve({
    results: [message(8, 'first')],
    has_more: false,
    next_seq: 8
  }));
  await flush();
  expect(history).toHaveBeenCalledTimes(2);
  expect(result.current.map(m => m.seq)).toEqual([2, 8]);
  expect(result.current[1].tool_calls[0].result).toEqual({
    full: true
  });
});
it('ignores a resumed run response after switching conversations', async () => {
  const action = deferred<Run>();
  vi.spyOn(agentApi, 'listMessages').mockResolvedValue({
    results: [],
    has_more: false,
    next_seq: 0
  });
  vi.spyOn(agentApi, 'getRun').mockResolvedValue(run);
  const setRun = vi.fn();
  const {
    result,
    rerender
  } = renderHook(({
    cid
  }) => {
    const epoch = useRef(1);
    epoch.current = cid;
    return useCanonicalRun({
      selected: cid,
      run,
      messages: [],
      epoch,
      setRun,
      setMessages: vi.fn(),
      setError: vi.fn(),
      stream: initialRunState(12)
    });
  }, {
    initialProps: {
      cid: 7
    }
  });
  let mutation: Promise<Run | undefined>;
  act(() => {
    mutation = result.current(() => action.promise);
  });
  rerender({
    cid: 8
  });
  await act(async () => action.resolve({
    ...run,
    status: 'running'
  }));
  await mutation!;
  expect(setRun).not.toHaveBeenCalled();
});
it('reconciles final status even without a message or tool boundary', async () => {
  const history = vi.spyOn(agentApi, 'listMessages').mockResolvedValue({
    results: [],
    has_more: false,
    next_seq: 0
  });
  vi.spyOn(agentApi, 'getRun').mockResolvedValue(run);
  const {
    rerender
  } = renderHook(({
    status
  }) => {
    const epoch = useRef(1);
    useCanonicalRun({
      selected: 7,
      run,
      messages: [],
      epoch,
      setRun: vi.fn(),
      setMessages: vi.fn(),
      setError: vi.fn(),
      stream: {
        ...initialRunState(12),
        received: true,
        status
      }
    });
  }, {
    initialProps: {
      status: 'running'
    }
  });
  await flush();
  rerender({
    status: 'completed'
  });
  await flush();
  expect(history).toHaveBeenCalledTimes(2);
});

it.each(['message.end','tool.end'])('reconciles %s without a run-status change',async type=>{
 const history=vi.spyOn(agentApi,'listMessages').mockResolvedValue({results:[],has_more:false,next_seq:0});
 vi.spyOn(agentApi,'getRun').mockResolvedValue(run);
 const initial={...initialRunState(12),received:true,status:'running'};
 const {rerender}=renderHook(({stream})=>{
  const epoch=useRef(1);
  useCanonicalRun({selected:7,run,messages:[],epoch,setRun:vi.fn(),setMessages:vi.fn(),setError:vi.fn(),stream});
 },{initialProps:{stream:initial}});
 await flush();
 const stream=runReducer(initial,{type:'batch',runId:12,...eventPage([event(1,type,{seq:8,tool_call_id:1,status:'done'})],'running')});
 rerender({stream});await flush();expect(history).toHaveBeenCalledTimes(2);
});
