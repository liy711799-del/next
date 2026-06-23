import { describe, expect, it } from 'vitest'

import type { FileTreeNode } from '@/api/client'
import {
  buildWorkspaceView,
  classifyPath,
  collectTreeFilePaths,
  countTreeFiles,
  extractInputSubtree,
  extractInputRawSubtree,
  extractInputFeishuSubtree,
  countInputLayerFiles,
  extractProcessTreeRoots,
  extractProductsSubtree,
  extractArchiveTrashSubtree,
  findTreeSubtree,
  flattenWorkspaceTree,
  isPathInSelection,
  isSystemManagedWorkspacePath,
  isWorkspaceDirectoryPath,
  resolveMentionNodeKind,
  groupByLayer,
  parentSubtitle,
  pruneEmptyDirs,
  visibleFlatFilePaths,
  DEFAULT_LAYER_OPEN,
} from '@/utils/workspaceFileView'

function file(path: string, name?: string): FileTreeNode {
  return { path, name: name ?? path.split('/').pop()!, type: 'file' }
}

function dir(path: string, children: FileTreeNode[]): FileTreeNode {
  return { path, name: path === '/' ? '/' : path.split('/').pop()!, type: 'dir', children }
}

describe('classifyPath', () => {
  it('maps standard prefixes to layers', () => {
    expect(classifyPath('/input/raw/data.csv')).toBe('input')
    expect(classifyPath('/lab/scripts/train.py')).toBe('process')
    expect(classifyPath('/products/reports/r.md')).toBe('output')
    expect(classifyPath('/solutions/run.py')).toBe('process')
    expect(classifyPath('/ATOMS.md')).toBe('atoms_md')
  })

  it('hides archive and atoms internals', () => {
    expect(classifyPath('/archive/trash/old.md')).toBe('hidden')
    expect(classifyPath('/atoms/skills/foo/SKILL.md')).toBe('hidden')
    expect(classifyPath('/atoms/config.json')).toBe('hidden')
    expect(classifyPath('/atoms/hooks/session_start.py')).toBe('hidden')
    expect(classifyPath('/atoms/knowledge/README.md')).toBe('hidden')
  })

  it('maps root-level files to process', () => {
    expect(classifyPath('/notes.txt')).toBe('process')
  })

  it('maps user-created nested folders to process', () => {
    expect(classifyPath('/custom-folder/report.md')).toBe('process')
  })

  it('hides system-managed helper files', () => {
    expect(classifyPath('/lab/scripts/matplotlib_cjk.py')).toBe('hidden')
  })
})

describe('system managed workspace paths', () => {
  const helperPath = '/lab/scripts/matplotlib_cjk.py'
  const trainPath = '/lab/scripts/train.py'

  it('identifies matplotlib_cjk helper', () => {
    expect(isSystemManagedWorkspacePath(helperPath)).toBe(true)
    expect(isSystemManagedWorkspacePath('lab/scripts/matplotlib_cjk.py')).toBe(true)
  })

  it('does not hide user scripts in the same directory', () => {
    expect(isSystemManagedWorkspacePath(trainPath)).toBe(false)
    expect(classifyPath(trainPath)).toBe('process')
  })

  it('extractProcessTreeRoots omits helper-only scripts dir', () => {
    const tree = dir('/', [
      dir('/lab', [
        dir('/lab/scripts', [file(helperPath, 'matplotlib_cjk.py')]),
      ]),
    ])
    expect(extractProcessTreeRoots(tree)).toEqual([])
  })

  it('extractProcessTreeRoots keeps user scripts alongside helper', () => {
    const tree = dir('/', [
      dir('/lab', [
        dir('/lab/scripts', [
          file(helperPath, 'matplotlib_cjk.py'),
          file(trainPath, 'train.py'),
        ]),
      ]),
    ])
    const roots = extractProcessTreeRoots(tree)
    expect(roots.map((r) => r.path)).toEqual(['/lab/scripts'])
    expect(collectTreeFilePaths(roots[0]!)).toEqual([trainPath])
  })

  it('flattenWorkspaceTree and buildWorkspaceView exclude helper', () => {
    const tree = dir('/', [
      dir('/lab', [
        dir('/lab/scripts', [
          file(helperPath, 'matplotlib_cjk.py'),
          file(trainPath, 'train.py'),
        ]),
      ]),
    ])
    const flat = flattenWorkspaceTree(tree)
    expect(flat.map((f) => f.path)).toEqual([trainPath])
    const view = buildWorkspaceView(tree)
    expect(view.process.map((f) => f.path)).toEqual([trainPath])
  })

  it('collectTreeFilePaths skips helper under raw tree', () => {
    const scriptsDir = dir('/lab/scripts', [
      file(helperPath, 'matplotlib_cjk.py'),
      file(trainPath, 'train.py'),
    ])
    expect(collectTreeFilePaths(scriptsDir)).toEqual([trainPath])
  })
})

describe('parentSubtitle', () => {
  it('returns parent path without filename', () => {
    expect(parentSubtitle('/lab/data/x.csv')).toBe('lab/data')
    expect(parentSubtitle('/x.csv')).toBe('')
  })
})

describe('flattenWorkspaceTree', () => {
  const tree = dir('/', [
    dir('/input', [dir('/input/raw', [file('/input/raw/a.csv', 'a.csv')])]),
    dir('/lab', [
      file('/lab/data/x.csv', 'x.csv'),
      file('/lab/scripts/x.csv', 'x.csv'),
    ]),
    dir('/products', [file('/products/reports/r.md', 'r.md')]),
    file('/ATOMS.md', 'ATOMS.md'),
    dir('/archive', [file('/archive/trash/z.md', 'z.md')]),
    dir('/atoms', [
      dir('/atoms/skills', [file('/atoms/skills/foo/SKILL.md', 'SKILL.md')]),
      file('/atoms/config.json', 'config.json'),
    ]),
  ])

  it('flattens files into layers and hides archive/atoms', () => {
    const flat = flattenWorkspaceTree(tree)
    const paths = flat.map((f) => f.path)
    expect(paths).toContain('/input/raw/a.csv')
    expect(paths).toContain('/products/reports/r.md')
    expect(paths).toContain('/ATOMS.md')
    expect(paths).not.toContain('/atoms/config.json')
    expect(paths).not.toContain('/archive/trash/z.md')
    expect(paths).not.toContain('/atoms/skills/foo/SKILL.md')
  })

  it('adds subtitle when basenames collide within a layer', () => {
    const flat = flattenWorkspaceTree(tree)
    const dupes = flat.filter((f) => f.displayName === 'x.csv')
    expect(dupes).toHaveLength(2)
    expect(dupes.every((f) => f.subtitle)).toBe(true)
    expect(dupes.map((f) => f.subtitle).sort()).toEqual(['lab/data', 'lab/scripts'])
  })
})

describe('buildWorkspaceView', () => {
  it('groups flat items by layer', () => {
    const tree = dir('/', [
      file('/input/raw/f.csv', 'f.csv'),
      file('/lab/a.py', 'a.py'),
      file('/products/b.md', 'b.md'),
      file('/ATOMS.md', 'ATOMS.md'),
    ])
    const view = buildWorkspaceView(tree)
    expect(view.input).toHaveLength(1)
    expect(view.process).toHaveLength(1)
    expect(view.output).toHaveLength(1)
    expect(view.atomsMd?.path).toBe('/ATOMS.md')
  })

  it('returns empty groups for null tree', () => {
    const view = buildWorkspaceView(null)
    expect(view.input).toEqual([])
    expect(view.process).toEqual([])
    expect(view.output).toEqual([])
    expect(view.atomsMd).toBeNull()
  })

  it('hides atoms scaffold so new project process layer is empty', () => {
    const tree = dir('/', [
      file('/ATOMS.md', 'ATOMS.md'),
      dir('/atoms', [
        file('/atoms/config.json', 'config.json'),
        file('/atoms/hooks/session_start.py', 'session_start.py'),
        file('/atoms/knowledge/README.md', 'README.md'),
        file('/atoms/memory/README.md', 'README.md'),
      ]),
    ])
    const view = buildWorkspaceView(tree)
    expect(view.process).toEqual([])
    expect(view.input).toEqual([])
    expect(view.output).toEqual([])
    expect(view.atomsMd?.path).toBe('/ATOMS.md')
  })
})

describe('process tree helpers', () => {
  const tree = dir('/', [
    dir('/lab', [
      file('/lab/a.py', 'a.py'),
      dir('/lab/empty', []),
      dir('/lab/scripts', [file('/lab/scripts/run.py', 'run.py')]),
    ]),
    dir('/solutions', [file('/solutions/s.py', 's.py')]),
    dir('/input', [file('/input/raw/f.csv', 'f.csv')]),
    file('/notes.txt', 'notes.txt'),
    dir('/products', [file('/products/out.md', 'out.md')]),
  ])

  it('prunes directories with no files', () => {
    const lab = findTreeSubtree(tree, '/lab')
    const pruned = pruneEmptyDirs(lab!)
    expect(pruned?.children?.map((c) => c.path).sort()).toEqual(['/lab/a.py', '/lab/scripts'])
  })

  it('builds process roots from lab/solutions children without mount folders', () => {
    const roots = extractProcessTreeRoots(tree)
    expect(roots.map((r) => r.path)).toEqual(['/lab/a.py', '/lab/scripts', '/solutions/s.py', '/notes.txt'])
    expect(roots.flatMap((r) => collectTreeFilePaths(r))).toEqual([
      '/lab/a.py',
      '/lab/scripts/run.py',
      '/solutions/s.py',
      '/notes.txt',
    ])
  })

  it('omits empty lab directory entirely', () => {
    const emptyLab = dir('/', [dir('/lab', [dir('/lab/empty', [])])])
    expect(extractProcessTreeRoots(emptyLab)).toEqual([])
  })
})

describe('resolveMentionNodeKind', () => {
  const tree = dir('/', [
    dir('/input', [
      dir('/input/raw', [
        file('/input/raw/a.csv', 'a.csv'),
        dir('/input/raw/data', [file('/input/raw/data/b.csv', 'b.csv')]),
      ]),
    ]),
  ])

  it('distinguishes folder and file mentions', () => {
    expect(resolveMentionNodeKind('input/raw/data', tree)).toBe('dir')
    expect(resolveMentionNodeKind('input/raw/a.csv', tree)).toBe('file')
    expect(resolveMentionNodeKind('input/raw/missing', tree)).toBe('unknown')
  })

  it('treats trailing slash paths as directories without tree lookup', () => {
    expect(resolveMentionNodeKind('products/guides/', null)).toBe('dir')
    expect(resolveMentionNodeKind('lab/diagrams/', null)).toBe('dir')
  })
})

describe('isWorkspaceDirectoryPath', () => {
  const tree = dir('/', [
    dir('/products', [
      dir('/products/guides', []),
      file('/products/report.md', 'report.md'),
    ]),
  ])

  it('detects directories by trailing slash or tree node', () => {
    expect(isWorkspaceDirectoryPath('products/guides/', null)).toBe(true)
    expect(isWorkspaceDirectoryPath('products/guides', tree)).toBe(true)
    expect(isWorkspaceDirectoryPath('products/report.md', tree)).toBe(false)
  })
})

describe('isPathInSelection', () => {
  const tree = dir('/', [
    dir('/input', [
      dir('/input/raw', [
        file('/input/raw/a.csv', 'a.csv'),
        dir('/input/raw/data', [file('/input/raw/data/b.csv', 'b.csv')]),
      ]),
    ]),
  ])

  it('matches files under a selected folder', () => {
    const selected = new Set(['/input/raw/data'])
    expect(isPathInSelection('/input/raw/data/b.csv', selected, tree)).toBe(true)
    expect(isPathInSelection('/input/raw/a.csv', selected, tree)).toBe(false)
    expect(isPathInSelection('/input/raw/data', selected, tree)).toBe(true)
  })
})

describe('archive trash subtree helpers', () => {
  const tree = dir('/', [
    dir('/archive', [
      dir('/archive/trash', [
        file('/archive/trash/old.md', 'old.md'),
        dir('/archive/trash/empty', []),
      ]),
    ]),
  ])

  it('extracts pruned archive/trash subtree', () => {
    const archive = extractArchiveTrashSubtree(tree)
    expect(archive?.path).toBe('/archive/trash')
    expect(archive?.children?.map((c) => c.path)).toEqual(['/archive/trash/old.md'])
  })

  it('returns null when archive/trash has no files', () => {
    const empty = dir('/', [dir('/archive', [dir('/archive/trash', [dir('/archive/trash/empty', [])])])])
    expect(extractArchiveTrashSubtree(empty)).toBeNull()
  })
})

describe('products subtree helpers', () => {
  const tree = dir('/', [
    dir('/products', [
      file('/products/out.md', 'out.md'),
      dir('/products/empty', []),
      dir('/products/reports', [file('/products/reports/r.pdf', 'r.pdf')]),
    ]),
  ])

  it('extracts pruned products subtree', () => {
    const products = extractProductsSubtree(tree)
    expect(products?.path).toBe('/products')
    expect(products?.children?.map((c) => c.path).sort()).toEqual(['/products/out.md', '/products/reports'])
  })

  it('returns null when products has no files', () => {
    const empty = dir('/', [dir('/products', [dir('/products/empty', [])])])
    expect(extractProductsSubtree(empty)).toBeNull()
  })
})

describe('input subtree helpers', () => {
  const tree = dir('/', [
    dir('/input', [
      dir('/input/raw', [
        file('/input/raw/a.csv', 'a.csv'),
        dir('/input/raw/data', [file('/input/raw/data/b.csv', 'b.csv')]),
      ]),
      dir('/input/feishu', [file('/input/feishu/doc.docx', 'doc.docx')]),
      file('/input/meta.json', 'meta.json'),
    ]),
    file('/lab/x.py', 'x.py'),
  ])

  it('finds full input subtree with raw and feishu', () => {
    const input = extractInputSubtree(tree)
    expect(input?.path).toBe('/input')
    expect(input?.children?.map((c) => c.path).sort()).toEqual([
      '/input/feishu',
      '/input/meta.json',
      '/input/raw',
    ])
    expect(collectTreeFilePaths(input)).toEqual([
      '/input/raw/a.csv',
      '/input/raw/data/b.csv',
      '/input/feishu/doc.docx',
      '/input/meta.json',
    ])
  })

  it('finds input/feishu subtree', () => {
    const feishu = extractInputFeishuSubtree(tree)
    expect(feishu?.path).toBe('/input/feishu')
    expect(feishu?.children?.map((c) => c.path)).toEqual(['/input/feishu/doc.docx'])
  })

  it('counts input layer files from raw and feishu only', () => {
    const raw = extractInputRawSubtree(tree)
    const feishu = extractInputFeishuSubtree(tree)
    expect(countInputLayerFiles(raw, feishu)).toBe(3)
  })

  it('finds input/raw subtree', () => {
    const raw = extractInputRawSubtree(tree)
    expect(raw?.path).toBe('/input/raw')
    expect(raw?.children?.map((c) => c.path).sort()).toEqual(['/input/raw/a.csv', '/input/raw/data'])
  })

  it('collects file paths in tree order', () => {
    const raw = findTreeSubtree(tree, '/input/raw')
    expect(collectTreeFilePaths(raw)).toEqual(['/input/raw/a.csv', '/input/raw/data/b.csv'])
    expect(countTreeFiles(raw)).toBe(2)
  })
})

describe('visibleFlatFilePaths', () => {
  const workspaceTree = dir('/', [
    dir('/input', [
      dir('/input/raw', [
        file('/input/raw/a.csv', 'a.csv'),
        dir('/input/raw/data', [file('/input/raw/data/b.csv', 'b.csv')]),
      ]),
      dir('/input/feishu', [file('/input/feishu/doc.docx', 'doc.docx')]),
    ]),
  ])
  const inputRawTree = extractInputRawSubtree(workspaceTree)
  const inputFeishuTree = extractInputFeishuSubtree(workspaceTree)
  const processRoots = extractProcessTreeRoots(dir('/', [
    dir('/lab', [file('/lab/b.py', 'b.py')]),
    file('/notes.txt', 'notes.txt'),
  ]))
  const productsTree = extractProductsSubtree(dir('/', [
    dir('/products', [file('/products/c.md', 'c.md')]),
  ]))

  it('respects layer open state', () => {
    const items = groupByLayer([
      { layer: 'atoms_md', displayName: 'ATOMS.md', path: '/ATOMS.md' },
      { layer: 'input', displayName: 'a.csv', path: '/input/raw/a.csv' },
      { layer: 'process', displayName: 'b.py', path: '/lab/b.py' },
    ])
    const view = {
      input: items.input,
      process: items.process,
      output: items.output,
      atomsMd: items.atomsMd,
    }
    const open = { ...DEFAULT_LAYER_OPEN, process: false }
    expect(visibleFlatFilePaths(view, open, inputRawTree, inputFeishuTree)).toEqual([
      '/input/feishu/doc.docx',
      '/input/raw/a.csv',
      '/input/raw/data/b.csv',
      '/ATOMS.md',
    ])
  })

  it('orders paths as project files then advanced content', () => {
    const items = groupByLayer([
      { layer: 'atoms_md', displayName: 'ATOMS.md', path: '/ATOMS.md' },
      { layer: 'input', displayName: 'a.csv', path: '/input/raw/a.csv' },
      { layer: 'process', displayName: 'b.py', path: '/lab/b.py' },
      { layer: 'output', displayName: 'c.md', path: '/products/c.md' },
    ])
    const view = {
      input: items.input,
      process: items.process,
      output: items.output,
      atomsMd: items.atomsMd,
    }
    expect(visibleFlatFilePaths(view, DEFAULT_LAYER_OPEN, inputRawTree, inputFeishuTree, processRoots, productsTree)).toEqual([
      '/input/feishu/doc.docx',
      '/input/raw/a.csv',
      '/input/raw/data/b.csv',
      '/lab/b.py',
      '/notes.txt',
      '/products/c.md',
      '/ATOMS.md',
    ])
  })
})
