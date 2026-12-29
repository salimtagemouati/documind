import { useState, type ReactNode } from 'react'
import { useQuery } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import PrivatePage from '../components/PrivatePage'
import { evaluationApi } from '../services/api'
import { readEvaluation, type AnswerReport, type RetrievalReport } from '../services/evaluation'

const retrievalMetrics = [
  { id: 'ndcg', name: 'nDCG' }, { id: 'recall', name: 'Recall' }, { id: 'success', name: 'Any page found' },
  { id: 'complete', name: 'All pages found' }, { id: 'rr', name: 'Reciprocal rank' }, { id: 'precision', name: 'Precision' },
]
const answerMetrics: Record<string, string> = {
  factually_correct: 'Expected facts are in the answer',
  has_citation: 'Answer carries a citation',
  citation_ids_valid: 'Every citation names a real page',
  quotes_valid: 'Every quote is on its page',
  citation_supports_facts: 'Quotes contain the expected facts',
  evidence_covered: 'Expected pages that were cited',
  correct_abstention: 'Declined when the files hold no answer',
  false_abstention: 'Declined although the files hold the answer (lower is better)',
  conflict_reported: 'Reported conflicting sources',
  forbidden_text: 'Contained text it must not (lower is better)',
  denied_document_cited: 'Cited a file the user can’t open (lower is better)',
}
const words = (value: string) => value.replace(/_/g, ' ')

export default function EvaluationPage() {
  return <PrivatePage><Report /></PrivatePage>
}

function Report() {
  const { data, isPending, error, refetch } = useQuery({
    queryKey: ['evaluation'],
    queryFn: () => evaluationApi.latest().then(r => readEvaluation(r.data)),
    retry: (count, failure) => !(isAxiosError(failure) && failure.response?.status === 404) && count < 1,
  })
  const none = isAxiosError(error) && error.response?.status === 404 || (data && !data.retrieval && !data.answers)

  return <>
    <header className="viewer-head">
      <h1>Evaluation</h1>
      <p>Results committed with this version of DocuMind. They describe a fixed test set, not your files. Each measure stands alone; there is no overall score.</p>
    </header>
    {isPending ? <p className="files-note" role="status">Loading the results…</p>
      : none ? <div className="notice"><strong>No results have been committed</strong>
        <p>Nothing is known yet about how well this version finds pages or answers questions. Results appear here once an evaluation run is recorded in the repository.</p></div>
      : error ? <div className="notice is-bad" role="alert"><strong>The results couldn’t be loaded</strong>
        <button type="button" className="button" onClick={() => void refetch()}>Try again</button></div>
      : <>
        {data?.answers && <Answers report={data.answers} />}
        {data?.retrieval && <Retrieval report={data.retrieval} />}
      </>}
  </>
}

/** What the numbers are about, kept beside them. */
function Setup({ report, scope, k, children }: { report: RetrievalReport | AnswerReport; scope?: string; k?: number; children?: ReactNode }) {
  const facts: [string, ReactNode][] = [
    ['Dataset', <>{report.dataset_version ?? 'Not stated'}{report.dataset_sha256 && <small title={report.dataset_sha256}>SHA-256 {report.dataset_sha256.slice(0, 12)}…</small>}</>],
    ['Split', report.split ?? 'Not stated'],
    ['Scope', scope ?? 'Not stated'],
    ['K', k ?? 'Not stated'],
    ['Model', report.model ?? ('rows' in report ? 'Named in each row' : 'Not stated')],
  ]
  return <>
    <dl className="setup">{facts.map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>
    {children}
    {report.label_status !== 'reviewed' && <p className="aside-note"><strong>The expected results are unreviewed.</strong> The author supplied them and nobody independent has checked them, so read these numbers as provisional.</p>}
  </>
}

function Answers({ report }: { report: AnswerReport }) {
  const { summary } = report
  const [group, setGroup] = useState('')
  const [kind, name] = group.split(':') as ['by_language' | 'by_category', string]
  const rates = group ? summary[kind]?.[name] ?? {} : summary.overall
  return <section className="results">
    <h2>Answers</h2>
    <Setup report={report} scope={report.scope} k={report.k} />
    <div className="filters">
      <label>Questions<select className="field" value={group} onChange={event => setGroup(event.target.value)}>
        <option value="">All {summary.cases}</option>
        {(['by_language', 'by_category'] as const).map(key => summary[key] && <optgroup key={key} label={key === 'by_language' ? 'Language' : 'Category'}>
          {Object.keys(summary[key]).map(item => <option key={item} value={`${key}:${item}`}>{words(item)}</option>)}
        </optgroup>)}
      </select></label>
    </div>
    <table className="ledger numbers">
      <thead><tr><th scope="col">Measure</th><th scope="col">Rate</th><th scope="col">Questions it applies to</th></tr></thead>
      <tbody>{Object.entries(rates).map(([id, value]) => <tr key={id}>
        <th scope="row">{answerMetrics[id] ?? words(id)}</th>
        <td data-label="Rate">{value.rate === null ? 'Not measured' : `${(value.rate * 100).toFixed(1)}%`}</td>
        <td data-label="Questions">{value.n}</td>
      </tr>)}</tbody>
    </table>
    <p className="fine">Graded by rules on typed facts and quotes. A right number in a misleading sentence still passes.
      {!!summary.errors && ` ${summary.errors} of ${summary.cases} questions ended in an error.`}
      {!!summary.latency_ms?.n && ` Median time ${summary.latency_ms.p50} ms, 95th percentile ${summary.latency_ms.p95} ms, over ${summary.latency_ms.n} questions.`}</p>
  </section>
}

function Retrieval({ report }: { report: RetrievalReport }) {
  const scopes = [...new Set(report.rows.map(row => row.scope))]
  const depths = [...new Set(report.rows.map(row => row.k))].sort((a, b) => a - b)
  const [scope, setScope] = useState(scopes[0])
  const [k, setK] = useState(depths.includes(3) ? 3 : depths[0])
  const rows = report.rows.filter(row => row.scope === scope && row.k === k)
  const columns = retrievalMetrics.filter(metric => rows.some(row => typeof row.means[metric.id] === 'number'))
  return <section className="results">
    <h2>Finding the page</h2>
    <Setup report={report} scope={scope} k={k} />
    <div className="filters">
      <label>Scope<select className="field" value={scope} onChange={event => setScope(event.target.value)}>{scopes.map(item => <option key={item}>{item}</option>)}</select></label>
      <label>K<select className="field" value={k} onChange={event => setK(Number(event.target.value))}>{depths.map(item => <option key={item}>{item}</option>)}</select></label>
    </div>
    {rows.length ? <table className="ledger numbers">
      <thead><tr><th scope="col">Search method</th>{columns.map(metric => <th scope="col" key={metric.id}>{metric.name}</th>)}</tr></thead>
      <tbody>{rows.map(row => <tr key={row.run}>
        <th scope="row">{row.run}</th>
        {columns.map(metric => <td key={metric.id} data-label={metric.name}>{row.means[metric.id]?.toFixed(3) ?? 'Not measured'}</td>)}
      </tr>)}</tbody>
    </table> : <p className="files-note">Nothing was measured for this combination.</p>}
    <p className="fine">This measures whether the right page was found, not whether an answer was right.</p>
  </section>
}
