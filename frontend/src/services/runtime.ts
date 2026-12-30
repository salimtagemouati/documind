import type { RuntimeStatus, SystemStatus } from '../types'

export interface Diagnosis {
  title: string
  next: string
}

const providers: Record<string, string> = {
  lmstudio: 'LM Studio', ollama: 'Ollama', extractive: 'Quoted sentences', local: 'Quoted sentences',
  gemini: 'Google Gemini', openai: 'OpenAI', anthropic: 'Anthropic', groq: 'Groq', none: 'Word matching only',
}
export const providerName = (id?: string | null) => id ? providers[id] ?? id : 'Unknown'

/** The server names the cases that have a known next step. */
export const problemKind = (part: RuntimeStatus) => part.reason ?? 'other'

function diagnosePart(part: RuntimeStatus, job: 'answer' | 'search'): Diagnosis | undefined {
  if (part.available || part.provider === 'none') return
  const name = providerName(part.provider)
  const setting = job === 'answer' ? 'PRIVATE_LLM_MODEL' : 'PRIVATE_EMBEDDING_MODEL'
  switch (problemKind(part)) {
    case 'stale': return // counted in stale_documents, which has its own message
    case 'runtime': return {
      title: `${name} isn’t running`,
      next: part.provider === 'ollama'
        ? 'On the computer that runs DocuMind, start Ollama. Then check again.'
        : `On the computer that runs DocuMind, open ${name} and start its server from the Developer tab. Then check again.`,
    }
    case 'several': return {
      title: job === 'answer' ? 'Several answer models are installed' : 'Several search models are installed',
      next: `DocuMind won’t guess. Set ${setting} to the one to use and restart the AI service.`,
    }
    case 'missing': return {
      title: part.model ? `${part.model} isn’t installed` : job === 'answer' ? 'No answer model is installed' : 'No search model is installed',
      next: part.model
        ? `Download it in ${name}, or set ${setting} to a model that is installed and restart the AI service.`
        : `Download ${job === 'answer' ? 'a chat' : 'an embedding'} model in ${name}, then check again.`,
    }
    default: return {
      title: job === 'answer' ? 'The answer model isn’t ready' : 'The search model isn’t ready',
      next: part.detail && part.detail !== 'unavailable' ? part.detail : `Check ${name} on the computer that runs DocuMind, then check again.`,
    }
  }
}

/** Everything that currently needs someone to act. One stopped runtime is reported once. */
export function diagnose(status: SystemStatus): Diagnosis[] {
  if (status.mode !== 'private') return []
  const found = [diagnosePart(status.generation, 'answer'), diagnosePart(status.embeddings, 'search')]
    .filter((item): item is Diagnosis => !!item)
    .filter((item, i, all) => all.findIndex(other => other.title === item.title) === i)
  const stale = status.embeddings.provider === 'none' ? 0 : status.embeddings.stale_documents ?? 0
  if (!stale && problemKind(status.embeddings) === 'stale') found.push({ title: 'The search index needs rebuilding', next: status.embeddings.detail! })
  if (stale > 0) found.push({
    title: `${stale} ${stale === 1 ? 'file needs' : 'files need'} reindexing`,
    next: 'They aren’t in the current search index, for example because the search model changed. Whoever runs DocuMind needs to run the reindex command. Until then, questions about them only match words.',
  })
  return found
}
