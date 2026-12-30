import { useEffect, useId, useRef, useState } from 'react'
import { useSystemStatus } from '../hooks/useSystemStatus'
import { diagnose, providerName } from '../services/runtime'
import type { RuntimeStatus, SystemStatus } from '../types'
import { PRIVATE_GUIDE } from '../links'
import './platform.css'

const names = { private: 'Private', demo: 'Demo', cloud: 'Cloud' }

function about(status: SystemStatus) {
  if (status.mode === 'demo') return 'Answers are sentences quoted from the files. No language model writes them.'
  if (status.mode === 'cloud') return `Text from your documents and your questions is sent to an external provider (${providerName(status.generation.provider)}).`
  return status.external_processing === false ? 'Search and answers run without an external provider.' : ''
}

function Runtime({ part }: { part: RuntimeStatus }) {
  return <>{providerName(part.provider)}{part.model && <span className="model">{part.model}</span>}</>
}

function Details({ status }: { status: SystemStatus }) {
  const { generation, embeddings } = status
  // Cloud status comes from configuration alone, and says so in its detail.
  const state = (part: RuntimeStatus) => !part.available ? 'Not available' : status.mode === 'cloud' && part.detail ? part.detail : 'Available'
  const index = embeddings.provider === 'none' ? 'No search model in use'
    : !embeddings.available ? 'Not available'
    : embeddings.stale_documents ? `${embeddings.stale_documents} out of date`
    : status.mode === 'private' && embeddings.stale_documents === 0 ? embeddings.detail || 'Up to date' : state(embeddings)
  const extra = [
    generation.quantization,
    generation.context_tokens && `${generation.context_tokens.toLocaleString()} tokens of context`,
  ].filter(Boolean).join(', ')
  return <>
    {about(status) && <p>{about(status)}</p>}
    {status.mode === 'demo' && <p>The private version runs on your own computer. A local model writes the answers there, and it adds teams, file permissions and an audit log. <a className="link" href={PRIVATE_GUIDE} target="_blank" rel="noreferrer">Read the private setup guide</a></p>}
    {diagnose(status).map(item => <div className="notice is-bad" key={item.title}><strong>{item.title}</strong><p>{item.next}</p></div>)}
    <dl className="facts">
      <div><dt>Document text</dt><dd>{status.external_processing === true ? <strong>Leaves this deployment</strong>
        : status.external_processing === false ? 'Is not sent to an external provider' : 'Unknown'}</dd></div>
      <div><dt>Answers</dt><dd><Runtime part={generation} />{extra && <small>{extra}</small>}
        <small>{state(generation)}</small></dd></div>
      <div><dt>Search index</dt><dd><Runtime part={embeddings} />
        {!!embeddings.dimensions && <small>{embeddings.dimensions.toLocaleString()} dimensions{embeddings.index_version ? `, index ${embeddings.index_version}` : ''}</small>}
        <small>{index}</small></dd></div>
      {status.database && <div><dt>Database</dt><dd>{status.database}</dd></div>}
      {status.storage && <div><dt>Original files</dt><dd>{status.storage}</dd></div>}
    </dl>
  </>
}

/** Which mode the server is running in, as the server reports it. */
export default function ModeIndicator() {
  const { status, loading, failed, checking, refetch } = useSystemStatus()
  const [open, setOpen] = useState(false)
  const root = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)
  const id = useId()
  const attention = status ? diagnose(status).length > 0 : false
  const name = status ? names[status.mode] : loading ? 'Checking…' : 'Mode unknown'

  useEffect(() => {
    if (!open) return
    const outside = (event: PointerEvent) => { if (!root.current?.contains(event.target as Node)) setOpen(false) }
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setOpen(false)
      button.current?.focus()
    }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  return <div className="mode" ref={root}
    onBlur={event => { if (event.relatedTarget && !root.current?.contains(event.relatedTarget)) setOpen(false) }}>
    <button type="button" className="mode-button" ref={button} aria-expanded={open} aria-controls={id}
      onClick={() => { if (!open) void refetch(); setOpen(!open) }}>
      {name}{attention && <span className="mode-flag">!<span className="sr-only"> needs attention</span></span>}
    </button>
    {open && <section id={id} className="mode-panel" aria-label="Deployment status">
      <h2>{status ? `${names[status.mode]} mode` : loading ? 'Checking the deployment…' : 'Mode unknown'}</h2>
      {status ? <Details status={status} />
        : failed && <p>The server didn’t report its status, so DocuMind can’t say which model is in use or where document text goes.</p>}
      <button type="button" className="link" onClick={() => void refetch()} disabled={checking}>{checking ? 'Checking…' : 'Check again'}</button>
    </section>}
  </div>
}
