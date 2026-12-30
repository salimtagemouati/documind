import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { organizationsApi, systemApi } from '../services/api'
import { apiError, renderPage, systemStatus } from '../test/private'
import OrganizationPage from './OrganizationPage'

vi.mock('../services/api', async importOriginal => ({
  getApiErrorMessage: (await importOriginal<typeof import('../services/api')>()).getApiErrorMessage,
  systemApi: { status: vi.fn() },
  organizationsApi: { list: vi.fn(), members: vi.fn(), addMember: vi.fn(), setRole: vi.fn(), removeMember: vi.fn(), groups: vi.fn(), deleteGroup: vi.fn() },
}))
vi.mock('../store/authStore', () => ({ useAuthStore: () => ({ user: { id: 'u1', email: 'mara@lab.example', is_demo: false } }) }))

const as = (role: string) => vi.mocked(organizationsApi.list).mockResolvedValue({ data: [{ id: 'o1', name: 'Northgate', role }] } as never)

beforeEach(() => {
  vi.mocked(systemApi.status).mockResolvedValue({ data: systemStatus('private') } as never)
  vi.mocked(organizationsApi.members).mockResolvedValue({ data: [
    { user_id: 'u1', email: 'mara@lab.example', full_name: 'Mara Okafor', role: 'owner' }, { user_id: 'u2', email: 'ilya@lab.example', role: 'member' }] } as never)
})

it('adds a person, and says that administrators do not see files', async () => {
  as('owner')
  vi.mocked(organizationsApi.addMember).mockResolvedValue({} as never)
  renderPage(<OrganizationPage />)
  expect(await screen.findByText(/doesn’t open anyone’s files/)).toBeVisible()
  fireEvent.change(screen.getByLabelText('Add a person by email'), { target: { value: 'sun@lab.example' } })
  fireEvent.change(screen.getByLabelText('Role'), { target: { value: 'auditor' } })
  fireEvent.click(screen.getByRole('button', { name: 'Add person' }))
  await waitFor(() => expect(organizationsApi.addMember).toHaveBeenCalledWith('o1', 'sun@lab.example', 'auditor'))
  expect(await screen.findByText('sun@lab.example added.')).toBeVisible()
})

it('asks before removing someone', async () => {
  as('owner')
  vi.mocked(organizationsApi.removeMember).mockResolvedValue({} as never)
  renderPage(<OrganizationPage />)
  fireEvent.click(await screen.findByRole('button', { name: 'Remove ilya@lab.example' }))
  const dialog = screen.getByRole('dialog')
  expect(dialog).toHaveTextContent('They lose access to every file in Northgate')
  fireEvent.click(within(dialog).getByRole('button', { name: 'Cancel' }))
  expect(organizationsApi.removeMember).not.toHaveBeenCalled()
  fireEvent.click(screen.getByRole('button', { name: 'Remove ilya@lab.example' }))
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Remove' }))
  expect(await screen.findByText('ilya@lab.example removed.')).toBeVisible()
  expect(organizationsApi.removeMember).toHaveBeenCalledWith('o1', 'u2')
})

it('keeps the last owner and explains the refusal', async () => {
  as('owner')
  vi.mocked(organizationsApi.setRole).mockRejectedValue(apiError(409, 'An organization needs at least one active owner'))
  renderPage(<OrganizationPage />)
  const role = await screen.findByLabelText('Role of Mara Okafor')
  fireEvent.change(role, { target: { value: 'member' } })
  fireEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Change role' }))
  expect(await screen.findByRole('alert')).toHaveTextContent('An organization needs at least one active owner. Make someone else an owner first.')
  expect(role).toHaveValue('owner')
})

it('gives an admin no control over owners, and a member no controls at all', async () => {
  as('admin')
  const { unmount } = renderPage(<OrganizationPage />)
  expect(await screen.findByLabelText('Role of ilya@lab.example')).toBeVisible()
  expect(screen.queryByLabelText('Role of Mara Okafor')).toBeNull()
  expect(screen.queryByRole('option', { name: 'Owner' })).toBeNull()
  unmount()
  as('member')
  renderPage(<OrganizationPage />)
  expect(await screen.findByText('ilya@lab.example')).toBeVisible()
  expect(screen.queryByRole('button', { name: /Remove/ })).toBeNull()
  expect(screen.queryByLabelText('Add a person by email')).toBeNull()
  expect(screen.queryByRole('link', { name: 'Audit log' })).toBeNull()
})
