import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import Answer from '../../evidence/Answer'
import { documentsApi, queryApi } from '../../services/api'
import { showApiError } from '../../services/toasts'
import type { DocumentAnalysis, DocumentItem, QueryAnswer, QueryHistoryItem } from '../../types'
import { may } from '../../services/access'
import { openOriginal } from '../../evidence/originals'
import { suggestionsFor } from '../../evidence/suggestions'
import type { ProgressEvent } from '../../hooks/useDocumentProgress'
import RuntimeNotice from '../RuntimeNotice'
import ShareDialog from '../ShareDialog'
import AskForm from './AskForm'
import IndexingSteps from './IndexingSteps'

interface Props {
  doc: DocumentItem
  readOnly?: boolean
  progress?: ProgressEvent
  /** Private mode: who can see the file. Its presence turns on sharing and the stored original. */
  audience?: string
}

const tabs = { questions: 'Questions', overview: 'Overview', history: 'History' }
type Tab = keyof typeof tabs

export default function DocumentViewer({ doc, readOnly = false, progress, audience }: Props) {
  const [tab, setTab] = useState<Tab>('questions')
  const [question, setQuestion] = useState('')
  const [answers, setAnswers] = useState<QueryAnswer[]>([])
  const [asking, setAsking] = useState(false)
  const queryClient = useQueryClient()
  const name = doc.original_filename || doc.filename
  const isReady = doc.status === 'ready'
  const canAsk = may(doc, 'query')
  const [sharing, setSharing] = useState(false)
  const original = useMutation({
    mutationFn: () => openOriginal(doc.id, name),
    onError: (error: unknown) => showApiError(error, 'The original couldn’t be opened', `document-file-${doc.id}`),
  })

  const retry = useMutation({
    mutationFn: () => documentsApi.retry(doc.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['documents'] }),
    onError: (error: unknown) => showApiError(error, 'Could not retry processing', `document-retry-${doc.id}`),
  })

  const { data: analysis, isLoading: analysisLoading } = useQuery<DocumentAnalysis>({
    queryKey: ['analysis', doc.id],
    queryFn: () => documentsApi.getAnalysis(doc.id).then(r => r.data),
    enabled: isReady,
    staleTime: 5 * 60 * 1000,
  })

  const ask = async (prompt = question) => {
    const q = prompt.trim()
    if (q.length < 5 || asking || !isReady) return
    setAsking(true)
    setQuestion(q)
    try {
      const { data } = await queryApi.ask(doc.id, q, 800, answers.slice(0, 3).reverse().map(a => ({ question: a.question.slice(0, 1000), answer: a.answer.slice(0, 4000) })))
      setAnswers(prev => [data, ...prev])
      setQuestion('')
      void queryClient.invalidateQueries({ queryKey: ['queryHistory', doc.id] })
      void queryClient.invalidateQueries({ queryKey: ['myStats'] })
    } catch (error: unknown) {
      showApiError(error, 'Query failed', `document-query-error-${doc.id}`)
    } finally {
      setAsking(false)
    }
  }

  // Known questions for a sample file. For an upload, the words it uses often.
  const suggestions = (asked: string) => {
    const known = suggestionsFor([name], asked).map(question => ({ label: question, question }))
    return known.length ? known : (analysis?.keywords ?? []).slice(0, 3).map(word => ({ label: word, question: `What does it say about ${word}?` }))
  }

  const facts = [
    doc.page_count ? `${doc.page_count} ${doc.page_count === 1 ? 'page' : 'pages'}` : '',
    doc.token_count ? `about ${doc.token_count.toLocaleString()} tokens` : '',
  ].filter(Boolean).join(', ')

  return <div className="viewer">
    <header className="viewer-head">
      <h1>{name.replace(/_/g, ' ')}</h1>
      {isReady && facts && <p>{facts}</p>}
      {audience && <div className="viewer-access">
        <p>{audience}</p>
        {doc.organization_id && may(doc, 'share') && <button type="button" className="link" onClick={() => setSharing(true)}>Share</button>}
        <button type="button" className="link" disabled={original.isPending} onClick={() => original.mutate()}>{original.isPending ? 'Opening…' : 'Open the original'}</button>
      </div>}
    </header>
    {sharing && doc.organization_id && <ShareDialog doc={{ ...doc, organization_id: doc.organization_id }} onClose={() => setSharing(false)} />}

    {(doc.status === 'pending' || doc.status === 'processing') && <div className="notice" role="status">
      <strong>Reading the file</strong>
      <p>DocuMind is extracting the text and indexing each page. You can ask questions as soon as it’s done.</p>
      <IndexingSteps progress={progress} />
    </div>}

    {doc.status === 'failed' && <div className="notice is-bad" role="alert">
      <strong>This file couldn’t be read</strong>
      <p>{doc.error_message}</p>
      {may(doc, 'manage')
        ? <button type="button" className="button" onClick={() => retry.mutate()} disabled={retry.isPending}>{retry.isPending ? 'Trying again…' : 'Retry processing'}</button>
        : <p>Its owner can try again.</p>}
    </div>}

    {isReady && <>
      <div className="tabs" role="group" aria-label="Document views">
        {(Object.keys(tabs) as Tab[]).filter(t => !readOnly || t !== 'history').map(t =>
          <button key={t} type="button" aria-pressed={tab === t} onClick={() => setTab(t)}>{tabs[t]}</button>)}
      </div>

      {tab === 'questions' && !canAsk && <div className="notice">
        <strong>You can read this file, but not ask about it</strong>
        <p>Its owner can let you ask questions.</p>
      </div>}
      {tab === 'questions' && canAsk && <>
        {audience && <RuntimeNotice />}
        <AskForm label="Question about this document" placeholder="Ask about this file" value={question} onChange={setQuestion} onAsk={() => void ask()} busy={asking} />
        {!answers.length && !!analysis?.keywords?.length && <div className="starters">
          <p>Or start from a word it uses often</p>
          {analysis.keywords.slice(0, 5).map(word => <button key={word} type="button" disabled={asking} onClick={() => void ask(`What does it say about ${word}?`)}>{word}</button>)}
        </div>}
        <div className="answers" aria-live="polite">
          {answers.map((answer, i) => <Answer key={`${answer.query_id}-${answers.length - i}`} result={answer} file={{ id: doc.id, name }} isDemo={readOnly} startClosed={i > 0}
            suggestions={suggestions(answer.question)} onAsk={next => void ask(next)} busy={asking} />)}
        </div>
      </>}
      {tab === 'overview' && <Overview analysis={analysis} loading={analysisLoading} />}
      {tab === 'history' && <History docId={doc.id} />}
    </>}
  </div>
}

const groups = {
  persons: 'People', organizations: 'Organizations', locations: 'Places', dates: 'Dates',
  technologies: 'Technologies', monetary_values: 'Amounts', other: 'Other',
}

function Overview({ analysis, loading }: { analysis?: DocumentAnalysis; loading: boolean }) {
  if (loading) return <p className="files-note" role="status">Loading the overview…</p>
  if (!analysis) return <p className="files-note">The overview isn’t available right now.</p>
  const { summary, sentiment } = analysis
  const facts = Object.entries(groups).map(([key, label]) => [label, analysis.entities?.[key] ?? []] as const).filter(([, items]) => items.length)

  return <div className="overview">
    {summary && <p className="summary">{summary}</p>}
    <dl>
      {facts.map(([label, items]) => <div key={label}><dt>{label}</dt><dd>{items.join(', ')}</dd></div>)}
      {!!analysis.keywords?.length && <div><dt>Frequent words</dt><dd>{analysis.keywords.join(', ')}</dd></div>}
      {sentiment && <div><dt>Tone</dt><dd>{sentiment.label}, {sentiment.tone.toLowerCase()}. {sentiment.explanation}</dd></div>}
    </dl>
  </div>
}

function History({ docId }: { docId: string }) {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['queryHistory', docId],
    queryFn: () => queryApi.history(docId).then(r => r.data),
  })
  if (isLoading) return <p className="files-note" role="status">Loading earlier questions…</p>
  if (isError) return <p className="files-note" role="alert">Earlier questions couldn’t be loaded.</p>
  const items: QueryHistoryItem[] = data?.items || []
  if (!items.length) return <p className="files-note">Questions you ask about this file will be kept here.</p>
  return <ul className="history">
    {items.map(item => <li key={item.id}><strong>{item.question}</strong>{item.access_revoked
      ? <p className="revoked">Answer hidden. You no longer have access to every file it quoted. It comes back if your access does.</p>
      : <p>{item.answer}</p>}</li>)}
  </ul>
}
