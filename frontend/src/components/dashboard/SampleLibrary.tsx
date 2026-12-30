import { useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import Answer from '../../evidence/Answer'
import { SAMPLE_PDF as pdf } from '../../evidence/originals'
import { suggestionsFor } from '../../evidence/suggestions'
import { getApiErrorMessage, queryApi } from '../../services/api'
import type { DocumentItem, MultiQueryAnswer, QueryAnswer } from '../../types'
import AskForm from './AskForm'

const contract = 'SaaS_Master_Services_Agreement_2025.txt'
const examples = [
  { files: [pdf], title: 'Check a page citation', question: 'How long does the warranty last?' },
  { files: [pdf, contract], title: 'Compare two agreements', question: 'What is the setup fee and the monthly uptime percentage?' },
  { files: [pdf], title: 'Try a missing fact', question: 'Which spaceship launched?' },
  { files: ['ApexGlobal_Q4_Financial_Performance.txt'], title: 'Read a financial report', question: 'How much revenue did ApexGlobal generate in Q4?' },
  { files: ['QuantumDB_Distributed_Architecture_Spec.txt'], title: 'Search a technical spec', question: 'How long are the Raft election timeouts?' },
  { files: [contract], title: 'Look up a service level', question: 'What monthly uptime percentage does the provider guarantee?' },
]
type Example = typeof examples[number]
const label = (name: string) => name.replace(/_/g, ' ')

export default function SampleLibrary({ documents }: { documents: DocumentItem[] }) {
  const [example, setExample] = useState<Example>()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<{ id: number; data: QueryAnswer | MultiQueryAnswer }>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const top = useRef<HTMLElement>(null)

  async function ask(item: Example, prompt: string) {
    if (busy || prompt.trim().length < 5) return
    setExample(item)
    setQuestion(prompt)
    setAnswer(undefined)
    setError('')
    setBusy(true)
    top.current?.scrollIntoView?.({ block: 'start' })
    try {
      const ids = item.files.map(name => documents.find(doc => doc.filename === name)?.id)
      if (!ids.every((id): id is string => Boolean(id))) throw new Error()
      const { data } = ids.length === 1 ? await queryApi.ask(ids[0], prompt.trim()) : await queryApi.askMulti(ids, prompt.trim())
      setQuestion('')
      setAnswer(previous => ({ id: (previous?.id ?? 0) + 1, data }))
    } catch (failure) {
      setError(getApiErrorMessage(failure, 'The sample didn’t load. Ask again, or reopen the demo.'))
    } finally {
      setBusy(false)
    }
  }

  const rows = (list: Example[]) => <ul className="samples-list">
    {list.map(item => <li key={item.title}><button type="button" disabled={busy} onClick={() => ask(item, item.question)}>
      <small>{item.title}</small><strong>{item.question}</strong><span>{item.files.map(label).join(' + ')}</span>
    </button></li>)}
  </ul>

  return <section className="viewer samples" ref={top}>
    {!example ? <>
      <header className="viewer-head">
        <h1>Pick a question. Check the page.</h1>
        <p>These run live against {documents.length} fictional files. Each answer opens beside its source, with the sentence marked. No language model runs here: the demo quotes the files, or says they don’t cover the question.</p>
      </header>
      {rows(examples)}
      <p className="files-note">Want to try your own? <Link className="link" to="/register">Create a temporary workspace</Link> and upload a file.</p>
    </> : <>
      <button type="button" className="link back" onClick={() => setExample(undefined)} disabled={busy}>Sample library</button>
      <header className="viewer-head">
        <h1>{example.title}</h1>
        <p>{example.files.map(label).join(' + ')}</p>
      </header>
      <AskForm label="Question about the selected files" placeholder="Ask something else" value={question} onChange={setQuestion} onAsk={() => void ask(example, question)} busy={busy} />
      <div className="answers" aria-live="polite">
        {error && <p className="notice is-bad" role="alert">{error}</p>}
        {busy && <p className="files-note" role="status">Searching the pages…</p>}
        {answer && <Answer key={answer.id} result={answer.data} file={{ id: '', name: example.files[0] }} isDemo busy={busy}
          suggestions={suggestionsFor(example.files, answer.data.question).map(question => ({ label: question, question }))} onAsk={next => void ask(example, next)} />}
      </div>
      {answer && <section className="samples-next">
        <h2>Try another</h2>
        {rows(examples.filter(item => item !== example).slice(0, 3))}
      </section>}
    </>}
  </section>
}
