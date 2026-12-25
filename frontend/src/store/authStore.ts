import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { authApi } from '../services/api'
import { queryClient } from '../services/queryClient'
import { forgetOriginals } from '../evidence/originals'

interface User {
  id: string
  email: string
  full_name?: string
  role: string
  documents_processed: number
  queries_made: number
  ai_tokens_used: number
  is_demo: boolean
}

interface TokenPair {
  access_token: string
  refresh_token: string
}

interface AuthState {
  user: User | null
  isAuthenticated: boolean
  isLoading: boolean
  login: (email: string, password: string) => Promise<void>
  register: (email: string, password: string, fullName?: string) => Promise<void>
  loginAsDemo: (signal?: AbortSignal) => Promise<void>
  logout: () => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => {
      let attempt = 0

      async function authenticate(request: Promise<{ data: TokenPair }>, signal?: AbortSignal) {
        const id = ++attempt
        const previousLogin = localStorage.getItem('login_id')
        set({ isLoading: true })
        try {
          const { data } = await request
          const { data: user } = await authApi.me(data.access_token, signal)
          if (id !== attempt || signal?.aborted || previousLogin !== localStorage.getItem('login_id')) {
            throw new DOMException('Sign-in canceled', 'AbortError')
          }
          queryClient.clear()
          forgetOriginals()
          localStorage.setItem('access_token', data.access_token)
          localStorage.setItem('refresh_token', data.refresh_token)
          set({ user, isAuthenticated: true, isLoading: false })
          localStorage.setItem('login_id', crypto.getRandomValues(new Uint32Array(4)).join('-'))
        } catch (err) {
          if (id === attempt && previousLogin === localStorage.getItem('login_id')) set({ isLoading: false })
          throw err
        }
      }

      return {
        user: null,
        isAuthenticated: false,
        isLoading: false,
        login: (email, password) => authenticate(authApi.login(email, password)),
        register: (email, password, fullName) => authenticate(authApi.register(email, password, fullName)),
        loginAsDemo: signal => authenticate(authApi.loginDemo(signal), signal),
        logout: () => {
          attempt++
          const token = localStorage.getItem('refresh_token')
          if (token) void authApi.logout(token).catch(() => console.warn('Could not revoke the remote session'))
          queryClient.clear()
          forgetOriginals()
          localStorage.removeItem('access_token')
          localStorage.removeItem('refresh_token')
          set({ user: null, isAuthenticated: false, isLoading: false })
          localStorage.removeItem('login_id')
        },
      }
    },
    {
      name: 'auth-storage',
      partialize: (state) => ({ user: state.user, isAuthenticated: state.isAuthenticated }),
    }
  )
)
