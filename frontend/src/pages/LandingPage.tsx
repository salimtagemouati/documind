import { useEffect } from 'react'
import { Link } from 'react-router-dom'
import Brand from '../components/Brand'
import Specimen from '../components/Specimen'
import { PRIVATE_GUIDE, REPO } from '../links'
import { prewarmApi } from '../services/api'
import '../evidence/evidence.css'
import './LandingPage.css'

const code = (path: string) => `${REPO}/blob/main/${path}`

const steps = [
  { title: 'Split', text: 'Text is cut into passages that keep their physical page number. PDFs are parsed in a separate process with time and memory limits.', file: 'backend/app/services/document_processor.py' },
  { title: 'Find', text: 'PostgreSQL blends vector similarity with full-text search. The demo runs on SQLite with word matching, so it needs no model key.', file: 'backend/app/services/rag_service.py' },
  { title: 'Answer', text: 'A model writes from those passages only. The demo has no model: it quotes the sentences that match, or says the files don’t cover the question.', file: 'backend/app/services/ai_service.py' },
  { title: 'Check', text: 'Source numbers and pages are compared with what was retrieved. If the references don’t hold up, there is no answer.', file: 'backend/app/services/ai_service.py' },
]

const results = [
  { name: 'Character n-gram TF-IDF', dev: 0.939, test: 0.945 },
  { name: 'BM25', dev: 0.920, test: 0.899 },
  { name: 'DocuMind on SQLite', dev: 0.854, test: 0.850, own: true },
]

const problems = [
  { title: 'Eight requests, one question left', text: 'The daily limit is claimed in a single conditional update, and handed back if the request fails. Against real PostgreSQL, eight simultaneous requests used exactly one slot.', file: 'backend/app/services/quota_service.py' },
  { title: 'A worker dies halfway through a file', text: 'Each upload holds a lease that expires. Another worker picks it up, and a late one can’t overwrite the finished result.', file: 'backend/app/services/ingestion.py' },
  { title: 'A page quietly drops out of the results', text: 'pagegold, the evaluator built alongside this app, compares ranked pages between versions and fails the build when a supporting page goes missing.', file: 'eval/README.md' },
]

export default function LandingPage() {
  useEffect(() => { void prewarmApi() }, [])

  return <div className="landing">
    <header className="landing-bar">
      <Brand />
      <nav aria-label="Main">
        <a href="#how">How it works</a>
        <a href="#benchmark">Benchmark</a>
        <a href={REPO}>Code</a>
        <Link to="/login">Sign in</Link>
      </nav>
    </header>

    <main>
      <section className="hero">
        <div className="hero-copy">
          <h1>Answers that open to the page they came from</h1>
          <p>Ask a question across your PDF, Word and text files. DocuMind shows the page and marks the sentence, so you can check it yourself.</p>
          <div className="hero-actions">
            <Link to="/demo" className="button">Open the live demo</Link>
            <Link to="/register" className="button quiet">Use your own files</Link>
          </div>
        </div>
        <Specimen />
      </section>

      <section className="band" id="how">
        <h2>From question to page</h2>
        <ol className="steps">
          {steps.map(step => <li key={step.title}>
            <h3>{step.title}</h3>
            <p>{step.text}</p>
            <a className="link" href={code(step.file)}>{step.file.split('/').pop()}</a>
          </li>)}
        </ol>
        <p className="band-note">The private version runs on your own computer: a local model writes the answers, files are shared by permission and an audit log records who did what. It isn’t part of this site. <a className="link" href={PRIVATE_GUIDE}>Read the private setup guide</a></p>
      </section>

      <section className="benchmark" id="benchmark">
        <div>
          <h2>Measured, including where it loses</h2>
          <p>Two simple baselines still rank pages better than the SQLite search in this app. It misses evidence when the question and the document are in different languages.</p>
          <p><a className="link" href={code('eval/EXPERIMENTS.md')}>Read the experiment log</a></p>
        </div>
        <figure>
          <table>
            <thead><tr><th scope="col">Retriever</th><th scope="col">Dev</th><th scope="col">Held-out test</th></tr></thead>
            <tbody>{results.map(row => <tr key={row.name} className={row.own ? 'own' : ''}>
              <th scope="row">{row.name}</th>
              <td>{row.dev.toFixed(3)}</td>
              <td><span className="bar" style={{ width: `${row.test * 100}%` }} aria-hidden="true" />{row.test.toFixed(3)}</td>
            </tr>)}</tbody>
          </table>
          <figcaption>nDCG@3 on documind-retrieval-v2, selected-document scope, 40 questions with evidence per split. Bars show the test split from 0 to 1. This measures finding the page, not answer quality. Labels were drafted with AI and have not been independently reviewed.</figcaption>
        </figure>
      </section>

      <section className="problems">
        <h2>The parts that were hard</h2>
        {problems.map(problem => <article key={problem.title}>
          <h3>{problem.title}</h3>
          <div><p>{problem.text}</p><a className="link" href={code(problem.file)}>{problem.file}</a></div>
        </article>)}
      </section>
    </main>

    <footer className="landing-end">
      <h2>Ask it something it can’t answer.</h2>
      <Link to="/demo" className="button">Open the live demo</Link>
      <p>
        Built by <a className="link" href="https://salimtagemouati.dev">Salim Tagemouati</a>.
        FastAPI, PostgreSQL and React, <a className="link" href={REPO}>MIT licensed</a>.
      </p>
    </footer>
  </div>
}
