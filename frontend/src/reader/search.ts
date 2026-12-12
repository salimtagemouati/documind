const stop = new Set(
  'a an and are as at be by can did do does for from had has have how i in is it its long of on or our that the their this to was we were what when where which who why will with would you your'.split(
    ' ',
  ),
)
const terms = (text: string) =>
  (text.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? [])
    .filter((word) => !stop.has(word))
    .map((word) => (word.length > 4 ? word.replace(/s$/, '') : word))

export function splitPage(text: string) {
  const parts: string[] = []
  for (const line of text.split(/\r?\n/)) {
    const clean = line.replace(/\s+/g, ' ').trim()
    if (/^\d+\.\s/.test(clean) && clean.length <= 100) {
      parts.push(clean)
      continue
    }
    for (let sentence of clean.split(/(?<=[.!?])\s+/)) {
      while (sentence.length > 700) {
        const space = sentence.lastIndexOf(' ', 700)
        const cut = space > 0 ? space : 700
        parts.push(sentence.slice(0, cut))
        sentence = sentence.slice(cut).trimStart()
      }
      if (sentence) parts.push(sentence)
    }
  }
  return parts
}

export type Source = { name: string; pages: string[][]; sample?: boolean }

export function search(source: Source, query: string) {
  const keys = [...new Set(terms(query))]
  if (!keys.length) return []
  const rows = source.pages.flatMap((page, p) =>
    page.map((text, i) => {
      const words = terms(text)
      const counts = new Map<string, number>()
      for (const word of words) counts.set(word, (counts.get(word) ?? 0) + 1)
      return { text, p, i, counts, length: words.length }
    }),
  )
  const avg = rows.reduce((sum, row) => sum + row.length, 0) / rows.length || 1
  const weights = keys.map((key) => {
    const n = rows.filter((row) => row.counts.has(key)).length
    return Math.log(1 + (rows.length - n + 0.5) / (n + 0.5))
  })
  return rows
    .map(({ text, p, i, counts, length }) => {
      let score = 0
      keys.forEach((key, index) => {
        const hits = counts.get(key) ?? 0
        score +=
          (weights[index] * hits * 2.2) /
          (hits + 1.2 * (0.25 + (0.75 * length) / avg))
      })
      return { text, p, i, score }
    })
    .filter((row) => row.score > 0)
    .sort((a, b) => b.score - a.score)
    .slice(0, 5)
}
