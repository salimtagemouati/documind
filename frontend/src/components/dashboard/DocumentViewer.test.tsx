import { cleanup, render, screen, fireEvent, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { beforeEach, expect, it, vi } from 'vitest'
import DocumentViewer from './DocumentViewer'
import { documentsApi, queryApi } from '../../services/api'

vi.mock('../../services/api', () => ({
  documentsApi: { getAnalysis: vi.fn(), retry: vi.fn() },
  queryApi: { ask: vi.fn(), history: vi.fn() },
}))
vi.mock('../../services/toasts', () => ({ showApiError: vi.fn() }))

const doc = { id: 'doc-1', filename: 'contract.pdf', file_type: 'pdf', file_size_bytes: 100,
  status: 'ready', chunk_count: 4, token_count: 100, page_count: 4, created_at: '2026-10-20' }

function renderViewer(status = 'ready') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<QueryClientProvider client={client}><DocumentViewer doc={{ ...doc, status }} /></QueryClientProvider>)
}

beforeEach(() => {
  vi.mocked(documentsApi.getAnalysis).mockResolvedValue({ data: { summary: 'Contract summary' } } as never)
})

it('shows every complete evidence passage with physical page labels', async () => {
  vi.mocked(queryApi.ask).mockResolvedValue({ data: { question: 'Warranty duration?', answer: '24 months [Source 4].',
    sources: [1, 2, 3, 4].map(n => ({ content: `Evidence passage ${n}`, chunk_index: n, page_number: n, similarity_score: .8 })),
    tokens_used: 20, latency_ms: 50, from_cache: false } } as never)
  renderViewer()
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'Warranty duration?' } })
  fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
  // The cited passage opens first; every other retrieved passage stays one click away.
  expect(await screen.findByText('Evidence passage 4')).toBeVisible()
  for (const n of [1, 2, 3]) {
    fireEvent.click(screen.getByRole('button', { name: `Source ${n} · Page ${n}` }))
    expect(screen.getByText(`Evidence passage ${n}`)).toBeVisible()
  }
  fireEvent.click(screen.getByRole('button', { name: /Show source 4.*page 4/ }))
  expect(screen.getByText('Evidence passage 4')).toBeVisible()
  expect(screen.getByText(/about 20 tokens/)).toBeVisible()
})

it('preserves a question after a failed request and rejects short questions', async () => {
  vi.mocked(queryApi.ask).mockRejectedValue(new Error('service unavailable'))
  renderViewer()
  const input = screen.getByRole('textbox')
  fireEvent.change(input, { target: { value: 'Hi' } })
  expect(screen.getByRole('button', { name: 'Ask' })).toBeDisabled()
  fireEvent.change(input, { target: { value: 'Warranty duration?' } })
  fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
  await waitFor(() => expect(input).toHaveValue('Warranty duration?'))
})

it('retries a failed original from the failed state', async () => {
  vi.mocked(documentsApi.retry).mockResolvedValue({ data: { id: doc.id, status: 'pending' } } as never)
  renderViewer('failed')
  fireEvent.click(screen.getByRole('button', { name: 'Retry processing' }))
  await waitFor(() => expect(documentsApi.retry).toHaveBeenCalledWith(doc.id))
})

it('explains an answer hidden after access was lost', async () => {
  vi.mocked(queryApi.history).mockResolvedValue({ data: { items: [
    { id: 'h1', question: 'Who pays late fees?', answer: '', access_revoked: true, tokens_used: 0, from_cache: false },
    { id: 'h2', question: 'Warranty duration?', answer: '24 months.', tokens_used: 0, from_cache: false }] } } as never)
  renderViewer()
  fireEvent.click(screen.getByRole('button', { name: 'History' }))
  expect(await screen.findByText('Who pays late fees?')).toBeVisible()
  expect(screen.getByText(/You no longer have access to every file it quoted/)).toBeVisible()
  expect(screen.getByText('24 months.')).toBeVisible()
})

const source = { content: 'The term is 24 months. Of\ufb01ce hours apply.', chunk_index: 0, page_number: 2, similarity_score: .8 }
async function askWith(result: object) {
  vi.mocked(queryApi.ask).mockResolvedValue({ data: { question: 'How long is it?', sources: [source], model_used: 'example-chat',
    tokens_used: 0, latency_ms: 5, from_cache: false, query_id: 'q', ...result } } as never)
  renderViewer()
  fireEvent.change(screen.getByRole('textbox'), { target: { value: 'How long is it?' } })
  fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
}

it('marks the checked quotes rather than the wording of the answer', async () => {
  await askWith({ status: 'answered', answer: 'Two years. [Source 1, Page 2]', citations: [
    { source: 1, document_id: 'doc-1', page_number: 2, quote: 'The term is 24 months.' },
    { source: 1, document_id: 'doc-1', page_number: 2, quote: 'Office hours apply.' }] })
  expect(await screen.findByText('The term is 24 months.', { selector: 'mark' })).toBeVisible()
  expect(screen.getByText('Of\ufb01ce hours apply.', { selector: 'mark' })).toBeVisible()
  expect(screen.getByRole('button', { name: /Show source 1.*page 2/ })).toHaveTextContent('p. 2')
})

it('tells an open question and a quoted fallback apart from an answer', async () => {
  await askWith({ status: 'insufficient_evidence', answer: 'The file does not say.', citations: [] })
  expect(await screen.findByText('Not enough evidence')).toBeVisible()
  expect(screen.queryByLabelText('Evidence')).toBeNull()
  fireEvent.click(screen.getByText('Show the closest passages'))
  expect(screen.getByLabelText('Evidence')).toBeVisible()
  cleanup()
  await askWith({ status: 'extractive_fallback', answer: 'The term is 24 months. [Source 1, Page 2]', model_used: 'local/excerpts' })
  expect(await screen.findByText('Quoted from the source, not a written answer')).toBeVisible()
})

it('says when sources disagree and when the question fits several documents', async () => {
  const answer = 'The lease says 24 months. The letter says 36. [Source 1, Page 2]'
  await askWith({ status: 'conflicting_evidence', answer, citations: [] })
  expect(await screen.findByText('The sources disagree')).toBeVisible()
  expect(screen.getByText(/doesn’t choose/)).toBeVisible()
  expect(screen.getByLabelText('Evidence')).toBeVisible()
  cleanup()
  await askWith({ status: 'needs_clarification', answer, citations: [] })
  expect(await screen.findByText('Which one do you mean?')).toBeVisible()
  expect(screen.getByText(/name the company or document/)).toBeVisible()
})
