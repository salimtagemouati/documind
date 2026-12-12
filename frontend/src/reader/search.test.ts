import { describe, expect, it } from 'vitest'
import { splitPage, search } from './search'

const file = {
  name: 'sample.pdf',
  pages: [
    splitPage('Setup costs $90. Labor is included.'),
    splitPage('2. Coverage\nThe warranty lasts 24 months. Parts are included.'),
  ],
}
describe('reader', () => {
  it('keeps the physical page and exact passage', () => {
    expect(search(file, 'How long does the warranty last?')[0]).toMatchObject({
      p: 1,
      i: 1,
      text: 'The warranty lasts 24 months.',
    })
  })
  it('ranks more specific matches first', () => {
    expect(search(file, 'parts included').map((hit) => hit.p)).toEqual([1, 0])
  })
  it('returns no passage for unmatched and empty questions', () => {
    for (const question of ['Which spaceship launched?', '???', 'the'])
      expect(search(file, question)).toEqual([])
  })
  it('retains numbers, Unicode and unbroken text', () => {
    expect(
      splitPage('Prix 9.99 €.\n' + 'é'.repeat(1000)).map((s) => s.length),
    ).toEqual([12, 700, 300])
    expect(search(file, '$90')[0].p).toBe(0)
  })
})
