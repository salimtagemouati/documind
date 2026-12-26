export interface AnswerPart {
  text: string
  sources: number[]
}

const CITATION = /\s*\[Source (\d+)(?:, Page \d+)?\]/g

/** Split an answer into paragraphs of text runs, each with the sources cited right after it. */
export function parseAnswer(answer: string): AnswerPart[][] {
  return answer.split(/\n{2,}/).filter(block => block.trim()).map(block => {
    const parts: AnswerPart[] = []
    let from = 0
    for (const match of block.matchAll(CITATION)) {
      const text = block.slice(from, match.index)
      const source = Number(match[1])
      if (text.trim() || !parts.length) parts.push({ text, sources: [source] })
      else parts[parts.length - 1].sources.push(source)
      from = match.index + match[0].length
    }
    if (block.slice(from).trim()) parts.push({ text: block.slice(from), sources: [] })
    return parts
  })
}

export function quotesFor(answer: string, source: number): string[] {
  return parseAnswer(answer).flat().filter(part => part.sources.includes(source)).map(part => part.text.trim())
}

/** Find a quote verbatim, allowing only whitespace (such as PDF line breaks) to differ. */
export function locate(quote: string, content: string): [number, number] | null {
  const words = quote.trim().split(/\s+/).filter(Boolean)
  if (!words.length) return null
  const pattern = words.map(word => word.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('\\s+')
  const match = new RegExp(pattern).exec(content)
  return match ? [match.index, match.index + match[0].length] : null
}

/** Non-overlapping ranges of the quotes that really occur in the content. */
export function locateAll(quotes: string[], content: string): [number, number][] {
  const found = quotes.map(quote => locate(quote, content)).filter(range => range !== null)
  return found.sort((a, b) => a[0] - b[0]).filter((range, i, all) => i === 0 || range[0] >= all[i - 1][1])
}
