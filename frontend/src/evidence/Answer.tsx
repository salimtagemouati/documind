import { useCallback, useRef, useState, type ReactNode } from 'react'
import type { MultiQueryAnswer, QueryAnswer, SourceChunk } from '../types'
import { locateAll, parseAnswer, quotesFor } from './cite'
import { useOriginal } from './originals'
import PdfPage from './PdfPage'
import './evidence.css'

interface Props {
  result: QueryAnswer | MultiQueryAnswer
  /** The file behind a single-document answer. Multi-document sources name their own. */
  file: { id: string; name: string }
  isDemo?: boolean
  /** Older answers in a conversation start with their evidence closed. */
  startClosed?: boolean
}

const label = (name: string) => name.replace(/_/g, ' ')

function Marked({ text, quotes }: { text: string; quotes: string[] }) {
  const nodes: ReactNode[] = []
  let from = 0
  locateAll(quotes, text).forEach(([start, end]) => {
    nodes.push(text.slice(from, start), <mark key={start}>{text.slice(start, end)}</mark>)
    from = end
  })
  return <>{nodes}{text.slice(from)}</>
}

export default function Answer({ result, file, isDemo = false, startClosed = false }: Props) {
  const exists = (n: number) => n >= 1 && n <= result.sources.length
  const inline = [...new Set(parseAnswer(result.answer).flat().flatMap(part => part.sources))].filter(exists)
  // Quotes the server checked, for sources the text doesn't already point at.
  const unplaced = [...new Set(result.citations?.map(item => item.source))].filter(n => exists(n) && !inline.includes(n))
  const cited = [...inline, ...unplaced]
  const abstained = result.status === 'insufficient_evidence'
  const [active, setActive] = useState(cited[0] ?? 1)
  const [open, setOpen] = useState(!startClosed && !abstained)
  const [asText, setAsText] = useState(false)
  const [failed, setFailed] = useState<string[]>([])
  const proof = useRef<HTMLElement>(null)

  const nameOf = (source: SourceChunk) => 'document_name' in source ? String(source.document_name) : file.name
  const idOf = (source: SourceChunk) => 'document_id' in source ? String(source.document_id) : file.id
  const several = 'documents_queried' in result || new Set(result.sources.map(nameOf)).size > 1
  const quotedAnswer = result.model_used === 'local/excerpts'
  const fellBack = result.status === 'extractive_fallback' && !isDemo
  const disagrees = result.status === 'conflicting_evidence'
  const unclear = result.status === 'needs_clarification'

  const source = result.sources[active - 1]
  const original = useOriginal(source && idOf(source), source ? nameOf(source) : '', isDemo, open)
  const url = original.url && !failed.includes(original.url) ? original.url : undefined
  const page = source?.page_number ?? 1
  const checked = result.citations?.filter(item => item.source === active).map(item => item.quote) ?? []
  const quotes = checked.length ? checked : source ? quotesFor(result.answer, active) : []
  const onFail = useCallback(() => { if (url) setFailed(list => [...list, url]) }, [url])

  function show(n: number) {
    setActive(n)
    setOpen(true)
    // On a narrow screen the page sits below the answer.
    const still = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
    window.requestAnimationFrame(() => proof.current?.scrollIntoView?.({ block: 'nearest', behavior: still ? 'auto' : 'smooth' }))
  }

  const cite = (n: number) => result.sources[n - 1] &&
    <button key={n} type="button" className="cite" aria-pressed={open && active === n} onClick={() => show(n)}
      aria-label={`Show source ${n}, ${label(nameOf(result.sources[n - 1]))}${result.sources[n - 1].page_number ? `, page ${result.sources[n - 1].page_number}` : ''}`}>
      {result.sources[n - 1].page_number ? `p. ${result.sources[n - 1].page_number}` : `source ${n}`}
    </button>

  return <article className={`answer ${open && source ? 'has-proof' : ''}`}>
    <div className="answer-body">
      <h3>{result.question}</h3>
      <p className={`answer-kind ${abstained || fellBack || disagrees || unclear ? 'is-notable' : ''}`}>
        {!source ? 'No matching evidence' : abstained ? 'Not enough evidence' : disagrees ? 'The sources disagree' : unclear ? 'Which one do you mean?'
          : fellBack ? 'Quoted from the source, not a written answer'
          : quotedAnswer ? 'Quoted from the source' : 'Answer'}
      </p>
      {parseAnswer(result.answer).map((parts, i) => <p className="answer-text" key={i}>
        {parts.map((part, j) => <span key={j}>{part.text}{part.sources.map(cite)}</span>)}
      </p>)}
      {unplaced.length > 0 && <p className="answer-cites">{unplaced.map(cite)}</p>}
      {!source && <p className="answer-hint">DocuMind only answers from a passage it can show. Try words that appear in the {several ? 'files' : 'file'}.</p>}
      {source && abstained && <p className="answer-hint">The closest passages don’t settle this question, so DocuMind left it open. You can read them and judge for yourself.</p>}
      {source && fellBack && <p className="answer-hint">The model didn’t give an answer that could be checked against the {several ? 'files' : 'file'}. The text above is quoted word for word instead.</p>}
      {source && disagrees && <p className="answer-hint">Nothing in the {several ? 'files' : 'file'} says which version applies, so DocuMind shows each one and doesn’t choose.</p>}
      {source && unclear && <p className="answer-hint">The answer isn’t the same for each document. Ask again and name the company or document you mean.</p>}
      <p className="answer-meta">
        <span>{source ? 'Found' : 'Searched'} in {result.latency_ms} ms{result.from_cache && ', from cache'}
        {!quotedAnswer && result.tokens_used ? `, about ${result.tokens_used.toLocaleString()} tokens` : ''}</span>
        {source && !open && <button type="button" className="link" onClick={() => show(active)}>{abstained ? 'Show the closest passages' : 'Show the evidence'}</button>}
      </p>
    </div>

    {open && source && <section className="proof" ref={proof} aria-label="Evidence">
      {result.sources.length > 1 && <div className="proof-sources" role="group" aria-label="Sources">
        {result.sources.map((item, i) => <button key={i} type="button" aria-pressed={active === i + 1} onClick={() => show(i + 1)}>
          <span>Source {i + 1}{several ? ` · ${label(nameOf(item))}` : ''}{item.page_number ? ` · Page ${item.page_number}` : ''}</span>
          {cited.includes(i + 1) && <i className="cited" title="Cited in the answer"><span className="sr-only">cited</span></i>}
        </button>)}
      </div>}
      {url && !asText
        ? <PdfPage key={active} url={url} page={page} quotes={quotes} onFail={onFail} />
        : original.loading && !asText
        ? <div className="sheet sheet-pdf" aria-busy="true"><p className="sheet-wait" role="status">Opening page {page}…</p></div>
        : <div className="sheet sheet-text"><Marked text={source.content} quotes={quotes} /></div>}
      <footer>
        <span>{label(nameOf(source))}{source.page_number ? `, page ${source.page_number}` : ''}</span>
        {url && <button type="button" className="link" onClick={() => setAsText(value => !value)}>{asText ? 'Show the page' : 'Show extracted text'}</button>}
        {url && <a className="link" target="_blank" rel="noreferrer" href={`${url}#page=${page}`}>Open the PDF</a>}
      </footer>
    </section>}
  </article>
}
