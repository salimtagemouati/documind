import { fireEvent, render, screen } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { queryClient } from './services/queryClient'
import { useAuthStore } from './store/authStore'
import App from './App'

vi.mock('./services/api', () => ({
  documentsApi: { list: async () => ({ data: { items: [], page: 1, pages: 0 } }) },
  analyticsApi: { myStats: async () => ({ data: null }) },
  billingApi: { getStatus: async () => ({ data: { is_pro: false } }) },
}))

function openWorkspace(path: string, demo: boolean) {
  window.history.replaceState(null, '', path)
  useAuthStore.setState({ isAuthenticated: true, user: {
    id: 'example', email: 'reader@example.com', role: 'user', is_demo: demo,
    documents_processed: 0, queries_made: 0, ai_tokens_used: 0,
  } })
  render(<App />)
}

afterEach(() => {
  queryClient.clear()
  useAuthStore.setState({ isAuthenticated: false, user: null })
  localStorage.clear()
})

it('opens registration from a demo session and allows returning without a second login', async () => {
  openWorkspace('/dashboard', true)
  fireEvent.click(screen.getByText('Create a workspace'))
  expect(await screen.findByText('Create Account')).toBeVisible()
  fireEvent.click(screen.getByText('Back to sample library'))
  expect(await screen.findByText('Create a workspace')).toBeVisible()
  expect(useAuthStore.getState().user?.is_demo).toBe(true)
})

it('does not replace a personal workspace when opening a demo link', async () => {
  openWorkspace('/demo', false)
  expect(await screen.findByText('Billing')).toBeVisible()
  expect(window.location.pathname).toBe('/dashboard')
})
