import { Component, type ErrorInfo, type ReactNode } from 'react'

import { reportRenderError } from '@/utils/errorReporter'

type Props = {
  children: ReactNode
}

type State = {
  hasError: boolean
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false }

  static getDerivedStateFromError(): State {
    return { hasError: true }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    reportRenderError(error, {
      componentStack: info.componentStack,
      source: 'ErrorBoundary.componentDidCatch',
    })
  }

  render(): ReactNode {
    if (this.state.hasError) {
      return (
        <div className="relative z-10 flex min-h-screen items-center justify-center px-6">
          <div className="max-w-md rounded-2xl border border-border/60 bg-background/85 p-6 text-center shadow-2xl backdrop-blur-xl">
            <h1 className="text-base font-semibold text-foreground">页面出现异常</h1>
            <p className="mt-2 text-sm text-muted-foreground">前端错误已记录，请刷新页面后重试。</p>
            <button
              type="button"
              onClick={() => window.location.reload()}
              className="mt-5 rounded-lg bg-emerald-500 px-4 py-2 text-sm font-medium text-white transition-opacity hover:opacity-90"
            >
              刷新页面
            </button>
          </div>
        </div>
      )
    }

    return this.props.children
  }
}
