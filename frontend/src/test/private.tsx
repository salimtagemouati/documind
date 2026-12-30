import type { ReactElement } from 'react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { AxiosError } from 'axios'
import { MemoryRouter } from 'react-router-dom'
import type { Mode, SystemStatus } from '../types'

export const systemStatus = (mode: Mode, change: Partial<SystemStatus> = {}): SystemStatus => ({
  mode,
  external_processing: mode === 'cloud',
  generation: { provider: mode === 'cloud' ? 'gemini' : 'lmstudio', model: 'example-chat', available: true },
  embeddings: { provider: mode === 'cloud' ? 'gemini' : 'lmstudio', model: 'example-embedding', available: true, dimensions: 1024, index_version: '2', stale_documents: 0 },
  database: 'postgresql',
  storage: 'local',
  ...change,
})

export const apiError = (status: number, detail: string) =>
  new AxiosError('Request failed', undefined, undefined, undefined, { status, headers: {}, data: { detail } } as never)

export function renderPage(page: ReactElement, path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(<MemoryRouter initialEntries={[path]}><QueryClientProvider client={client}>{page}</QueryClientProvider></MemoryRouter>)
}
