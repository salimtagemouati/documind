import { renderHook } from '@testing-library/react'
import { expect, it, vi } from 'vitest'
import { SAMPLE_PDF, useOriginal } from './originals'

vi.mock('../services/api', () => ({ documentsApi: { file: vi.fn() } }))

it('finds the sample PDF by name when the answer has no document id', () => {
  const sample = renderHook(() => useOriginal('', SAMPLE_PDF, true, true)).result.current
  expect(sample.url).toMatch(/linden-agreement.*\.pdf/)
  // Outside the demo a name alone opens nothing.
  expect(renderHook(() => useOriginal('', SAMPLE_PDF, false, true)).result.current).toEqual({ url: undefined, loading: false })
})
