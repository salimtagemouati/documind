import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { documentsApi, organizationsApi } from '../services/api'
import { apiError, renderPage } from '../test/private'
import ShareDialog from './ShareDialog'

vi.mock('../services/api', async importOriginal => ({
  getApiErrorMessage: (await importOriginal<typeof import('../services/api')>()).getApiErrorMessage,
  documentsApi: { access: vi.fn(), grant: vi.fn(), revoke: vi.fn() },
  organizationsApi: { members: vi.fn(), groups: vi.fn() },
}))

const doc = { id: 'd1', filename: 'lease.pdf', file_type: 'pdf', file_size_bytes: 1, status: 'ready', chunk_count: 1, token_count: 1,
  created_at: '2026-12-01', organization_id: 'o1', permissions: ['read', 'query', 'share'] as never }
const grant = { id: 'g1', grantee_type: 'user', grantee_id: 'u2', grantee_name: 'Ilya Brandt', permission: 'query', created_at: '2026-12-01' }

beforeEach(() => {
  vi.mocked(documentsApi.access).mockResolvedValue({ data: { can_share: true, owner: { user_id: 'u1', email: 'mara@lab.example' }, grants: [grant] } } as never)
  vi.mocked(organizationsApi.members).mockResolvedValue({ data: [
    { user_id: 'u1', email: 'mara@lab.example', role: 'owner' }, { user_id: 'u2', email: 'ilya@lab.example', full_name: 'Ilya Brandt', role: 'admin' },
    { user_id: 'u3', email: 'sun@lab.example', role: 'member' }] } as never)
  vi.mocked(organizationsApi.groups).mockResolvedValue({ data: [{ id: 'gr1', name: 'Procurement', member_count: 2 }] } as never)
})

it('gives a group the chosen permissions and offers only those the caller holds', async () => {
  vi.mocked(documentsApi.grant).mockResolvedValue({} as never)
  renderPage(<ShareDialog doc={doc} onClose={vi.fn()} />)
  await screen.findByRole('option', { name: 'Procurement (2)' })
  expect(screen.queryByRole('option', { name: /mara/ })).toBeNull()
  expect(screen.getByRole('checkbox', { name: /Delete it/ })).toBeDisabled()
  fireEvent.change(screen.getByLabelText('Person or group'), { target: { value: 'group:gr1' } })
  fireEvent.click(screen.getByRole('checkbox', { name: /Share it/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Give access' }))
  await waitFor(() => expect(documentsApi.grant).toHaveBeenCalledWith('d1', 'group', 'gr1', ['query', 'share']))
  expect(await screen.findByText('Access given.')).toBeVisible()
})

it('removes one permission and shows a refusal without closing', async () => {
  vi.mocked(documentsApi.revoke).mockRejectedValueOnce(apiError(403, 'Not allowed')).mockResolvedValue({} as never)
  renderPage(<ShareDialog doc={doc} onClose={vi.fn()} />)
  const remove = await screen.findByRole('button', { name: 'Remove “Ask questions” from Ilya Brandt' })
  fireEvent.click(remove)
  expect(await screen.findByRole('alert')).toHaveTextContent('Not allowed')
  fireEvent.click(remove)
  expect(await screen.findByText('Ilya Brandt no longer has “Ask questions”.')).toBeVisible()
  expect(documentsApi.revoke).toHaveBeenCalledWith('d1', 'g1')
})

it('explains who to ask when the caller cannot share', async () => {
  vi.mocked(documentsApi.access).mockRejectedValue(apiError(403, 'x'))
  renderPage(<ShareDialog doc={doc} onClose={vi.fn()} />)
  const dialog = screen.getByRole('dialog', { name: 'Share this file' })
  expect(await within(dialog).findByText('You can’t change who sees this file')).toBeVisible()
  expect(within(dialog).queryByRole('button', { name: 'Give access' })).toBeNull()
  expect(organizationsApi.members).not.toHaveBeenCalled()
})
