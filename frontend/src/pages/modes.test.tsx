import { screen, waitFor } from '@testing-library/react'
import { Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { documentsApi, organizationsApi, systemApi } from '../services/api'
import { renderPage, systemStatus } from '../test/private'
import type { Mode } from '../types'
import Dashboard from './Dashboard'
import OrganizationPage from './OrganizationPage'

const toast = vi.hoisted(() => vi.fn())
vi.mock('react-hot-toast', () => ({ default: Object.assign(toast, { error: toast, success: toast }) }))
vi.mock('../services/api', () => ({
  systemApi: { status: vi.fn() }, organizationsApi: { list: vi.fn(), members: vi.fn() }, documentsApi: { list: vi.fn() },
  analyticsApi: { myStats: async () => ({ data: null }) }, queryApi: {},
}))
vi.mock('../store/authStore', () => ({ useAuthStore: () => ({ user: { id: 'u1', is_demo: false } }) }))

const file = { id: 'd1', filename: 'lease.pdf', file_type: 'pdf', file_size_bytes: 1, status: 'ready', chunk_count: 1, token_count: 1,
  created_at: '2026-12-01', organization_id: null, owner_user_id: 'u1', permissions: ['read', 'query', 'manage', 'delete', 'share'] }

const open = (path: string) => renderPage(<Routes>
  <Route path="/dashboard" element={<Dashboard />} />
  <Route path="/organization" element={<OrganizationPage />} />
</Routes>, path)

beforeEach(() => {
  vi.mocked(documentsApi.list).mockResolvedValue({ data: { items: [file], page: 1, pages: 1, total: 1 } } as never)
  vi.mocked(organizationsApi.list).mockResolvedValue({ data: [{ id: 'o1', name: 'Northgate', role: 'owner' }, { id: 'o2', name: 'Harbour', role: 'member' }] } as never)
})
afterEach(() => localStorage.clear())

it.each<Mode>(['demo', 'cloud'])('keeps organizations, sharing, audit and evaluation out of %s mode', async mode => {
  vi.mocked(systemApi.status).mockResolvedValue({ data: systemStatus(mode) } as never)
  open('/organization')
  // A typed address leads back to the documents.
  expect(await screen.findByText('Choose a file to ask about')).toBeVisible()
  expect(screen.getByRole('button', { name: new RegExp(`^${mode}$`, 'i') })).toBeVisible()
  expect(screen.queryByRole('navigation', { name: 'Workspace' })).toBeNull()
  expect(screen.queryByText('Only you')).toBeNull()
  expect(screen.queryByText('Add the next file to')).toBeNull()
  expect(organizationsApi.list).not.toHaveBeenCalled()
  expect(toast).not.toHaveBeenCalled()
})

it('stays quiet and hides them when the server has no status at all', async () => {
  vi.mocked(systemApi.status).mockRejectedValue(new Error('404'))
  open('/dashboard')
  expect(await screen.findByRole('button', { name: 'Mode unknown' })).toBeVisible()
  await waitFor(() => expect(screen.getByLabelText('Compare lease.pdf')).toBeVisible())
  expect(screen.queryByRole('navigation', { name: 'Workspace' })).toBeNull()
  expect(organizationsApi.list).not.toHaveBeenCalled()
  expect(toast).not.toHaveBeenCalled()
})

it('offers them in private mode, with a switcher and personal uploads by default', async () => {
  vi.mocked(systemApi.status).mockResolvedValue({ data: systemStatus('private') } as never)
  open('/dashboard')
  expect(await screen.findByLabelText('Organization')).toHaveValue('o1')
  expect(screen.getByRole('link', { name: 'Audit log' })).toBeVisible()
  expect(await screen.findByText('Only you')).toBeVisible()
  expect(screen.getByRole('radio', { name: /Personal/ })).toBeChecked()
})
