import { fireEvent, screen, waitFor } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { saveBlob } from '../evidence/originals'
import { organizationsApi, systemApi } from '../services/api'
import { renderPage, systemStatus } from '../test/private'
import AuditPage from './AuditPage'

vi.mock('../services/api', async importOriginal => ({
  getApiErrorMessage: (await importOriginal<typeof import('../services/api')>()).getApiErrorMessage,
  systemApi: { status: vi.fn() },
  organizationsApi: { list: vi.fn(), members: vi.fn(), audit: vi.fn(), auditCsv: vi.fn() },
}))
vi.mock('../evidence/originals', () => ({ saveBlob: vi.fn() }))
vi.mock('../store/authStore', () => ({ useAuthStore: () => ({ user: { id: 'u1', is_demo: false } }) }))

const event = (id: string, action: string) => ({ id, occurred_at: '2026-12-01T10:00:00Z', actor_user_id: 'u1', action, outcome: 'success', resource_type: 'document', resource_id: id })
const as = (role: string) => vi.mocked(organizationsApi.list).mockResolvedValue({ data: [{ id: 'o1', name: 'Northgate', role }] } as never)

beforeEach(() => {
  vi.mocked(systemApi.status).mockResolvedValue({ data: systemStatus('private') } as never)
  vi.mocked(organizationsApi.members).mockResolvedValue({ data: [{ user_id: 'u1', email: 'mara@lab.example', role: 'auditor' }] } as never)
  vi.mocked(organizationsApi.audit).mockImplementation(async (_, filters, cursor) => ({ data:
    filters.action ? { items: [event('c', filters.action)], next_cursor: null }
      : cursor === 'next' ? { items: [event('b', 'document.delete')], next_cursor: null }
      : { items: [event('a', 'document.upload')], next_cursor: 'next' } }) as never)
})

it('pages by cursor, starts over when a filter changes, and exports the same filter', async () => {
  as('auditor')
  renderPage(<AuditPage />)
  expect(await screen.findByRole('cell', { name: 'Uploaded a file' })).toBeVisible()
  fireEvent.click(screen.getByRole('button', { name: 'Load older events' }))
  expect(await screen.findByRole('cell', { name: 'Deleted a file' })).toBeVisible()
  expect(screen.getByRole('cell', { name: 'Uploaded a file' })).toBeVisible()
  expect(organizationsApi.audit).toHaveBeenLastCalledWith('o1', expect.anything(), 'next')
  expect(screen.queryByRole('button', { name: 'Load older events' })).toBeNull()

  fireEvent.change(screen.getByLabelText('Action'), { target: { value: 'access.denied' } })
  expect(await screen.findByRole('cell', { name: 'Was refused access' })).toBeVisible()
  expect(organizationsApi.audit).toHaveBeenLastCalledWith('o1', expect.objectContaining({ action: 'access.denied' }), undefined)
  expect(screen.queryByRole('cell', { name: 'Uploaded a file' })).toBeNull()

  const file = new Blob(['x'])
  vi.mocked(organizationsApi.auditCsv).mockResolvedValue({ data: file } as never)
  fireEvent.click(screen.getByRole('button', { name: 'Export CSV' }))
  await waitFor(() => expect(saveBlob).toHaveBeenCalledWith(file, expect.stringMatching(/^audit-.*\.csv$/)))
  expect(organizationsApi.auditCsv).toHaveBeenCalledWith('o1', expect.objectContaining({ action: 'access.denied' }))
})

it('covers the whole end day in the reader’s time zone', async () => {
  as('owner')
  renderPage(<AuditPage />)
  fireEvent.change(await screen.findByLabelText('From'), { target: { value: '2026-12-01' } })
  fireEvent.change(screen.getByLabelText('To'), { target: { value: '2026-12-01' } })
  await waitFor(() => expect(organizationsApi.audit).toHaveBeenLastCalledWith('o1', expect.objectContaining({
    from: new Date(2026, 11, 1).toISOString(), to: new Date(2026, 11, 2).toISOString() }), undefined))
})

it('does not request events for a member', async () => {
  as('member')
  renderPage(<AuditPage />)
  expect(await screen.findByText(/Only owners, admins and auditors of Northgate/)).toBeVisible()
  expect(organizationsApi.audit).not.toHaveBeenCalled()
})
