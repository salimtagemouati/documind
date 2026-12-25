import { expect, it } from 'vitest'
import { locateAll, parseAnswer, quotesFor } from './cite'

it('attaches citations to the text before them and keeps paragraphs apart', () => {
  const answer = 'The fee is $90. [Source 1, Page 1]\n\nUptime is 99.9%. [Source 2] [Source 3, Page 4] It resets monthly.'
  expect(parseAnswer(answer)).toEqual([
    [{ text: 'The fee is $90.', sources: [1] }],
    [{ text: 'Uptime is 99.9%.', sources: [2, 3] }, { text: ' It resets monthly.', sources: [] }],
  ])
  expect(quotesFor(answer, 3)).toEqual(['Uptime is 99.9%.'])
})

it('finds a quote across a PDF line break and never marks text that is not there', () => {
  const page = 'Fees\nThe setup fee (one time)\nis $90. The setup fee (one time) is due.'
  const [[start, end], ...rest] = locateAll(['The setup fee (one time) is $90.', 'The setup fee is $900.'], page)
  expect(page.slice(start, end)).toBe('The setup fee (one time)\nis $90.')
  expect(rest).toEqual([])
})
