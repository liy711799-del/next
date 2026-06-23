import { act, renderHook, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { api } from '@/api/client'
import { useExecutionLog } from '@/hooks/useExecutionLog'

vi.mock('@/api/client', () => ({
  api: {
    getExecutionLog: vi.fn(),
  },
}))

const getExecutionLogMock = vi.mocked(api.getExecutionLog)

describe('useExecutionLog', () => {
  beforeEach(() => {
    getExecutionLogMock.mockReset()
  })

  it('hydrates summary logs without fetching output payloads', async () => {
    getExecutionLogMock.mockResolvedValue({
      project_id: 'p1',
      run_id: 'r1',
      since_seq: 0,
      limit: 123,
      include_output: false,
      items: [
        {
          tool_call_id: 'tc1',
          tool_name: 'WriteFile',
          status: 'finished',
          start_seq: 1,
          end_seq: 2,
        },
      ],
      next_seq: 2,
      has_more: false,
    })

    const { result } = renderHook(() =>
      useExecutionLog('p1', 'r1', {
        summaryOnly: true,
        maxPages: 1,
        batchLimit: 123,
      }),
    )

    await waitFor(() => expect(getExecutionLogMock).toHaveBeenCalledTimes(1))
    expect(getExecutionLogMock).toHaveBeenCalledWith('p1', 'r1', {
      since_seq: 0,
      limit: 123,
      include_output: false,
    })
    await waitFor(() => expect(result.current.toolEvidences.size).toBe(1))
    expect(result.current.toolEvidences.get('tc1')?.output).toBe('')
  })

  it('respects maxPages while accumulating evidence before a single final state', async () => {
    getExecutionLogMock
      .mockResolvedValueOnce({
        project_id: 'p1',
        run_id: 'r1',
        since_seq: 0,
        limit: 10,
        include_output: true,
        items: [
          {
            tool_call_id: 'tc1',
            tool_name: 'Bash',
            status: 'finished',
            log: 'first',
            start_seq: 1,
            end_seq: 3,
          },
        ],
        next_seq: 3,
        has_more: true,
      })
      .mockResolvedValueOnce({
        project_id: 'p1',
        run_id: 'r1',
        since_seq: 3,
        limit: 10,
        include_output: true,
        items: [
          {
            tool_call_id: 'tc2',
            tool_name: 'ReadFile',
            status: 'finished',
            log: 'second',
            start_seq: 4,
            end_seq: 5,
          },
        ],
        next_seq: 5,
        has_more: true,
      })

    const { result } = renderHook(() =>
      useExecutionLog('p1', 'r1', {
        maxPages: 2,
        batchLimit: 10,
      }),
    )

    await waitFor(() => expect(getExecutionLogMock).toHaveBeenCalledTimes(2))
    expect(getExecutionLogMock).toHaveBeenLastCalledWith('p1', 'r1', {
      since_seq: 3,
      limit: 10,
      include_output: true,
    })
    await waitFor(() => expect(result.current.toolEvidences.size).toBe(2))
    expect(result.current.toolEvidences.get('tc1')?.log).toBe('first')
    expect(result.current.toolEvidences.get('tc2')?.log).toBe('second')
  })

  it('does not hydrate automatically when autoHydrate is disabled', async () => {
    getExecutionLogMock.mockResolvedValue({
      project_id: 'p1',
      run_id: 'r1',
      since_seq: 0,
      limit: 200,
      include_output: false,
      items: [],
      next_seq: 0,
      has_more: false,
    })

    const { result } = renderHook(() =>
      useExecutionLog('p1', 'r1', {
        autoHydrate: false,
      }),
    )

    expect(getExecutionLogMock).not.toHaveBeenCalled()
    await act(async () => {
      await result.current.hydrateSummary()
    })
    expect(getExecutionLogMock).toHaveBeenCalledWith('p1', 'r1', {
      since_seq: 0,
      limit: 200,
      include_output: false,
    })
  })
})
