/**
 * The committed evaluation files as the server passes them on: retrieval summaries from
 * eval/results and answer reports graded by eval/answers. Anything a file does not state stays
 * undefined and is shown as "Not stated".
 */
export interface RetrievalRow {
  run: string
  scope: string
  k: number
  means: Record<string, number | null>
}

export interface RetrievalReport {
  dataset_version?: string
  dataset_sha256?: string
  split?: string
  label_status?: string
  model?: string
  rows: RetrievalRow[]
}

export type Rates = Record<string, { rate: number | null; n: number }>

export interface AnswerReport {
  dataset_version?: string
  dataset_sha256?: string
  split?: string
  scope?: string
  k?: number
  label_status?: string
  model?: string
  generated_at?: string
  summary: {
    cases: number
    errors?: number
    overall: Rates
    by_language?: Record<string, Rates>
    by_category?: Record<string, Rates>
    latency_ms?: { n: number; p50: number | null; p95: number | null }
  }
}

export interface EvaluationReport {
  retrieval?: RetrievalReport
  answers?: AnswerReport
}

type Loose = Record<string, unknown>
const isObject = (value: unknown): value is Loose => typeof value === 'object' && value !== null && !Array.isArray(value)

/** GET /evaluations/latest returns `{retrieval, answers}`, each present only when its file is committed. */
export function readEvaluation(raw: unknown): EvaluationReport {
  if (!isObject(raw)) return {}
  const retrieval = isObject(raw.retrieval) ? raw.retrieval : {}
  const answers: Loose = isObject(raw.answers) ? { ...raw.answers } : {}
  // Answer reports keep the name and the version apart; "1" alone says nothing.
  if (isObject(answers.dataset) && answers.dataset.name && answers.dataset.version)
    answers.dataset_version = `${answers.dataset.name}-v${answers.dataset.version}`
  return {
    retrieval: Array.isArray(retrieval.rows) && retrieval.rows.length ? retrieval as unknown as RetrievalReport : undefined,
    answers: isObject(answers.summary) && isObject(answers.summary.overall) ? answers as unknown as AnswerReport : undefined,
  }
}
