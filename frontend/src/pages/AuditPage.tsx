import { useState } from 'react'
import { useInfiniteQuery, useMutation, useQuery } from '@tanstack/react-query'
import PrivatePage, { WithOrganization } from '../components/PrivatePage'
import { saveBlob } from '../evidence/originals'
import { canAudit } from '../hooks/useOrganization'
import { getApiErrorMessage, organizationsApi } from '../services/api'
import type { AuditEvent, AuditFilters, Organization } from '../types'

const actions: Record<string, string> = {
  'auth.login': 'Signed in', 'auth.register': 'Created an account',
  'document.upload': 'Uploaded a file', 'document.open': 'Opened a file', 'document.delete': 'Deleted a file',
  'query.ask': 'Asked a question', 'query.answer': 'Got an answer', 'query.abstain': 'Got no answer',
  'permission.grant': 'Shared a file', 'permission.revoke': 'Took access away',
  'organization.create': 'Created the organization',
  'member.add': 'Added a person', 'member.update': 'Changed a role', 'member.remove': 'Removed a person',
  'group.create': 'Created a group', 'group.delete': 'Deleted a group',
  'group.member_add': 'Added someone to a group', 'group.member_remove': 'Took someone out of a group',
  'access.denied': 'Was refused access', 'provider.changed': 'Model provider changed', 'index.rebuild': 'Search index rebuilt',
  'evaluation.run': 'Evaluation run', 'audit.export': 'Exported the audit log',
}
const outcomes = { success: 'Done', denied: 'Refused', failure: 'Failed' }
const empty = { action: '', actor_user_id: '', outcome: '', from: '', to: '' }

/** Dates are whole days where the reader is; the end day is included. */
function toQuery(form: typeof empty): AuditFilters {
  const day = (value: string, add: number) => {
    if (!value) return undefined
    const [year, month, date] = value.split('-').map(Number)
    return new Date(year, month - 1, date + add).toISOString()
  }
  return {
    action: form.action || undefined, actor_user_id: form.actor_user_id || undefined, outcome: form.outcome || undefined,
    from: day(form.from, 0), to: day(form.to, 1),
  }
}

export default function AuditPage() {
  return <PrivatePage><WithOrganization>
    {organization => organization && canAudit(organization) ? <Log key={organization.id} organization={organization} /> : <header className="viewer-head">
      <h1>Audit log</h1>
      <p>{organization ? `Only owners, admins and auditors of ${organization.name} can read its audit log.` : 'An audit log belongs to an organization, and you aren’t in one yet.'}</p>
    </header>}
  </WithOrganization></PrivatePage>
}

const time = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'medium' })

function Log({ organization }: { organization: Organization }) {
  const org = organization.id
  const [form, setForm] = useState(empty)
  const filters = toQuery(form)
  const members = useQuery({ queryKey: ['members', org], queryFn: () => organizationsApi.members(org).then(r => r.data) })
  const log = useInfiniteQuery({
    queryKey: ['audit', org, form],
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam }) => organizationsApi.audit(org, filters, pageParam).then(r => r.data),
    getNextPageParam: last => last.next_cursor ?? undefined,
    staleTime: 0,
  })
  const csv = useMutation({
    mutationFn: () => organizationsApi.auditCsv(org, filters),
    onSuccess: ({ data }) => saveBlob(data, `audit-${new Date().toISOString().slice(0, 10)}.csv`),
  })
  const events = log.data?.pages.flatMap(page => page.items) ?? []
  const filtered = Object.values(form).some(Boolean)
  const set = (change: Partial<typeof empty>) => { csv.reset(); setForm({ ...form, ...change }) }
  const who = (event: AuditEvent) => {
    const person = members.data?.find(item => item.user_id === event.actor_user_id)
    return person ? person.full_name || person.email : event.actor_user_id ? `Someone no longer here (${event.actor_user_id.slice(0, 8)})` : 'The system'
  }

  return <>
    <header className="viewer-head with-action">
      <div>
        <h1>Audit log</h1>
        <p>Who did what in {organization.name}, and when. Questions, answers and file names are never recorded.</p>
      </div>
      <button type="button" className="button quiet" onClick={() => csv.mutate()} disabled={csv.isPending || !events.length}>{csv.isPending ? 'Preparing…' : 'Export CSV'}</button>
    </header>
    {csv.error && <p className="problem" role="alert">{getApiErrorMessage(csv.error, 'The export didn’t work. Please try again.')}</p>}

    <form className="filters" aria-label="Filter events" onSubmit={event => event.preventDefault()}>
      <label>Action<select className="field" value={form.action} onChange={event => set({ action: event.target.value })}>
        <option value="">Any</option>{Object.entries(actions).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <label>Person<select className="field" value={form.actor_user_id} onChange={event => set({ actor_user_id: event.target.value })}>
        <option value="">Anyone</option>{members.data?.map(item => <option key={item.user_id} value={item.user_id}>{item.full_name || item.email}</option>)}
      </select></label>
      <label>Result<select className="field" value={form.outcome} onChange={event => set({ outcome: event.target.value })}>
        <option value="">Any</option>{Object.entries(outcomes).map(([id, name]) => <option key={id} value={id}>{name}</option>)}
      </select></label>
      <label>From<input className="field" type="date" max={form.to || undefined} value={form.from} onChange={event => set({ from: event.target.value })} /></label>
      <label>To<input className="field" type="date" min={form.from || undefined} value={form.to} onChange={event => set({ to: event.target.value })} /></label>
      {filtered && <button type="button" className="link" onClick={() => set(empty)}>Clear filters</button>}
    </form>

    {log.isPending ? <p className="files-note" role="status">Loading events…</p> : log.isLoadingError ? <div className="notice is-bad" role="alert">
      <strong>The audit log couldn’t be loaded</strong><p>{getApiErrorMessage(log.error, 'Please try again.')}</p>
      <button type="button" className="button" onClick={() => log.refetch()}>Try again</button>
    </div> : !events.length ? <p className="files-note" role="status">{filtered ? 'Nothing matches these filters.' : 'Nothing has been recorded yet.'}</p> : <>
      <table className="ledger audit">
        <thead><tr><th scope="col">When</th><th scope="col">Who</th><th scope="col">What</th><th scope="col">Result</th><th scope="col">On</th></tr></thead>
        <tbody>{events.map(event => <tr key={event.id}>
          <td data-label="When"><time dateTime={event.occurred_at}>{time.format(new Date(event.occurred_at))}</time></td>
          <td data-label="Who">{who(event)}</td>
          <td data-label="What">{actions[event.action] ?? event.action}</td>
          <td data-label="Result" className={event.outcome === 'success' ? '' : 'is-bad'}>{outcomes[event.outcome] ?? event.outcome}{event.error_category && <small>{event.error_category.replace(/_/g, ' ')}</small>}</td>
          <td data-label="On">{event.resource_type ? <>{event.resource_type.replace(/_/g, ' ')}{event.resource_id && <small title={event.resource_id}>{event.resource_id.slice(0, 8)}</small>}</> : 'Nothing specific'}</td>
        </tr>)}</tbody>
      </table>
      {log.isFetchNextPageError && <p className="problem" role="alert">Older events couldn’t be loaded.</p>}
      {log.hasNextPage ? <button type="button" className="button quiet older" disabled={log.isFetchingNextPage} onClick={() => log.fetchNextPage()}>{log.isFetchingNextPage ? 'Loading…' : 'Load older events'}</button>
        : <p className="files-note">That’s the oldest event{filtered ? ' that matches' : ''}.</p>}
    </>}
    <p className="fine">DocuMind only ever adds to this log. Whoever administers the database could still change it. An export holds at most 10,000 events.</p>
  </>
}
