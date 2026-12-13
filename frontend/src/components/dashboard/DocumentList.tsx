import { formatDistanceToNow } from 'date-fns'
import type { ProgressEvent } from '../../hooks/useDocumentProgress'

interface Doc {
  id: string
  original_filename?: string
  filename: string
  status: string
  file_type: string
  file_size_bytes: number
  created_at: string
}

interface Props {
  documents: Doc[]
  total?: number
  loading: boolean
  selectedId?: string | null
  selectedIds?: string[]
  onSelect: (id: string) => void
  onToggleSelect?: (id: string) => void
  onDelete: (id: string) => void
  progressMap?: Record<string, ProgressEvent>
  readOnly?: boolean
}

const statusColor: Record<string, string> = {
  ready: '#10b981',
  processing: '#f59e0b',
  pending: '#6b7280',
  failed: '#ef4444',
}

const statusLabel: Record<string, string> = {
  ready: '✓ Ready',
  processing: '⟳ Processing',
  pending: '· Queued',
  failed: '✗ Failed',
}

const stageColors: Record<string, string> = {
  extracting: '#6366f1',
  chunking: '#8b5cf6',
  embedding: '#06b6d4',
  analyzing: '#f59e0b',
  complete: '#10b981',
  error: '#ef4444',
}

function fmtSize(bytes: number) {
  if (bytes < 1024) return `${bytes}B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`
  return `${(bytes / 1024 / 1024).toFixed(1)}MB`
}

export default function DocumentList({
  documents,
  total = documents.length,
  loading,
  selectedId,
  selectedIds,
  onSelect,
  onToggleSelect,
  onDelete,
  progressMap = {},
  readOnly = false,
}: Props) {
  if (loading) {
    return (
      <div style={{ padding: '16px' }}>
        {[1, 2, 3].map(i => (
          <div key={i} style={{ height: '64px', background: 'rgba(255,255,255,0.04)', borderRadius: '8px', marginBottom: '8px', animation: 'pulse 1.5s infinite' }} />
        ))}
      </div>
    )
  }

  if (!documents.length) {
    return (
      <div style={{ padding: '24px 16px', textAlign: 'center', color: '#aab2c3', fontSize: '0.8rem' }}>
        No documents yet
      </div>
    )
  }

  const effectiveSelectedIds = selectedIds ?? (selectedId ? [selectedId] : [])

  return (
    <div style={{ padding: '8px' }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '4px 8px 8px' }}>
        <div style={{ fontSize: '0.65rem', fontFamily: 'monospace', color: '#aab2c3', textTransform: 'uppercase', letterSpacing: '0.1em' }}>
          Documents ({documents.length < total ? `${documents.length} of ${total}` : total})
        </div>
        {effectiveSelectedIds.length > 1 && (
          <span style={{
            fontSize: '0.62rem', background: 'rgba(99,102,241,0.2)', color: '#818cf8',
            padding: '2px 8px', borderRadius: '10px', fontWeight: 600
          }}>
            {effectiveSelectedIds.length} Selected
          </span>
        )}
      </div>
      {documents.map(doc => {
        const progress = progressMap[doc.id]
        const isProcessing = doc.status === 'processing' || doc.status === 'pending'
        const hasProgress = isProcessing && progress
        const isSelected = effectiveSelectedIds.includes(doc.id)

        return (
          <div
            key={doc.id}
            onClick={() => onSelect(doc.id)}
            style={{
              padding: '10px 12px',
              borderRadius: '8px',
              cursor: 'pointer',
              marginBottom: '2px',
              background: isSelected ? 'rgba(99,102,241,0.15)' : 'transparent',
              border: `1px solid ${isSelected ? 'rgba(99,102,241,0.3)' : 'transparent'}`,
              transition: 'all 0.1s',
              position: 'relative',
              display: 'flex',
              alignItems: 'flex-start',
              gap: '10px',
            }}
          >
            {onToggleSelect && (
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation()
                  onToggleSelect(doc.id)
                }}
                style={{
                  marginTop: '2px',
                  width: '18px',
                  height: '18px',
                  borderRadius: '4px',
                  border: `1.5px solid ${isSelected ? '#6366f1' : 'rgba(255,255,255,0.2)'}`,
                  background: isSelected ? '#6366f1' : 'rgba(255,255,255,0.03)',
                  color: '#fff',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  fontSize: '0.65rem',
                  cursor: 'pointer',
                  flexShrink: 0,
                  padding: 0,
                }}
                aria-label={`Compare ${doc.original_filename || doc.filename}`}
                aria-pressed={isSelected}
                disabled={!isSelected && effectiveSelectedIds.length >= 5}
                title={isSelected ? "Deselect" : "Select for multi-document cross-query"}
              >
                {isSelected ? '✓' : ''}
              </button>
            )}
            <div style={{ flex: 1, minWidth: 0, display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: '8px' }}>
              <div style={{ flex: 1, overflow: 'hidden' }}>
                <button type="button" onClick={(event) => { event.stopPropagation(); onSelect(doc.id) }} style={{
                  width: '100%', textAlign: 'left', border: 0, background: 'none', cursor: 'pointer',
                  fontSize: '0.82rem', fontWeight: 500, color: '#e5e7eb',
                  overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap'
                }}>
                  {doc.original_filename || doc.filename}
                </button>
                <div style={{ display: 'flex', gap: '8px', marginTop: '4px', alignItems: 'center' }}>
                  <span style={{
                    fontSize: '0.62rem', fontFamily: 'monospace',
                    color: statusColor[doc.status] || '#6b7280',
                  }}>
                    {statusLabel[doc.status] || doc.status}
                    {doc.status === 'processing' && !progress && <span style={{ animation: 'spin 1s linear infinite', display: 'inline-block' }}>…</span>}
                  </span>
                  <span style={{ fontSize: '0.62rem', color: '#aab2c3', fontFamily: 'monospace' }}>
                    {doc.file_type.toUpperCase()} · {fmtSize(doc.file_size_bytes)}
                  </span>
                </div>

                {/* ─── Real-time Progress Bar ─── */}
                {hasProgress && (
                  <div style={{ marginTop: '8px' }}>
                    {/* Progress message */}
                    <div style={{
                      fontSize: '0.6rem',
                      color: stageColors[progress.stage] || '#818cf8',
                      marginBottom: '4px',
                      fontWeight: 500,
                      overflow: 'hidden',
                      textOverflow: 'ellipsis',
                      whiteSpace: 'nowrap',
                    }}>
                      {progress.message}
                    </div>

                    {/* Progress bar track */}
                    <div style={{
                      width: '100%',
                      height: '3px',
                      background: 'rgba(255,255,255,0.06)',
                      borderRadius: '2px',
                      overflow: 'hidden',
                    }}>
                      {/* Progress bar fill */}
                      <div
                        style={{
                          width: '100%',
                          height: '100%',
                          background: `linear-gradient(90deg, ${stageColors[progress.stage] || '#6366f1'}, ${stageColors[progress.stage] || '#8b5cf6'}88)`,
                          borderRadius: '2px',
                          transform: `scaleX(${Math.min(100, Math.max(0, progress.progress)) / 100})`,
                          transformOrigin: 'left center',
                          transition: 'transform 0.5s ease-out',
                          position: 'relative',
                        }}
                      >
                        {/* Shimmer animation on the progress bar */}
                        <div style={{
                          position: 'absolute',
                          top: 0,
                          left: 0,
                          right: 0,
                          bottom: 0,
                          background: 'linear-gradient(90deg, transparent, rgba(255,255,255,0.3), transparent)',
                          animation: 'progressShimmer 1.5s infinite',
                        }} />
                      </div>
                    </div>

                    {/* Percentage */}
                    <div style={{
                      fontSize: '0.55rem',
                      color: '#aab2c3',
                      marginTop: '2px',
                      fontFamily: 'monospace',
                      textAlign: 'right',
                    }}>
                      {progress.progress}%
                    </div>
                  </div>
                )}

                {!hasProgress && (
                  <div style={{ fontSize: '0.6rem', color: '#aab2c3', marginTop: '2px' }}>
                    {formatDistanceToNow(new Date(doc.created_at), { addSuffix: true })}
                  </div>
                )}
              </div>
              {!readOnly && <button
                aria-label={`Delete ${doc.original_filename || doc.filename}`}
                onClick={e => {
                  e.stopPropagation()
                  if (window.confirm(`Delete “${doc.original_filename || doc.filename}” and its analysis and question history? This cannot be undone.`)) onDelete(doc.id)
                }}
                style={{
                  background: 'transparent', border: 'none', color: '#aab2c3',
                  cursor: 'pointer', padding: '2px 4px', fontSize: '0.75rem', borderRadius: '4px',
                  flexShrink: 0,
                }}
                title="Delete"
              >✕</button>}
            </div>
          </div>
        )
      })}

      {/* Inline keyframes for shimmer */}
      <style>{`
        @keyframes progressShimmer {
          0% { transform: translateX(-100%); }
          100% { transform: translateX(200%); }
        }
      `}</style>
    </div>
  )
}
