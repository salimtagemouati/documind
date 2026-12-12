import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  ArrowUp,
  ArrowUpRight,
  ChevronLeft,
  ChevronRight,
  FileText,
  FolderOpen,
  LockKeyhole,
  Search,
  X,
} from 'lucide-react'
import { search, type Source } from './search'
import { readFile } from './read'
import agreement from '../../../docs/demo/linden-agreement.pdf?url'
import './style.css'

const sample: Source = {
  name: 'Linden Service Agreement.pdf',
  sample: true,
  pages: [
    [
      '1. Installation',
      'Installation includes an on-site setup visit and calibration.',
      'The standard setup fee is $90.',
    ],
    [
      '2. Coverage',
      'The warranty lasts 24 months from the installation date.',
      'Replacement parts and labor are included.',
    ],
  ],
}
const questions = [
  'How long does the warranty last?',
  'What is the setup fee?',
  'Are replacement parts included?',
]

function Reader() {
  const [source, setSource] = useState(sample)
  const [input, setInput] = useState('')
  const [query, setQuery] = useState(questions[0])
  const [results, setResults] = useState(() => search(sample, questions[0]))
  const [index, setIndex] = useState(0)
  const [page, setPage] = useState(1)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const file = useRef<HTMLInputElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const viewer = useRef<HTMLElement>(null)
  const hit = results[index]
  useEffect(() => {
    const panel = viewer.current!
    const mark = panel.querySelector('mark')
    panel.scrollTop = mark
      ? mark.getBoundingClientRect().top -
        panel.getBoundingClientRect().top +
        panel.scrollTop -
        panel.clientHeight / 3
      : 0
  }, [page, hit, source])

  function ask(q: string, doc = source) {
    const matches = search(doc, q)
    setQuery(q)
    setInput('')
    setResults(matches)
    setIndex(0)
    setPage(matches[0]?.p ?? 0)
  }
  async function open(next?: File) {
    setError('')
    setBusy(true)
    try {
      const doc = next ? await readFile(next) : sample
      setSource(doc)
      ask(next ? '' : questions[0], doc)
      field.current?.focus()
    } catch (e) {
      setError(
        e instanceof Error
          ? e.message
          : 'Could not open file. Please try again.',
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <header>
        <nav>
          <strong>
            <svg width="32" height="32" viewBox="0 0 32 32" aria-hidden="true">
              <path
                fill="#cdff70"
                d="M1 6 14 10V31L1 26ZM17 10 31 4V25L17 31ZM5 0 17 4 26 1 15 7Z"
              />
            </svg>
            DocuMind
          </strong>
          <span>
            <LockKeyhole size={15} /> Files stay in your browser
          </span>
          <input
            hidden
            ref={file}
            type="file"
            accept=".pdf,.txt,.md"
            onChange={(e) => {
              const next = e.target.files?.[0]
              e.target.value = ''
              if (next) void open(next)
            }}
          />
          <button disabled={busy} onClick={() => file.current?.click()}>
            <FolderOpen size={18} />
            {busy ? 'Reading…' : 'Open file'}
          </button>
        </nav>
      </header>
      {error && (
        <div role="alert">
          {error}
          <button aria-label="Dismiss" onClick={() => setError('')}>
            <X size={16} />
          </button>
        </div>
      )}
      <main>
        <section>
          <small>
            <Search size={15} /> Document search
          </small>
          <h1>Ask your document.</h1>
          <p>Find the exact passage and check it in context.</p>
          <form
            onSubmit={(e) => {
              e.preventDefault()
              if (input.trim()) ask(input.trim())
            }}
          >
            <input
              ref={field}
              aria-label="Search document"
              spellCheck={false}
              autoComplete="off"
              maxLength={180}
              placeholder="Ask a question or enter keywords"
              value={input}
              onChange={(e) => setInput(e.target.value)}
            />
            <button aria-label="Search" disabled={!input.trim() || busy}>
              <ArrowUp />
            </button>
          </form>
          {source.sample && (
            <div className="prompts">
              {questions
                .filter((q) => q !== query)
                .map((q) => (
                  <button key={q} onClick={() => ask(q)}>
                    {q}
                    <ArrowUpRight size={14} />
                  </button>
                ))}
            </div>
          )}
          <div className="answer" aria-live="polite">
            {query && <h2>{query}</h2>}
            {hit ? (
              <>
                <blockquote>“{hit.text}”</blockquote>
                <div className="references">
                  <button
                    onClick={() => {
                      setPage(hit.p)
                      viewer.current?.focus()
                      viewer.current?.scrollIntoView({ block: 'nearest' })
                    }}
                  >
                    <FileText size={16} />
                    Page {hit.p + 1}
                    <ArrowUpRight size={14} />
                  </button>
                  {results.length > 1 && (
                    <span>
                      Match {index + 1} of {results.length}
                      {[-1, 1].map((step) => (
                        <button
                          key={step}
                          aria-label={
                            step < 0 ? 'Previous match' : 'Next match'
                          }
                          disabled={!results[index + step]}
                          onClick={() => {
                            setIndex(index + step)
                            setPage(results[index + step].p)
                          }}
                        >
                          {step < 0 ? <ChevronLeft /> : <ChevronRight />}
                        </button>
                      ))}
                    </span>
                  )}
                </div>
              </>
            ) : (
              <p>
                {query
                  ? 'No matching passage. Try a specific word or phrase from the document.'
                  : 'Ready to search. Enter a term from your file to find matching passages.'}
              </p>
            )}
          </div>
          <footer>
            Keyword search · PDF, TXT or MD up to 10 MB
            <br />
            Files stay on this device and clear on reload.{' '}
            {source.sample ? (
              <a href={agreement} target="_blank" rel="noreferrer">
                View sample PDF ↗
              </a>
            ) : (
              <button disabled={busy} onClick={() => open()}>
                Close file
              </button>
            )}
          </footer>
        </section>
        <aside>
          <div className="bar">
            <FileText size={19} />
            <b title={source.name}>{source.name}</b>
            {source.sample && <em>Sample</em>}
          </div>
          <article ref={viewer} tabIndex={0} aria-label="Source text">
            {source.sample && (
              <>
                <div className="letter">
                  <i />
                  LINDEN INSTRUMENTS
                </div>
                <h3>Service agreement</h3>
                {page === 0 && (
                  <p>Fictional sample for the DocuMind portfolio demo.</p>
                )}
              </>
            )}
            {source.pages[page].map((text, i) =>
              source.sample && !i ? (
                <h4 key={i}>
                  {hit?.p === page && hit.i === i ? <mark>{text}</mark> : text}
                </h4>
              ) : (
                <React.Fragment key={i}>
                  {hit?.p === page && hit.i === i ? (
                    <mark>{text}</mark>
                  ) : (
                    text
                  )}{' '}
                </React.Fragment>
              ),
            )}
            {!source.pages[page].length && 'No readable text on this page.'}
          </article>
          <div className="pager">
            Extracted text
            <span>
              <button
                aria-label="Previous page"
                disabled={!page}
                onClick={() => setPage(page - 1)}
              >
                <ChevronLeft />
              </button>
              {page + 1} / {source.pages.length}
              <button
                aria-label="Next page"
                disabled={page === source.pages.length - 1}
                onClick={() => setPage(page + 1)}
              >
                <ChevronRight />
              </button>
            </span>
          </div>
        </aside>
      </main>
    </>
  )
}
createRoot(document.getElementById('root')!).render(<Reader />)
