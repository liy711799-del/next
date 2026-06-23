import { describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'

import type { FileTreeNode } from '@/api/client'
import { WorkspaceFilesPanel } from '@/components/ContextShelfFlatView'
import { DEFAULT_LAYER_OPEN } from '@/utils/workspaceFileView'

const demoTree: FileTreeNode = {
  path: '/',
  name: '/',
  type: 'dir',
  children: [
    {
      path: '/input',
      name: 'input',
      type: 'dir',
      children: [
        {
          path: '/input/raw',
          name: 'raw',
          type: 'dir',
          children: [
            {
              path: '/input/raw/docs',
              name: 'docs',
              type: 'dir',
              children: [{ path: '/input/raw/docs/a.txt', name: 'a.txt', type: 'file' }],
            },
            { path: '/input/raw/demo.txt', name: 'demo.txt', type: 'file' },
          ],
        },
      ],
    },
  ],
}

describe('ContextShelfFlatView Reference', () => {
  it('Given 文件行右键菜单 When 点击引用 Then 触发 onAction addToContext', async () => {
    const onAction = vi.fn()
    const view = {
      input: [{ path: '/input/raw/demo.txt', displayName: 'demo.txt', layer: 'input' as const }],
      process: [],
      output: [],
      atomsMd: null,
    }

    render(
      <WorkspaceFilesPanel
        tree={demoTree}
        view={view}
        layerOpen={DEFAULT_LAYER_OPEN}
        setLayerOpen={() => {}}
        selectedPaths={new Set()}
        isPathSelected={() => false}
        onPrimaryClick={() => {}}
        onToggleSelect={() => {}}
        projectId="proj_test"
        onAction={onAction}
      />,
    )

    const row = screen.getByTitle('/input/raw/demo.txt')
    await userEvent.pointer({ keys: '[MouseRight>]', target: row })
    const refItem = await screen.findByText('引用')
    await userEvent.click(refItem)

    expect(onAction).toHaveBeenCalledWith('addToContext', ['/input/raw/demo.txt'])
  })

  it('Given 文件行更多操作 When 点击引用 Then 触发 onAction addToContext', async () => {
    const onAction = vi.fn()
    const view = {
      input: [{ path: '/input/raw/demo.txt', displayName: 'demo.txt', layer: 'input' as const }],
      process: [],
      output: [],
      atomsMd: null,
    }

    render(
      <WorkspaceFilesPanel
        tree={demoTree}
        view={view}
        layerOpen={{ ...DEFAULT_LAYER_OPEN, input: true }}
        setLayerOpen={() => {}}
        selectedPaths={new Set()}
        isPathSelected={() => false}
        onPrimaryClick={() => {}}
        onToggleSelect={() => {}}
        projectId="proj_test"
        onAction={onAction}
      />,
    )

    const row = screen.getByTitle('/input/raw/demo.txt')
    await userEvent.click(within(row).getByLabelText('更多操作'))
    const refItem = await screen.findByText('引用')
    await userEvent.click(refItem)

    expect(onAction).toHaveBeenCalledWith('addToContext', ['/input/raw/demo.txt'])
  })

  it('Given 文件夹行更多操作 When 点击引用 Then 仅引用文件夹路径', async () => {
    const onAction = vi.fn()
    const view = {
      input: [],
      process: [],
      output: [],
      atomsMd: null,
    }

    render(
      <WorkspaceFilesPanel
        tree={demoTree}
        view={view}
        layerOpen={{ ...DEFAULT_LAYER_OPEN, input: true }}
        setLayerOpen={() => {}}
        selectedPaths={new Set()}
        isPathSelected={() => false}
        onPrimaryClick={() => {}}
        onToggleSelect={() => {}}
        projectId="proj_test"
        onAction={onAction}
      />,
    )

    const folderRow = screen.getByTitle('/input/raw/docs')
    await userEvent.click(within(folderRow).getByLabelText('更多操作'))
    await userEvent.click(await screen.findByText('引用'))

    expect(onAction).toHaveBeenCalledWith('addToContext', ['/input/raw/docs'])
    expect(onAction).not.toHaveBeenCalledWith('addToContext', ['/input/raw/docs/a.txt'])
  })
})
