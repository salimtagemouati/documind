import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import Answer from '../../evidence/Answer'
import { getApiErrorMessage, queryApi } from '../../services/api'
import type { DocumentItem, MultiQueryAnswer } from '../../types'
import { may } from '../../services/access'
import { suggestionsFor } from '../../evidence/suggestions'
import RuntimeNotice from '../RuntimeNotice'
import AskForm from './AskForm'

interface Props {
  selectedDocs: DocumentItem[]
  onDeselectDoc: (id: string) => void
  onClearAll: () => void
  isDemo?: boolean
}

const suggestions = [
  'What notice period applies to ending the agreement?',
  'What fees and amounts are mentioned?',
  'Who is responsible for support?',
]

export default function MultiDocViewer({ selectedDocs, onDeselectDoc, onClearAll, isDemo = false }: Props) {
  const [question, setQuestion] = useState('')
  const [asking, setAsking] = useState(false)
  const [answers, setAnswers] = useState<MultiQueryAnswer[]>([])
  const [error, setError] = useState('')
  const client = useQueryClient()
  const ready = selectedDocs.every(doc => doc.status === 'ready')
  const names = selectedDocs.map(doc => doc.original_filename || doc.filename)
  const known = suggestionsFor(names)
  const closed = selectedDocs.filter(doc => !may(doc, 'query'))

  const ask = async (prompt = question) => {
    const q = prompt.trim()
    if (q.length < 5 || asking || !ready || closed.length) return
    setAsking(true)
    setError('')
    setQuestion(q)
    try {
      const { data } = await queryApi.askMulti(selectedDocs.map(doc => doc.id), q)
      setAnswers(prev => [data, ...prev])
      setQuestion('')
      void client.invalidateQueries({ queryKey: ['myStats'] })
    } catch (failure: unknown) {
      setError(getApiErrorMessage(failure, 'The question didn’t go through. Check your connection and ask again.'))
    } finally {
      setAsking(false)
    }
  }

  return <section className="viewer" aria-label="Document comparison">
    <header className="viewer-head">
      <h1>Compare {selectedDocs.length} files</h1>
      <ul className="picked" aria-label="Selected files">
        {selectedDocs.map(doc => {
          const name = doc.original_filename || doc.filename
          return <li key={doc.id}><span>{name.replace(/_/g, ' ')}</span>
            <button type="button" onClick={() => onDeselectDoc(doc.id)} aria-label={`Remove ${name} from selection`}>×</button></li>
        })}
        <li><button type="button" className="link" onClick={onClearAll}>Clear selection</button></li>
      </ul>
    </header>

    {!isDemo && <RuntimeNotice />}
    <AskForm label="Comparative question" placeholder="Ask across these files" value={question} onChange={setQuestion} onAsk={() => void ask()} busy={asking} disabled={!ready || closed.length > 0} maxLength={2000} />
    {!ready && <p className="files-note" role="status">Wait until every file is ready, or remove the ones that aren’t.</p>}
    {closed.length > 0 && <p className="files-note" role="status">You can read but not ask about {closed.map(doc => doc.original_filename || doc.filename).join(', ')}. Remove {closed.length === 1 ? 'it' : 'them'} to ask the others.</p>}
    {error && <p className="notice is-bad" role="alert">{error}</p>}
    {!answers.length && ready && !closed.length && <div className="starters">
      <p>Or start with one of these</p>
      {(isDemo && known.length ? known : suggestions).map(prompt => <button key={prompt} type="button" disabled={asking} onClick={() => void ask(prompt)}>{prompt}</button>)}
    </div>}
    <div className="answers" aria-live="polite">
      {answers.map((answer, i) => <Answer key={`${answer.query_id}-${answers.length - i}`} result={answer} file={{ id: '', name: '' }} isDemo={isDemo} startClosed={i > 0}
        suggestions={suggestionsFor(names, answer.question).map(question => ({ label: question, question }))} onAsk={next => void ask(next)} busy={asking} />)}
    </div>
  </section>
}
