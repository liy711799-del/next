import { Navigate, Route, Routes, useLocation } from 'react-router-dom'

import { AnimatePresence, LayoutGroup } from 'framer-motion'

import { AtomicBackground } from '@/components/layout/AtomicBackground'
import { MessageHost } from '@/components/message'
import { ChatLegacyRedirect } from '@/components/ChatLegacyRedirect'
import { ErrorBoundary } from '@/components/ErrorBoundary'
import { ChatPage } from '@/pages/ChatPage'
import { HomePage } from '@/pages/HomePage'
import { LoginPage } from '@/pages/LoginPage'
import { FeishuCallback } from '@/pages/FeishuCallback'
import { AdminUsersPage } from '@/pages/AdminUsersPage'
import { PreviewPage } from '@/pages/PreviewPage'
import { SettingsPage } from '@/pages/SettingsPage'
import { ThemeProvider } from '@/context/ThemeContext'
import { useAuth } from '@/store/auth'

function RequireAuth({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="relative z-10 min-h-screen" />
  if (!user) return <Navigate to="/login" replace />
  return <>{children}</>
}

function RequireAdmin({ children }: { children: React.ReactNode }) {
  const { user, loading } = useAuth()
  if (loading) return <div className="relative z-10 min-h-screen" />
  if (!user) return <Navigate to="/login" replace />
  if (!user.is_admin) return <Navigate to="/" replace />
  return <>{children}</>
}

export default function App() {
  const location = useLocation()
  return (
    <ThemeProvider>
      <LayoutGroup id="atoms">
        <MessageHost />
        <AtomicBackground />
        <ErrorBoundary>
          <AnimatePresence mode="sync">
            <Routes location={location}>
              <Route path="/login" element={<LoginPage />} />
              <Route path="/login/callback" element={<FeishuCallback />} />
              <Route path="/settings" element={<SettingsPage />} />
              <Route
                path="/"
                element={
                  <RequireAuth>
                    <HomePage />
                  </RequireAuth>
                }
              />
              <Route
                path="/chat/:projectId/:runId"
                element={
                  <RequireAuth>
                    <ChatPage />
                  </RequireAuth>
                }
              />
              <Route
                path="/chat/:runId"
                element={
                  <RequireAuth>
                    <ChatLegacyRedirect />
                  </RequireAuth>
                }
              />
              <Route
                path="/preview"
                element={
                  <RequireAuth>
                    <PreviewPage />
                  </RequireAuth>
                }
              />
              <Route
                path="/admin/users"
                element={
                  <RequireAdmin>
                    <AdminUsersPage />
                  </RequireAdmin>
                }
              />
            </Routes>
          </AnimatePresence>
        </ErrorBoundary>
      </LayoutGroup>
    </ThemeProvider>
  )
}


