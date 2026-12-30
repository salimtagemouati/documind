import { formatDistanceToNow } from 'date-fns'
import type { ProgressEvent } from '../../hooks/useDocumentProgress'
import { may } from '../../services/access'
import type { DocumentItem } from '../../types'

interface Props {
  documents: DocumentItem[]
  total?: number
  loading: boolean
  selectedIds: string[]
  onSelect: (id: string) => void
  onToggleSelect: (id: string) => void
  onDelete: (id: string) => void
  progressMap?: Record<string, ProgressEvent>
  readOnly?: boolean
  /** Who can see each file, where organizations exist. */
  audienceOf?: (doc: DocumentItem) => string
}

function fmtSize(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

export default function DocumentList({
  documents, total = documents.length, loading, selectedIds, onSelect, onToggleSelect, onDelete, progressMap = {}, readOnly = false, audienceOf,
}: Props) {
  if (loading) return <p className="files-note" role="status">Loading files…</p>
  if (!documents.length) return <p className="files-note">Your files will be listed here.</p>

  return <div className="files">
    <h2>
      {documents.length < total ? `${documents.length} of ${total}` : total} {total === 1 ? 'file' : 'files'}
      {documents.length > 1 && <small>Tick two or more to compare</small>}
    </h2>
    <ul>
      {documents.map(doc => {
        const name = doc.original_filename || doc.filename
        const working = doc.status === 'processing' || doc.status === 'pending'
        const progress = working ? progressMap[doc.id] : undefined
        const selected = selectedIds.includes(doc.id)
        return <li key={doc.id} className={selected ? 'is-selected' : ''}>
          <button type="button" className="tick" aria-label={`Compare ${name}`} aria-pressed={selected}
            disabled={!selected && selectedIds.length >= 5} title={selected ? 'Remove from selection' : 'Select to compare'}
            onClick={() => onToggleSelect(doc.id)} />
          <button type="button" className="file" title={name} onClick={() => onSelect(doc.id)}>
            <strong>{name.replace(/_/g, ' ')}</strong>
            <small className={doc.status === 'failed' ? 'is-bad' : ''}>
              {doc.status === 'failed' ? 'Couldn’t be read' : working ? progress?.message ?? (doc.status === 'pending' ? 'Waiting to start' : 'Reading the file') :
                `${doc.file_type.toUpperCase()}, ${fmtSize(doc.file_size_bytes)}${readOnly ? '' : `, ${formatDistanceToNow(new Date(doc.created_at), { addSuffix: true })}`}`}
            </small>
            {audienceOf && <small className="audience">{audienceOf(doc)}</small>}
            {working && <span className={`file-progress ${progress ? '' : 'is-unknown'}`}>
              <i style={progress && { transform: `scaleX(${Math.min(100, Math.max(0, progress.progress)) / 100})` }} />
            </span>}
          </button>
          {!readOnly && may(doc, 'delete') && <button type="button" className="remove" aria-label={`Delete ${name}`} title="Delete" onClick={() => {
            if (window.confirm(`Delete “${name}” and its analysis and question history? This cannot be undone.`)) onDelete(doc.id)
          }}>×</button>}
        </li>
      })}
    </ul>
  </div>
}
