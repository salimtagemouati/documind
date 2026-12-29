import { fireEvent, screen } from '@testing-library/react'
import { beforeEach, expect, it, vi } from 'vitest'
import { evaluationApi, systemApi } from '../services/api'
import { apiError, renderPage, systemStatus } from '../test/private'
import EvaluationPage from './EvaluationPage'

vi.mock('../services/api', () => ({
  systemApi: { status: vi.fn() }, evaluationApi: { latest: vi.fn() }, organizationsApi: { list: async () => ({ data: [] }) },
}))
vi.mock('../store/authStore', () => ({ useAuthStore: () => ({ user: { is_demo: false } }) }))

beforeEach(() => { vi.mocked(systemApi.status).mockResolvedValue({ data: systemStatus('private') } as never) })

it('shows what the numbers describe beside them, and keeps unknowns unknown', async () => {
  const row = (scope: string, k: number, ndcg: number) => ({ run: 'example-search', scope, k, means: { ndcg, recall: null } })
  vi.mocked(evaluationApi.latest).mockResolvedValue({ data: { retrieval: {
    label_status: 'unreviewed', dataset_version: 'example-v1', dataset_sha256: 'abcdef0123456789', split: 'dev',
    rows: [row('selected', 1, 0.1), row('selected', 3, 0.25), row('corpus', 3, 0.75)] } } } as never)
  renderPage(<EvaluationPage />)
  expect(await screen.findByText('example-v1')).toBeVisible()
  expect(screen.getByText('dev')).toBeVisible()
  expect(screen.getByText('Named in each row')).toBeVisible()
  expect(screen.getByText('The expected results are unreviewed.')).toBeVisible()
  expect(screen.getByRole('cell', { name: '0.250' })).toBeVisible()
  fireEvent.change(screen.getByLabelText('Scope'), { target: { value: 'corpus' } })
  expect(screen.getByRole('cell', { name: '0.750' })).toBeVisible()
  expect(screen.queryByRole('heading', { name: 'Answers' })).toBeNull()
})

it('is honest when nothing has been committed', async () => {
  vi.mocked(evaluationApi.latest).mockRejectedValue(apiError(404, 'No evaluation has been published'))
  renderPage(<EvaluationPage />)
  expect(await screen.findByText('No results have been committed')).toBeVisible()
  expect(screen.queryByRole('table')).toBeNull()
})
