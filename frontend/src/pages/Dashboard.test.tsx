import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, fireEvent, render, renderHook, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, expect, it, vi } from 'vitest'
import { useMultiDocumentProgress } from '../hooks/useDocumentProgress'
import { analyticsApi, documentsApi, queryApi } from '../services/api'
import Dashboard from './Dashboard'

vi.mock('../services/api', () => ({
  queryApi: { askMulti: vi.fn() },
  documentsApi: { list: vi.fn(), delete: vi.fn() },
  analyticsApi: { myStats: vi.fn(async () => ({ data: null })) },
}))
vi.mock('../store/authStore', () => ({ useAuthStore: () => ({ user: { is_demo: false } }) }))
vi.mock('../components/dashboard/DocumentViewer', () => ({ default: () => <div>Single view</div> }))

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
  localStorage.clear()
})

it('loads older files, keeps the selection and asks before deleting', async () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  const file = (id: string) => ({
    id, filename: id + '.txt', file_type: 'txt', file_size_bytes: 20, created_at: '2026-12-01', status: 'ready',
  })
  vi.mocked(documentsApi.list).mockImplementation(async page => ({
    data: { page, pages: 2, total: 2, items: page === 1 ? [file('new')] : [file('new'), file('old')] },
  }) as never)
  vi.mocked(documentsApi.delete).mockResolvedValue({} as never)
  const confirm = vi.spyOn(window, 'confirm').mockReturnValue(false)
  render(<MemoryRouter><QueryClientProvider client={client}><Dashboard /></QueryClientProvider></MemoryRouter>)
  fireEvent.click(await screen.findByLabelText('Compare new.txt'))
  fireEvent.click(screen.getByText('Load more documents'))
  fireEvent.click(await screen.findByLabelText('Compare old.txt'))
  expect(screen.getByText('Compare 2 files')).toBeVisible()
  vi.mocked(queryApi.askMulti).mockResolvedValue({ data: {
    question: 'Setup fee?', answer: 'The setup fee is $90.', model_used: 'local/excerpts', query_id: 'example',
    latency_ms: 4, sources: [{ document_name: 'old.txt', page_number: 2, content: 'Installation costs $90.' }],
  } } as never)
  fireEvent.change(screen.getByLabelText('Comparative question'), { target: { value: 'Setup fee?' } })
  fireEvent.click(screen.getByText('Ask'))
  expect(await screen.findByText('Installation costs $90.')).toBeVisible()
  expect(screen.getByText('old.txt, page 2')).toBeVisible()
  expect(queryApi.askMulti).toHaveBeenCalledWith(['new', 'old'], 'Setup fee?')
  expect(screen.getByLabelText('Compare new.txt')).toHaveAttribute('aria-pressed', 'true')
  fireEvent.click(screen.getByLabelText('Delete old.txt'))
  expect(documentsApi.delete).not.toHaveBeenCalled()
  confirm.mockReturnValue(true)
  fireEvent.click(screen.getByLabelText('Delete old.txt'))
  await waitFor(() => expect(documentsApi.delete).toHaveBeenCalledWith('old'))
})

it.each([
  [3, 20, '1 of 3 files stored', '2 of 20 questions asked today'],
  [0, 0, '1 file stored', '2 questions asked today'],
])('shows usage against limits of %i and %i', async (documents, queries, stored, asked) => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  vi.mocked(documentsApi.list).mockResolvedValue({ data: { page: 1, pages: 1, total: 0, items: [] } } as never)
  vi.mocked(analyticsApi.myStats).mockResolvedValueOnce({ data: {
    documents_stored: 1, document_limit: documents, queries_today: 2, daily_query_limit: queries,
  } } as never)
  render(<MemoryRouter><QueryClientProvider client={client}><Dashboard /></QueryClientProvider></MemoryRouter>)
  const line = await screen.findByText(new RegExp(stored))
  expect(line).toHaveTextContent(asked)
})

it('keeps a socket through updates and reconnects on a retry of the same file', () => {
  localStorage.setItem('access_token', crypto.randomUUID())
  const sockets: { onmessage?: (event: { data: string }) => void; close: () => void }[] = []
  vi.stubGlobal('WebSocket', class { close = vi.fn(); constructor() { sockets.push(this) } })
  const done = vi.fn()
  const { rerender, result } = renderHook((status: string) =>
    useMultiDocumentProgress([{ id: 'sample', status }], done), { initialProps: 'pending' })
  act(() => sockets[0].onmessage?.({ data: '{"stage":"extracting","progress":10}' }))
  rerender('processing')
  expect(result.current.sample.progress).toBe(10)
  expect(sockets).toHaveLength(1)
  act(() => sockets[0].onmessage?.({ data: '{"stage":"error"}' }))
  expect(done).toHaveBeenCalledOnce()
  rerender('failed')
  expect(sockets[0].close).toHaveBeenCalledOnce()
  rerender('pending')
  expect(sockets).toHaveLength(2)
  expect(result.current.sample).toBeUndefined()
})
