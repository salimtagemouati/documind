import { fireEvent, screen } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { systemApi } from '../services/api'
import { apiError, renderPage, systemStatus } from '../test/private'
import type { SystemStatus } from '../types'
import ModeIndicator from './ModeIndicator'

vi.mock('../services/api', () => ({ systemApi: { status: vi.fn() } }))

const serve = (status: SystemStatus) => vi.mocked(systemApi.status).mockResolvedValue({ data: status } as never)

async function openPanel(name: RegExp) {
  renderPage(<ModeIndicator />)
  fireEvent.click(await screen.findByRole('button', { name }))
  return screen.findByRole('region', { name: 'Deployment status' })
}

it('names the private runtime and says that text is not sent out', async () => {
  serve(systemStatus('private'))
  const panel = await openPanel(/^Private$/)
  expect(panel).toHaveTextContent('Is not sent to an external provider')
  expect(panel).toHaveTextContent('LM Studioexample-chat')
  expect(panel).toHaveTextContent('Up to date')
  expect(panel).not.toHaveTextContent(/offline/i)
  fireEvent.keyDown(document, { key: 'Escape' })
  expect(screen.queryByRole('region')).toBeNull()
  expect(screen.getByRole('button')).toHaveFocus()
})

it('believes external_processing over the mode name', async () => {
  serve(systemStatus('private', { external_processing: true }))
  const panel = await openPanel(/^Private$/)
  expect(panel).toHaveTextContent('Leaves this deployment')
  expect(panel).not.toHaveTextContent(/without an external provider/)
})

it('says plainly that cloud mode sends text to an external provider', async () => {
  serve(systemStatus('cloud', { generation: { provider: 'gemini', model: 'example', available: true, detail: 'Configured, not checked' } }))
  const panel = await openPanel(/^Cloud$/)
  expect(panel).toHaveTextContent('Configured, not checked')
  expect(panel).toHaveTextContent('Leaves this deployment')
  expect(panel).toHaveTextContent('Text from your documents and your questions is sent to an external provider (Google Gemini).')
})

it('shows the demo without reporting its missing search model as a fault', async () => {
  serve(systemStatus('demo', { generation: { provider: 'extractive', model: 'local/excerpts', available: true }, embeddings: { provider: 'none', available: false } }))
  const panel = await openPanel(/^Demo$/)
  expect(panel).toHaveTextContent('No language model writes them.')
  expect(panel).toHaveTextContent('No search model in use')
})

it.each([
  ['an error', () => vi.mocked(systemApi.status).mockRejectedValue(apiError(500, 'x'))],
  ['an unexpected body', () => serve('<!doctype html>' as never)],
])('says the mode is unknown after %s', async (_, prepare) => {
  prepare()
  expect(await openPanel(/Mode unknown/)).toHaveTextContent('can’t say which model is in use or where document text goes')
})

const generation = { provider: 'lmstudio', model: null, available: false }
it.each<[string, Partial<SystemStatus>, string, RegExp]>([
  ['a stopped runtime', { generation: { ...generation, reason: 'runtime', detail: 'LM Studio is not reachable. Start its server from the Developer tab or with `lms server start`.' } }, 'LM Studio isn’t running', /start its server/],
  ['a missing model', { generation: { ...generation, reason: 'missing', detail: 'LM Studio lists no generation model. Install one, then retry.' } }, 'No answer model is installed', /Download a chat model/],
  ['several models', { generation: { ...generation, reason: 'several', detail: 'LM Studio lists several generation models. Set PRIVATE_LLM_MODEL to one of: a, b.' } }, 'Several answer models are installed', /Set PRIVATE_LLM_MODEL/],
  ['a stale index', { embeddings: { provider: 'lmstudio', model: 'new', available: false, stale_documents: 3, reason: 'stale', detail: 'Index 1 was built with old, not new. Questions use keyword search only until the documents are reindexed.' } }, '3 files need reindexing', /run the reindex command/],
])('explains %s with a next step', async (_, change, title, next) => {
  serve(systemStatus('private', change))
  const panel = await openPanel(/Private.*needs attention/)
  expect(panel).toHaveTextContent(title)
  expect(panel).toHaveTextContent(next)
})
