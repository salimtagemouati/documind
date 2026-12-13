import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { queryApi } from '../../services/api'
import type { DocumentItem } from '../../types'
import SampleLibrary from './SampleLibrary'

vi.mock('../../services/api', () => ({
  queryApi: { ask: vi.fn(), askMulti: vi.fn() },
  getApiErrorMessage: () => 'Try again',
}))

const documents = ['linden-agreement.pdf', 'SaaS_Master_Services_Agreement_2025.txt']
  .map((filename, i) => ({ filename, id: String(i) })) as DocumentItem[]

describe('guided library', () => {
  it('highlights the quote in the original passage and links to the physical page', async () => {
    vi.mocked(queryApi.ask, { partial: true }).mockResolvedValueOnce({ data: {
      model_used: 'local/excerpts', answer: 'Two years. [Source 1, Page 2]',
      sources: [{ content: 'Warranty\nTwo years.', page_number: 2 }],
    } })
    render(<SampleLibrary documents={documents} />)
    fireEvent.click(screen.getByRole('button', { name: /Check a page/ }))
    expect(await screen.findByText('Two years.', {selector: 'mark'})).toBeVisible()
    expect(screen.getByRole('link')).toHaveAttribute('href', expect.stringMatching(/#page=2$/))
  })

  it('uses both documents and recovers from a failed comparison', async () => {
    vi.mocked(queryApi.askMulti, { partial: true }).mockRejectedValueOnce(new Error()).mockResolvedValueOnce({
      data: { answer: 'No evidence.', sources: [] },
    })
    render(<SampleLibrary documents={documents} />)
    fireEvent.click(screen.getByRole('button', { name: /Compare two/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Try again')
    expect(queryApi.askMulti).toHaveBeenCalledWith(['0', '1'], expect.any(String))
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('No matching evidence')).toBeVisible()
    fireEvent.click(screen.getByRole('button', {name: 'Sample library'}))
    expect(screen.getByRole('button', { name: /Try a missing fact/ })).toBeVisible()
  })
})
