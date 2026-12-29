import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import { useOrganization } from '../hooks/useOrganization'
import { useSystemStatus } from '../hooks/useSystemStatus'
import type { Organization } from '../types'
import WorkspaceBar from './WorkspaceBar'
import '../pages/workspace.css'

/** A page that only exists where the server reports private mode. Elsewhere it leads back to the documents. */
export default function PrivatePage({ children }: { children: ReactNode }) {
  const { isPrivate, loading, failed, refetch } = useSystemStatus()
  if (!isPrivate && !loading && !failed) return <Navigate to="/dashboard" replace />
  return <div className="workspace">
    <WorkspaceBar />
    <div className="workspace-body">
      <main>
        {isPrivate ? <div className="viewer">{children}</div> : loading ? <p className="files-note" role="status">Loading…</p>
          : <div className="notice is-bad" role="alert">
            <strong>This page couldn’t be opened</strong>
            <p>The server didn’t report which mode it is running in.</p>
            <button type="button" className="button" onClick={() => void refetch()}>Try again</button>
          </div>}
      </main>
    </div>
  </div>
}

/** Waits for the memberships and hands over the current organization, or undefined when there is none. */
export function WithOrganization({ children }: { children: (organization: Organization | undefined) => ReactNode }) {
  const { organization, loading, failed, refetch } = useOrganization()
  if (loading) return <p className="files-note" role="status">Loading your organizations…</p>
  if (failed) return <div className="notice is-bad" role="alert">
    <strong>Your organizations couldn’t be loaded</strong>
    <button type="button" className="button" onClick={() => void refetch()}>Try again</button>
  </div>
  return <>{children(organization)}</>
}
