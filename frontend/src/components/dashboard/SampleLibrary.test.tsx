import { fireEvent, render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it, vi } from 'vitest'
import { queryApi } from '../../services/api'
import type { DocumentItem } from '../../types'
import SampleLibrary from './SampleLibrary'

// jsdom has no canvas: the viewer must fall back to the extracted text.
vi.mock('pdfjs-dist', () => { throw new Error('unavailable') })
vi.mock('../../services/api', () => ({
  queryApi: { ask: vi.fn(), askMulti: vi.fn() },
  getApiErrorMessage: () => 'Try again',
}))

const documents = ['linden-agreement.pdf', 'SaaS_Master_Services_Agreement_2025.txt']
  .map((filename, i) => ({ filename, id: String(i) })) as DocumentItem[]

describe('guided library', () => {
  it('marks the quote in the extracted text when the PDF cannot be drawn', async () => {
    vi.mocked(queryApi.ask, { partial: true }).mockResolvedValueOnce({ data: {
      model_used: 'local/excerpts', answer: 'Two years. [Source 1, Page 2]',
      sources: [{ content: 'Warranty\nTwo years.', page_number: 2 }],
    } })
    render(<MemoryRouter><SampleLibrary documents={documents} /></MemoryRouter>)
    fireEvent.click(screen.getByRole('button', { name: /Check a page/ }))
    expect(await screen.findByText('Two years.', {selector: 'mark'})).toBeVisible()
    expect(screen.getByText('linden-agreement.pdf, page 2')).toBeVisible()
  })

  it('explains an unanswered question and offers one the file does answer', async () => {
    vi.mocked(queryApi.ask, { partial: true }).mockResolvedValueOnce({ data: {
      question: 'What is the setup cost of a spaceship?', model_used: 'local/excerpts', status: 'insufficient_evidence',
      answer: 'This information is not found in the provided document evidence.',
      sources: [{ content: 'Setup takes one visit. The setup fee is $90.', page_number: 2 }], citations: [{ source: 1, quote: 'The setup fee is $90.' }],
    } }).mockResolvedValueOnce({ data: { model_used: 'local/excerpts', status: 'extractive', answer: 'It is $90. [Source 1, Page 2]',
      sources: [{ content: 'It is $90.', page_number: 2 }] } })
    render(<MemoryRouter><SampleLibrary documents={documents} /></MemoryRouter>)
    fireEvent.click(screen.getByRole('button', { name: /Try a missing fact/ }))
    expect(await screen.findByText('Not enough information')).toBeVisible()
    expect(screen.queryByText(/not found in the provided/)).toBeNull()
    expect(screen.getByText('The setup fee is $90.', { selector: 'blockquote' })).toBeVisible()
    fireEvent.click(screen.getByRole('button', { name: /Show source 1/ }))
    expect(await screen.findByText('The setup fee is $90.', { selector: 'mark' })).toBeVisible()
    expect(screen.getByRole('link', { name: 'The private version' })).toHaveAttribute('href', expect.stringContaining('/docs/PRIVATE_DEPLOYMENT.md'))
    // The closest question comes first.
    const offered = screen.getByText('This file does cover').nextElementSibling!
    expect(offered.querySelectorAll('button')).toHaveLength(3)
    expect(offered.querySelector('button')).toHaveTextContent('How much is the setup fee?')
    fireEvent.click(offered.querySelector('button')!)
    expect(await screen.findByText('Quoted from the source')).toBeVisible()
    expect(queryApi.ask).toHaveBeenLastCalledWith('0', 'How much is the setup fee?')
  })

  it('uses both documents and recovers from a failed comparison', async () => {
    vi.mocked(queryApi.askMulti, { partial: true }).mockRejectedValueOnce(new Error()).mockResolvedValueOnce({
      data: { answer: 'No evidence.', sources: [] },
    })
    render(<MemoryRouter><SampleLibrary documents={documents} /></MemoryRouter>)
    fireEvent.click(screen.getByRole('button', { name: /Compare two/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Try again')
    expect(queryApi.askMulti).toHaveBeenCalledWith(['0', '1'], expect.any(String))
    fireEvent.click(screen.getByRole('button', { name: 'Ask' }))
    expect(await screen.findByText('No matching evidence')).toBeVisible()
    fireEvent.click(screen.getByRole('button', {name: 'Sample library'}))
    expect(screen.getByRole('button', { name: /Try a missing fact/ })).toBeVisible()
  })
})
