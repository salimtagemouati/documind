import type { ReactNode } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { canAudit, useOrganization } from '../hooks/useOrganization'
import { useSystemStatus } from '../hooks/useSystemStatus'
import { useAuthStore } from '../store/authStore'
import Brand from './Brand'
import ModeIndicator from './ModeIndicator'
import './platform.css'

/** The bar over every signed-in page. `children` is the page's own control, such as the file list toggle. */
export default function WorkspaceBar({ children }: { children?: ReactNode }) {
  const { user, logout } = useAuthStore()
  const { isPrivate } = useSystemStatus()
  const { organizations, organization, choose } = useOrganization()
  const isDemo = user?.is_demo ?? false

  return <header className="workspace-bar">
    <Brand />
    {isPrivate && <nav aria-label="Workspace">
      <NavLink to="/dashboard">Documents</NavLink>
      <NavLink to="/organization">People</NavLink>
      {canAudit(organization) && <NavLink to="/audit">Audit log</NavLink>}
      <NavLink to="/evaluation">Evaluation</NavLink>
      {organizations.length > 1 && <select aria-label="Organization" value={organization?.id} onChange={event => choose(event.target.value)}>
        {organizations.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select>}
    </nav>}
    <div>
      {children}
      <ModeIndicator />
      <span className="who">{isDemo ? 'Read-only demo' : user?.email}</span>
      {isDemo && <Link className="link" to="/register">Create a workspace</Link>}
      <button type="button" className="link" onClick={logout}>{isDemo ? 'Leave' : 'Sign out'}</button>
    </div>
  </header>
}
