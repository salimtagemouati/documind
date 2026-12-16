import { useRef, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import './MultiDocViewer.css'
import { getApiErrorMessage, queryApi } from '../../services/api'
import { showErrorToast } from '../../services/toasts'
import type { DocumentItem, MultiQueryAnswer } from '../../types'

interface Props {
  selectedDocs: DocumentItem[]
  onDeselectDoc: (id: string) => void
  onClearAll: () => void
}

const SUGGESTED_QUERIES = [
  "Compare liability, SLA, and termination terms across these documents.",
  "What are the main points of consensus and contradiction between them?",
  "Synthesize the key architectural and performance metrics mentioned across the files.",
  "Identify all monetary values, financial targets, and obligations described."
]

export default function MultiDocViewer({ selectedDocs, onDeselectDoc, onClearAll }: Props) {
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  const [history, setHistory] = useState<MultiQueryAnswer[]>([])
  const [queryError, setQueryError] = useState<string | null>(null)

  const client = useQueryClient()
  const results = useRef<HTMLDivElement>(null)
  const ready = selectedDocs.every(doc => doc.status === 'ready')
  const docIds = selectedDocs.map(d => d.id)

  const handleAsk = async (queryText?: string) => {
    const q = (queryText || question).trim()
    if (!q || asking || !ready) return
    setAsking(true)
    setQueryError(null)
    if (!queryText) setQuestion('')

    try {
      const { data } = await queryApi.askMulti(docIds, q)
      setHistory(prev => [data, ...prev])
      if (results.current) results.current.scrollTop = 0
      void client.invalidateQueries({ queryKey: ['myStats'] })
      void client.invalidateQueries({ queryKey: ['billingStatus'] })
    } catch (error: unknown) {
      const message = getApiErrorMessage(error, 'Multi-document query failed. Check the API and try again.')
      if (!queryText) setQuestion(q)
      setQueryError(message)
      showErrorToast(message, 'multi-document-query-error')
    } finally {
      setAsking(false)
    }
  }

  return <section className="comparison" aria-label="Document comparison">
    <header>
      <h2>Compare {selectedDocs.length} files</h2>
      <button onClick={onClearAll}>Clear selection</button>
      <ul aria-label="Selected files">
        {selectedDocs.map(doc => {
          const name = doc.original_filename || doc.filename
          return <li key={doc.id}>
            <span title={name}>{name}</span>
            <button onClick={() => onDeselectDoc(doc.id)} aria-label={`Remove ${name} from selection`}>×</button>
          </li>
        })}
      </ul>
    </header>

    <div className="comparison-results" ref={results} aria-live="polite">
      {!ready && <p role="status">Wait for processing to finish or remove files that aren’t ready.</p>}
      {queryError && <p role="alert">{queryError}</p>}
      {history.map(item => (
        <article key={item.query_id}>
          <h3>{item.question}</h3>
          <small>{item.model_used === 'local/excerpts' ? 'Matching excerpts' : 'Answer'}</small>
          <p>{item.answer}</p>
          {item.sources.map((source, i) => (
            <details key={i}>
              <summary>Source {i + 1} · {source.document_name}{source.page_number ? ` · Page ${source.page_number}` : ''}</summary>
              <p>{source.content}</p>
            </details>
          ))}
          <footer>{item.model_used} · {item.latency_ms} ms{item.reranked && ' · Reranked'}</footer>
        </article>
      ))}
      <details className="comparison-prompts" open={!history.length}>
        <summary>Suggested questions</summary>
        {SUGGESTED_QUERIES.map(prompt => (
          <button key={prompt} disabled={!ready || asking} onClick={() => handleAsk(prompt)}>{prompt}</button>
        ))}
      </details>
    </div>

    <form onSubmit={event => { event.preventDefault(); void handleAsk() }}>
      <input
        id="multi-document-question"
        aria-label="Comparative question"
        placeholder="Ask across files…"
        maxLength={2000}
        value={question}
        onChange={event => setQuestion(event.target.value)}
        disabled={!ready || asking}
      />
      <button disabled={!ready || asking || !question.trim()}>{asking ? 'Searching…' : 'Ask'}</button>
    </form>
  </section>
}
