import { useCallback, useMemo, useState } from 'react'
import { useInfiniteQuery, useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { useNavigate } from 'react-router-dom'
import { documentsApi, analyticsApi, billingApi } from '../services/api'
import { showApiError } from '../services/toasts'
import { useAuthStore } from '../store/authStore'
import { useMultiDocumentProgress } from '../hooks/useDocumentProgress'
import UploadZone from '../components/dashboard/UploadZone'
import DocumentList from '../components/dashboard/DocumentList'
import DocumentViewer from '../components/dashboard/DocumentViewer'
import MultiDocViewer from '../components/dashboard/MultiDocViewer'
import EvalModal from '../components/dashboard/EvalModal'
import StatsBar from '../components/dashboard/StatsBar'
import toast from 'react-hot-toast'
import type { DocumentItem } from '../types'

import SampleLibrary from '../components/dashboard/SampleLibrary'

export default function Dashboard() {
  const { user, logout } = useAuthStore()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const isDemo = user?.is_demo ?? false
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([])
  const [showEval, setShowEval] = useState(false)
  const [sidebarOpen, setSidebarOpen] = useState(!user?.is_demo)
  const [startingQuestion, setStartingQuestion] = useState('')

  const library = useInfiniteQuery({
    queryKey: ['documents'],
    initialPageParam: 1,
    queryFn: async ({ pageParam }) => {
      const { data } = await documentsApi.list(pageParam)
      return data as { items: DocumentItem[]; page: number; pages: number; total: number }
    },
    getNextPageParam: last => last.page < last.pages ? last.page + 1 : undefined,
    refetchInterval: query => query.state.data?.pages.some(page =>
      page.items.some(doc => doc.status === 'pending' || doc.status === 'processing')
    ) ? 10_000 : false,
    refetchOnWindowFocus: 'always',
  })
  // Uploads between page requests can shift a row onto both pages.
  const documents = useMemo(() => {
    const items = library.data?.pages.flatMap(page => page.items) ?? []
    return [...new Map(items.map(doc => [doc.id, doc])).values()]
  }, [library.data])

  // Fetch user stats
  const { data: stats } = useQuery({
    enabled: !isDemo,
    queryKey: ['myStats'],
    queryFn: () => analyticsApi.myStats().then(r => r.data),
  })

  // Fetch billing status (for tier badge + limit checking)
  const { data: billingStatus } = useQuery({
    enabled: !isDemo,
    queryKey: ['billingStatus'],
    queryFn: () => billingApi.getStatus().then(r => r.data),
    staleTime: 60_000,
  })

  const isPro = billingStatus?.is_pro ?? false

  // ─── WebSocket progress for all processing documents ───────────────────
  const refreshProgress = useCallback(() => {
    qc.invalidateQueries({ queryKey: ['documents'] })
    qc.invalidateQueries({ queryKey: ['myStats'] })
  }, [qc])
  const progressMap = useMultiDocumentProgress(documents, refreshProgress)

  // Upload mutation
  const uploadMutation = useMutation({
    mutationFn: (file: File) => documentsApi.upload(file),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ['documents'] })
      qc.invalidateQueries({ queryKey: ['billingStatus'] })
      toast.success(`"${res.data.filename}" uploaded — processing started`)
      setSelectedDocIds([res.data.id])
      if (window.matchMedia('(max-width: 760px)').matches) setSidebarOpen(false)
    },
    onError: (error: unknown) => showApiError(error, 'Upload failed', 'document-upload-error'),
  })

  // Delete mutation
  const deleteMutation = useMutation({
    mutationFn: (id: string) => documentsApi.delete(id),
    onSuccess: (_, deletedId) => {
      qc.invalidateQueries({ queryKey: ['billingStatus'] })
      qc.invalidateQueries({ queryKey: ['myStats'] })
      qc.invalidateQueries({ queryKey: ['documents'] })
      setSelectedDocIds(prev => prev.filter(id => id !== deletedId))
      toast.success('Document deleted')
    },
    onError: (error: unknown) => showApiError(error, 'Delete failed. Please retry.', 'document-delete-error'),
  })

  const selectedDocs = documents.filter(document => selectedDocIds.includes(document.id))

  const handleSelectDoc = (id: string, prompt = '') => {
    setStartingQuestion(prompt)
    setSelectedDocIds([id])
    if (window.matchMedia('(max-width: 760px)').matches) setSidebarOpen(false)
  }

  const handleToggleSelect = (id: string) => {
    setStartingQuestion('')
    setSelectedDocIds(prev =>
      prev.includes(id) ? prev.filter(x => x !== id) : prev.length < 5 ? [...prev, id] : prev
    )
  }

  const handleDeselectDoc = (id: string) => {
    setSelectedDocIds(prev => prev.filter(x => x !== id))
  }

  const handleClearAll = () => {
    setSelectedDocIds([])
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', height: '100vh', background: '#0f1117', color: '#fff', fontFamily: 'inherit' }}>

      {/* Top navbar */}
      <nav className="dashboard-nav" style={{
        height: '56px', borderBottom: '1px solid rgba(255,255,255,0.07)',
        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
        padding: '0 24px', flexShrink: 0, background: '#0f1117'
      }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <div style={{
            background: 'linear-gradient(135deg, #6366f1, #8b5cf6)',
            borderRadius: '8px', padding: '4px 8px', fontSize: '0.85rem', fontWeight: 700
          }}>DM</div>
          <span style={{ fontWeight: 600, fontSize: '1rem' }}>DocuMind</span>

          {/* Tier badge */}
          <span style={{
            fontSize: '0.6rem', fontFamily: 'monospace', padding: '2px 8px',
            borderRadius: '20px',
            background: isPro ? 'rgba(139,92,246,0.2)' : 'rgba(99,102,241,0.15)',
            color: isPro ? '#a78bfa' : '#818cf8',
            border: `1px solid ${isPro ? 'rgba(139,92,246,0.4)' : 'rgba(99,102,241,0.3)'}`,
            fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em',
          }}>
            {isDemo ? 'DEMO' : isPro ? 'PRO' : 'FREE'}
          </span>
        </div>
        <div className="dashboard-nav-actions" style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
          <button
            type="button"
            className="dashboard-sidebar-toggle"
            aria-expanded={sidebarOpen}
            onClick={() => setSidebarOpen(open => !open)}
            style={{
              fontSize: '0.78rem', padding: '8px 10px', borderRadius: '6px', background: 'transparent',
              border: '1px solid rgba(255,255,255,0.14)', color: '#d1d5db', cursor: 'pointer',
            }}
          >Documents</button>
          {/* Historical retrieval benchmark button */}
          <button
            onClick={() => setShowEval(true)}
            style={{
              fontSize: '0.78rem', padding: '6px 12px', borderRadius: '6px',
              background: 'rgba(99,102,241,0.15)', border: '1px solid rgba(99,102,241,0.35)',
              color: '#a5b4fc', cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px',
              fontWeight: 500,
            }}
            title="View stored retrieval results"
          >
            <span>🔬</span>
            <span>Retrieval benchmark</span>
          </button>

          {!isDemo && <button className="dashboard-billing" onClick={() => navigate('/billing')} style={{
            fontSize: '0.8rem', padding: '6px 14px', borderRadius: '6px',
            background: 'transparent', border: '1px solid rgba(255,255,255,0.1)',
            color: '#9ca3af', cursor: 'pointer'
          }}>Billing</button>}
          <span style={{ fontSize: '0.82rem', color: '#b5bdd0' }}>{user?.email}</span>
          <button onClick={logout} style={{
            fontSize: '0.8rem', padding: '6px 14px', borderRadius: '6px',
            background: 'transparent', border: '1px solid rgba(255,255,255,0.1)',
            color: '#9ca3af', cursor: 'pointer'
          }}>Sign out</button>
        </div>
      </nav>

      {/* Stats bar */}
      {!isDemo && <StatsBar stats={stats} />}

      {/* Main layout */}
      <div className="dashboard-main-layout" style={{ display: 'flex', flex: 1, overflow: 'hidden' }}>

        {/* Sidebar */}
        <aside className={`dashboard-sidebar ${sidebarOpen ? 'is-open' : ''}`} style={{
          width: '280px',
          flexShrink: 0,
          borderRight: '1px solid rgba(255,255,255,0.07)',
          display: 'flex', flexDirection: 'column',
          overflow: 'hidden',
          background: '#0f1117'
        }}>
          {isDemo ? (
            <div style={{ padding: '16px', color: '#c7d2fe', fontSize: '0.78rem', lineHeight: 1.5, borderBottom: '1px solid rgba(255,255,255,0.07)' }}>
              These sample files are read-only. <button className="workspace-link" onClick={() => { logout(); navigate('/register') }}>Create a workspace</button> to upload your own.
            </div>
          ) : (
            <div style={{ padding: '16px', borderBottom: '1px solid rgba(255,255,255,0.07)' }}>
              <UploadZone onDrop={(file) => uploadMutation.mutate(file)} loading={uploadMutation.isPending} />
            </div>
          )}
          <div style={{ flex: 1, overflow: 'auto' }}>
            <DocumentList
              documents={documents}
              loading={library.isLoading}
              total={library.data?.pages[0].total}
              selectedIds={selectedDocIds}
              onSelect={handleSelectDoc}
              onToggleSelect={handleToggleSelect}
              onDelete={(id) => deleteMutation.mutate(id)}
              readOnly={isDemo}
              progressMap={progressMap}
            />
            {library.hasNextPage && <button
              className="workspace-link"
              style={{ width: '100%', padding: '12px' }}
              onClick={() => library.fetchNextPage()}
              disabled={library.isFetching}
            >{library.isFetchNextPageError ? 'Retry loading more' : library.isFetchingNextPage ? 'Loading…' : 'Load more documents'}</button>}
          </div>
        </aside>

        {/* Main content */}
        <main style={{ minWidth: 0, flex: 1, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
          {isDemo && selectedDocs.length > 0 && <button className="workspace-link" style={{alignSelf:'flex-start', padding:12}} onClick={handleClearAll}>← Sample library</button>}
          {selectedDocs.length > 1 ? (
            <MultiDocViewer
              key={selectedDocIds.slice().sort().join(',')}
              selectedDocs={selectedDocs}
              onDeselectDoc={handleDeselectDoc}
              onClearAll={handleClearAll}
            />
          ) : selectedDocs.length === 1 ? (
            <DocumentViewer key={selectedDocs[0].id} doc={selectedDocs[0]} startingQuestion={startingQuestion} readOnly={isDemo} />
          ) : library.isLoadingError ? (
            <div className="demo-library" role="alert"><h2>Couldn’t load the document library</h2><button onClick={() => library.refetch()}>Try again</button></div>
          ) : library.isLoading ? (
            <p className="demo-library" role="status">Loading your documents…</p>
          ) : isDemo && documents.length > 0 ? (
            <SampleLibrary documents={documents} />
          ) : (
            <EmptyState docCount={documents.length} />
          )}
        </main>
      </div>

      {/* Retrieval benchmark modal */}
      {showEval && (
        <EvalModal onClose={() => setShowEval(false)} />
      )}
    </div>
  )
}

function EmptyState({ docCount }: { docCount: number }) {
  return (
    <div style={{ flex: 1, display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', color: '#aab2c3', padding: '40px' }}>
      <div style={{ fontSize: '4rem', marginBottom: '16px', opacity: 0.3 }}>📄</div>
      <h2 style={{ fontSize: '1.1rem', fontWeight: 600, color: '#b5bdd0', marginBottom: '8px' }}>
        {docCount === 0 ? 'Upload your first document' : 'Select a document'}
      </h2>
      <p style={{ fontSize: '0.85rem', color: '#aab2c3', textAlign: 'center', maxWidth: '340px' }}>
        {docCount === 0
          ? 'Drop a PDF, Word doc, or text file into the sidebar to get started'
          : 'Open a document to read its analysis or compare up to five files.'}
      </p>
    </div>
  )
}
