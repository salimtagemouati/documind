import { useState } from 'react'
import { ArrowLeft, ArrowUpRight, BookOpen, FileSearch, Files, Search, SearchX } from 'lucide-react'
import agreement from '../../samples/linden-agreement.pdf?url'
import { getApiErrorMessage, queryApi } from '../../services/api'
import type { DocumentItem, QueryAnswer, MultiQueryAnswer } from '../../types'
import './SampleLibrary.css'

const pdf = 'linden-agreement.pdf'
const contract = 'SaaS_Master_Services_Agreement_2025.txt'
const examples = [
  { files: [pdf], title: 'Check a page citation', question: 'How long does the warranty last?', icon: BookOpen },
  { files: [pdf, contract], title: 'Compare two agreements', question: 'What is the setup fee and the monthly uptime percentage?', icon: Files },
  { files: [pdf], title: 'Try a missing fact', question: 'Which spaceship launched?', icon: SearchX },
  { files: ['ApexGlobal_Q4_Financial_Performance.txt'], title: 'Quarterly earnings', question: 'How much revenue did ApexGlobal generate in Q4?', icon: Search },
  { files: ['QuantumDB_Distributed_Architecture_Spec.txt'], title: 'Database design', question: 'How long are the Raft election timeouts?', icon: FileSearch },
  { files: [contract], title: 'Cloud services', question: 'What monthly uptime percentage does the provider guarantee?', icon: Search },
]

function Evidence({ result, filename }: { result: QueryAnswer | MultiQueryAnswer; filename: string }) {
  const quoted = result.model_used === 'local/excerpts'
  return <section className="sample-results" aria-label="Search results">
    <small>{result.sources.length ? (quoted ? 'Matching excerpts' : 'Answer') : 'No matching evidence'}</small>
    <p>{result.answer}</p>
    {!result.sources.length && <p>Try another question using terms from the selected files.</p>}
    {result.sources.map((source, i) => {
      const name = 'document_name' in source ? String(source.document_name) : filename
      const quote = quoted && result.answer.split('\n\n').find(line => line.includes(`[Source ${i + 1}]`) || line.includes(`[Source ${i + 1},`))?.split(' [Source ')[0]
      const start = quote ? source.content.indexOf(quote) : -1
      return <details key={i} open={start >= 0 && name === pdf}>
        <summary>Source {i + 1} · {name.replace(/_/g, ' ')}{source.page_number && ` · Page ${source.page_number}`}</summary>
        <div>{quote && start >= 0 ? <>{source.content.slice(0, start)}<mark>{quote}</mark>{source.content.slice(start + quote.length)}</> : source.content}</div>
        {name === pdf && <a target="_blank" rel="noreferrer" href={`${agreement}#page=${source.page_number ?? 1}`}>Check original PDF ↗</a>}
      </details>
    })}
  </section>
}

export default function SampleLibrary({ documents }: { documents: DocumentItem[] }) {
  const [example, setExample] = useState<typeof examples[number]>()
  const [question, setQuestion] = useState('')
  const [answer, setAnswer] = useState<QueryAnswer | MultiQueryAnswer>()
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')

  async function ask(item: typeof examples[number], prompt: string) {
    if (busy || prompt.trim().length < 5) return
    setExample(item)
    setQuestion(prompt)
    setAnswer(undefined)
    setError('')
    setBusy(true)
    try {
      const ids = item.files.map(name => documents.find(doc => doc.filename === name)?.id)
      if (!ids.every((id): id is string => Boolean(id))) throw new Error()
      const response = ids.length === 1 ? await queryApi.ask(ids[0], prompt.trim()) : await queryApi.askMulti(ids, prompt.trim())
      setAnswer(response.data)
    } catch (failure) {
      setError(getApiErrorMessage(failure, 'Could not load the sample. Reopen the demo or try again.'))
    } finally {
      setBusy(false)
    }
  }

  return <section className="samples" key={example?.title ?? 'library'}>
    {!example ? <>
      <small>Read-only demo · {documents.length} fictional documents</small>
      <h1>Trace an answer to its source</h1>
      <p>Choose a question to run it against the sample library. Open a source to check the wording.</p>
      <div className="sample-grid">
        {examples.map(({icon: Icon, ...item}, i) => (
          <button key={item.title} onClick={() => ask(examples[i], item.question)}>
            <Icon size={22} aria-hidden="true"/><ArrowUpRight size={17} aria-hidden="true"/>
            <small>{item.title}</small><strong>{item.question}</strong>
          </button>
        ))}
      </div>
      <p>On the public demo, accounts and uploads reset when the server restarts. Use fictional files only.</p>
    </> : <>
      <button className="sample-back" onClick={() => setExample(undefined)} disabled={busy}><ArrowLeft size={16}/> Sample library</button>
      <h1>{example.title}</h1>
      <p>{example.files.map(name => name.replace(/_/g, ' ')).join(' · ')}</p>
      <form onSubmit={event => {event.preventDefault(); void ask(example, question)}}>
        <input aria-label="Question about the selected files" maxLength={1000} value={question} onChange={event => setQuestion(event.target.value)} disabled={busy}/>
        <button disabled={busy || question.trim().length < 5}>{busy ? 'Searching…' : 'Ask'}</button>
      </form>
      <div aria-live="polite">
        {error && <p role="alert">{error}</p>}
        {answer && <><h2>{answer.question}</h2><Evidence result={answer} filename={example.files[0]} /></>}
      </div>
    </>}
  </section>
}
