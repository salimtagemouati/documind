import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { beforeEach, expect, it, vi } from 'vitest'
import { billingApi } from '../services/api'
import BillingPage from './BillingPage'

const auth = vi.hoisted(() => ({ user: { is_demo: false }, logout: vi.fn() }))
vi.mock('../store/authStore', () => ({ useAuthStore: () => auth }))
vi.mock('../services/api', () => ({
  billingApi: { getStatus: vi.fn(), getConfig: vi.fn(), sync: vi.fn() },
}))

const status = {
  is_pro: false, has_subscription: false, status: 'inactive',
  limits: { documents: { used: 2, limit: 6 }, queries_per_day: { used: 4, limit: 25 } },
}

function openBilling() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(<MemoryRouter initialEntries={['/billing?status=success']}>
    <QueryClientProvider client={client}><BillingPage /></QueryClientProvider>
  </MemoryRouter>)
}

beforeEach(() => {
  vi.clearAllMocks()
  auth.user.is_demo = false
  vi.mocked(billingApi.getConfig).mockResolvedValue({ data: { payments_enabled: true } } as never)
  vi.mocked(billingApi.getStatus).mockResolvedValue({ data: status } as never)
})

it('waits for server confirmation after redirect and refreshes the actual plan', async () => {
  vi.mocked(billingApi.sync).mockResolvedValue({ data: { ...status, is_pro: true, has_subscription: true } } as never)
  openBilling()
  expect(await screen.findByText('Free plan')).toBeVisible()
  expect(screen.getByText('2 of 6')).toBeVisible()
  expect(screen.queryByText('Pro plan')).toBeNull()
  fireEvent.click(await screen.findByText('Refresh plan'))
  expect(await screen.findByText('Pro plan')).toBeVisible()
  expect(screen.getByText('Manage subscription')).toBeEnabled()
})

it('keeps the demo separate from billing even with a checkout return URL', () => {
  auth.user.is_demo = true
  openBilling()
  expect(screen.getByText('Read-only demo')).toBeVisible()
  expect(billingApi.getStatus).not.toHaveBeenCalled()
  expect(billingApi.getConfig).not.toHaveBeenCalled()
})

it('offers a retry instead of assigning a free plan on an API error', async () => {
  vi.mocked(billingApi.getStatus).mockRejectedValueOnce(new Error())
  openBilling()
  fireEvent.click(await screen.findByText('Try again'))
  expect(await screen.findByText('Free plan')).toBeVisible()
})
