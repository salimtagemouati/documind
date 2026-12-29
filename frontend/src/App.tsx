import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { QueryClientProvider } from '@tanstack/react-query'
import { Toaster } from 'react-hot-toast'
import { useAuthStore } from './store/authStore'
import { queryClient } from './services/queryClient'
import LandingPage from './pages/LandingPage'
import AuthPage from './pages/AuthPage'
import Dashboard from './pages/Dashboard'
import DemoPage from './pages/DemoPage'
import OrganizationPage from './pages/OrganizationPage'
import AuditPage from './pages/AuditPage'
import EvaluationPage from './pages/EvaluationPage'

function PrivateRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated } = useAuthStore()
  return isAuthenticated ? <>{children}</> : <Navigate to="/login" replace />
}

function PublicRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, user } = useAuthStore()
  return isAuthenticated && !user?.is_demo ? <Navigate to="/dashboard" replace /> : <>{children}</>
}

/**
 * The landing page and the demo belong to the public site, so a private build starts at sign-in.
 * This is settled at build time because the server's status needs a signed-in user. The mode shown
 * in the interface still comes from the server only.
 */
function PublicSite({ children }: { children: React.ReactNode }) {
  return import.meta.env.VITE_PRIVATE_SITE === 'true' ? <Navigate to="/login" replace /> : <>{children}</>
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route path="/" element={<PublicSite><LandingPage /></PublicSite>} />
          <Route path="/demo" element={<PublicSite><PublicRoute><DemoPage /></PublicRoute></PublicSite>} />
          <Route path="/login" element={<PublicRoute><AuthPage mode="login" /></PublicRoute>} />
          <Route path="/register" element={<PublicRoute><AuthPage mode="register" /></PublicRoute>} />
          <Route path="/dashboard" element={<PrivateRoute><Dashboard /></PrivateRoute>} />
          <Route path="/organization" element={<PrivateRoute><OrganizationPage /></PrivateRoute>} />
          <Route path="/audit" element={<PrivateRoute><AuditPage /></PrivateRoute>} />
          <Route path="/evaluation" element={<PrivateRoute><EvaluationPage /></PrivateRoute>} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
      <Toaster
        position="bottom-right"
        toastOptions={{
          duration: 5000,
          style: { background: 'var(--ink)', color: '#fff', borderRadius: 5, fontSize: '0.9375rem', maxWidth: 420 },
          success: { iconTheme: { primary: '#fff', secondary: '#14181b' } },
          error: { iconTheme: { primary: '#ff9d94', secondary: '#14181b' } },
        }}
      />
    </QueryClientProvider>
  )
}
