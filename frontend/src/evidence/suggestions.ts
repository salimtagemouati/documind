import samples from './suggestions.json'

const bySample: Record<string, { question: string }[] | undefined> = samples
const plain = (text: string) => text.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase()
const wordsOf = (text: string) => new Set((plain(text).match(/\p{L}{4,}/gu) ?? []).map(word => word.slice(0, 5)))

/**
 * Up to three questions the chosen sample files answer, the closest to `asked` first.
 * A backend test checks that each one gets its answer. Empty for files that are not samples.
 */
export function suggestionsFor(files: string[], asked = ''): string[] {
  const words = wordsOf(asked)
  const shared = (question: string) => [...wordsOf(question)].filter(word => words.has(word)).length
  const lists = files.map(name => (bySample[name] ?? []).map(item => item.question)
    .filter(question => plain(question) !== plain(asked.trim()))
    .sort((a, b) => shared(b) - shared(a)))
  // One from each file in turn, so a comparison doesn't only suggest its first file.
  return [0, 1, 2].flatMap(i => lists.map(list => list[i])).filter((question): question is string => Boolean(question)).slice(0, 3)
}
