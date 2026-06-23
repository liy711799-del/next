import { describe, expect, it } from 'vitest'
import { getUploadRelativePath } from '../file-traversal'

function makeFile(overrides: Partial<File> & { path?: string } = {}): File {
  const file = new File(['x'], overrides.name ?? 'data.csv', {
    lastModified: overrides.lastModified ?? 0,
  })
  if (overrides.webkitRelativePath) {
    Object.defineProperty(file, 'webkitRelativePath', {
      value: overrides.webkitRelativePath,
      configurable: true,
    })
  }
  if (overrides.path) {
    Object.defineProperty(file, 'path', {
      value: overrides.path,
      writable: true,
      configurable: true,
    })
  }
  return file
}

describe('getUploadRelativePath', () => {
  it('prefers webkitRelativePath over Electron absolute path', () => {
    const file = makeFile({
      webkitRelativePath: 'my-folder/sub/data.csv',
      path: '/Users/me/Documents/my-folder/sub/data.csv',
    })
    expect(getUploadRelativePath(file)).toBe('my-folder/sub/data.csv')
  })

  it('uses scanFiles relative path when webkitRelativePath is empty', () => {
    const file = makeFile({ path: 'my-folder/sub/data.csv' })
    expect(getUploadRelativePath(file)).toBe('my-folder/sub/data.csv')
  })

  it('falls back to filename and ignores absolute paths', () => {
    const file = makeFile({ path: '/Users/me/Documents/data.csv' })
    expect(getUploadRelativePath(file)).toBe('data.csv')
  })

  it('ignores Windows absolute paths', () => {
    const file = makeFile({ path: 'C:\\Users\\me\\Documents\\data.csv' })
    expect(getUploadRelativePath(file)).toBe('data.csv')
  })

  it('falls back to filename on plain browser File', () => {
    const file = makeFile()
    expect(getUploadRelativePath(file)).toBe('data.csv')
  })
})
