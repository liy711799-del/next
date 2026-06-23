import React from 'react'
import ReactDOM from 'react-dom/client'
import { BrowserRouter } from 'react-router-dom'

import App from '@/App'
import { AuthProvider } from '@/store/auth'
import { initAnalytics } from '@/utils/analytics'
import { initErrorReporter } from '@/utils/errorReporter'
import { initTraceSdk } from '@/utils/trace'

import '@/styles/globals.css'
import 'katex/dist/katex.min.css'

initAnalytics()
initTraceSdk()
initErrorReporter()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <AuthProvider>
        <App />
      </AuthProvider>
    </BrowserRouter>
  </React.StrictMode>,
)


