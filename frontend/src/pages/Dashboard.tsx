import { useCallback, useMemo, useState } from 'react'
import { useInfiniteQuery, useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { documentsApi, analyticsApi } from '../services/api'
import { showApiError } from '../services/toasts'
import { useAuthStore } from '../store/authStore'
import { useMultiDocumentProgress } from '../hooks/useDocumentProgress'
import UploadZone from '../components/dashboard/UploadZone'
import DocumentList from '../components/dashboard/DocumentList'
import DocumentViewer from '../components/dashboard/DocumentViewer'
import MultiDocViewer from '../components/dashboard/MultiDocViewer'
import toast from 'react-hot-toast'
import type { DocumentItem, UsageStats } from '../types'
import Brand from '../components/Brand'
import SampleLibrary from '../components/dashboard/SampleLibrary'
import { rememberOriginal } from '../evidence/originals'
import './workspace.css'

export default function Dashboard() {
  const { user, logout } = useAuthStore()
  const qc = useQueryClient()
  const isDemo = user?.is_demo ?? false
  const [selectedDocIds, setSelectedDocIds] = useState<string[]>([])
  const [sidebarOpen, setSidebarOpen] = useState(false)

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

  const { data: usage } = useQuery<UsageStats>({
    enabled: !isDemo,
    queryKey: ['myStats'],
    queryFn: () => analyticsApi.myStats().then(r => r.data),
  })

  // ─── WebSocket progress for all processing documents ───────────────────
  const refreshProgress = useCallback(() => {
    qc.invalidateQueries({ queryKey: ['documents'] })
    qc.invalidateQueries({ queryKey: ['myStats'] })
  }, [qc])
  const progressMap = useMultiDocumentProgress(documents, refreshProgress)

  // Upload mutation
  const uploadMutation = useMutation({
    mutationFn: (file: File) => documentsApi.upload(file),
    onSuccess: (res, file) => {
      qc.invalidateQueries({ queryKey: ['documents'] })
      qc.invalidateQueries({ queryKey: ['myStats'] })
      rememberOriginal(res.data.id, file)
      setSelectedDocIds([res.data.id])
      if (window.matchMedia('(max-width: 860px)').matches) setSidebarOpen(false)
    },
    onError: (error: unknown) => showApiError(error, 'Upload failed', 'document-upload-error'),
  })

  // Delete mutation
  const deleteMutation = useMutation({
    mutationFn: (id: string) => documentsApi.delete(id),
    onSuccess: (_, deletedId) => {
      qc.invalidateQueries({ queryKey: ['myStats'] })
      qc.invalidateQueries({ queryKey: ['documents'] })
      setSelectedDocIds(prev => prev.filter(id => id !== deletedId))
      toast.success('Document deleted')
    },
    onError: (error: unknown) => showApiError(error, 'Delete failed. Please retry.', 'document-delete-error'),
  })

  const selectedDocs = documents.filter(document => selectedDocIds.includes(document.id))

  const handleSelectDoc = (id: string) => {
    setSelectedDocIds([id])
    if (window.matchMedia('(max-width: 860px)').matches) setSidebarOpen(false)
  }

  const handleToggleSelect = (id: string) => {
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

  return <div className="workspace">
    <header className="workspace-bar">
      <Brand />
      <div>
        <button type="button" className="link files-toggle" aria-expanded={sidebarOpen} aria-controls="files" onClick={() => setSidebarOpen(open => !open)}>
          {sidebarOpen ? 'Close files' : 'Files'}
        </button>
        <span className="who">{isDemo ? 'Read-only demo' : user?.email}</span>
        {isDemo && <Link className="link" to="/register">Create a workspace</Link>}
        <button type="button" className="link" onClick={logout}>{isDemo ? 'Leave' : 'Sign out'}</button>
      </div>
    </header>

    <div className="workspace-body">
      <aside id="files" className={sidebarOpen ? 'is-open' : ''} aria-label="Files">
        {!isDemo && documents.length > 0 && <UploadZone onDrop={file => uploadMutation.mutate(file)} loading={uploadMutation.isPending} />}
        <DocumentList
          documents={documents}
          loading={library.isLoading}
          total={library.data?.pages[0].total}
          selectedIds={selectedDocIds}
          onSelect={handleSelectDoc}
          onToggleSelect={handleToggleSelect}
          onDelete={id => deleteMutation.mutate(id)}
          readOnly={isDemo}
          progressMap={progressMap}
        />
        {library.hasNextPage && <button type="button" className="link more" onClick={() => library.fetchNextPage()} disabled={library.isFetching}>
          {library.isFetchNextPageError ? 'Retry loading more' : library.isFetchingNextPage ? 'Loading…' : 'Load more documents'}
        </button>}
        {usage && <p className="usage">
          {usage.documents_stored} of {usage.document_limit} files stored<br />
          {usage.queries_today} of {usage.daily_query_limit} questions asked today
        </p>}
      </aside>

      <main>
        {isDemo && selectedDocs.length > 0 && <button type="button" className="link back" onClick={handleClearAll}>Sample library</button>}
        {selectedDocs.length > 1 ? (
          <MultiDocViewer
            key={selectedDocIds.slice().sort().join(',')}
            selectedDocs={selectedDocs}
            onDeselectDoc={handleDeselectDoc}
            onClearAll={handleClearAll}
            isDemo={isDemo}
          />
        ) : selectedDocs.length === 1 ? (
          <DocumentViewer key={selectedDocs[0].id} doc={selectedDocs[0]} readOnly={isDemo} />
        ) : library.isLoadingError ? (
          <div className="notice is-bad" role="alert">
            <strong>Your files couldn’t be loaded</strong>
            <button type="button" className="button" onClick={() => library.refetch()}>Try again</button>
          </div>
        ) : library.isLoading ? (
          <p className="files-note" role="status">Loading your files…</p>
        ) : isDemo && documents.length > 0 ? (
          <SampleLibrary documents={documents} />
        ) : documents.length ? (
          <div className="viewer-head">
            <h1>Choose a file to ask about</h1>
            <p>Open one from the list, or tick up to five and ask across them.</p>
          </div>
        ) : (
          <div className="first-file">
            <div className="viewer-head">
              <h1>Add your first file</h1>
              <p>Once it’s read, ask a question and the answer opens at its page.</p>
            </div>
            <UploadZone onDrop={file => uploadMutation.mutate(file)} loading={uploadMutation.isPending} />
          </div>
        )}
      </main>
    </div>
  </div>
}
