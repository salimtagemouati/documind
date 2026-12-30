import { useSystemStatus } from '../hooks/useSystemStatus'
import { diagnose } from '../services/runtime'

/** Shown where questions are asked, so a stopped model is explained before a question fails. */
export default function RuntimeNotice() {
  const { status, checking, refetch } = useSystemStatus()
  const problems = status ? diagnose(status) : []
  if (!problems.length) return null
  return <div className="notice is-bad runtime" role="status">
    {problems.map(item => <div key={item.title}><strong>{item.title}</strong><p>{item.next}</p></div>)}
    <button type="button" className="link" onClick={() => void refetch()} disabled={checking}>{checking ? 'Checking…' : 'Check again'}</button>
  </div>
}
