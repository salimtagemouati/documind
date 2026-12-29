import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ConfirmDialog } from '../components/Dialog'
import PrivatePage, { WithOrganization } from '../components/PrivatePage'
import { canAdminister, useOrganization } from '../hooks/useOrganization'
import { aRole, roles } from '../services/access'
import { getApiErrorMessage, organizationsApi } from '../services/api'
import { useAuthStore } from '../store/authStore'
import type { Group, Member, Organization, Role } from '../types'

const FAILED = 'That didn’t work. Nothing was changed.'
const roleIds = Object.keys(roles) as Role[]

export default function OrganizationPage() {
  return <PrivatePage><WithOrganization>
    {organization => organization ? <Admin key={organization.id} organization={organization} /> : <>
      <header className="viewer-head">
        <h1>Work with other people</h1>
        <p>An organization holds the people and groups you can share files with. Your personal files stay yours alone.</p>
      </header>
      <CreateOrganization />
    </>}
  </WithOrganization></PrivatePage>
}

function CreateOrganization({ onDone }: { onDone?: () => void }) {
  const client = useQueryClient()
  const { choose } = useOrganization()
  const [name, setName] = useState('')
  const create = useMutation({
    mutationFn: () => organizationsApi.create(name.trim()).then(r => r.data),
    onSuccess: async created => {
      await client.invalidateQueries({ queryKey: ['organizations'] })
      choose(created.id)
      onDone?.()
    },
  })
  return <form className="line-form" onSubmit={event => { event.preventDefault(); create.mutate() }}>
    <div><label htmlFor="organization-name">Organization name</label>
      <input id="organization-name" className="field" required maxLength={200} value={name} onChange={event => setName(event.target.value)} /></div>
    <button type="submit" className="button" disabled={!name.trim() || create.isPending}>{create.isPending ? 'Creating…' : 'Create organization'}</button>
    {onDone && <button type="button" className="button quiet" onClick={onDone}>Cancel</button>}
    {create.error && <p className="problem" role="alert">{getApiErrorMessage(create.error, FAILED)}</p>}
  </form>
}

function Admin({ organization }: { organization: Organization }) {
  const [tab, setTab] = useState<'people' | 'groups'>('people')
  const [creating, setCreating] = useState(false)
  const manages = canAdminister(organization)
  return <>
    <header className="viewer-head">
      <h1>{organization.name}</h1>
      <p>You’re {aRole(organization.role)} here. {!manages && 'Owners and admins manage people and groups. '}
        {!creating && <button type="button" className="link" onClick={() => setCreating(true)}>New organization</button>}</p>
    </header>
    {creating && <CreateOrganization onDone={() => setCreating(false)} />}
    <p className="aside-note"><strong>Being an owner or admin doesn’t open anyone’s files.</strong> A file stays closed to you until its owner, or someone they let share it, gives you access.</p>
    <div className="tabs" role="group" aria-label="Organization views">
      <button type="button" aria-pressed={tab === 'people'} onClick={() => setTab('people')}>People</button>
      <button type="button" aria-pressed={tab === 'groups'} onClick={() => setTab('groups')}>Groups</button>
    </div>
    {tab === 'people' ? <People organization={organization} manages={manages} /> : <Groups organization={organization} manages={manages} />}
  </>
}

const label = (person: { full_name?: string | null; email: string }) => person.full_name || person.email

function People({ organization, manages }: { organization: Organization; manages: boolean }) {
  const client = useQueryClient()
  const { user } = useAuthStore()
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('member')
  const [pending, setPending] = useState<{ member: Member; role?: Role }>()
  const [notice, setNotice] = useState('')
  const org = organization.id
  // Only owners may make or change owners.
  const assignable = organization.role === 'owner' ? roleIds : roleIds.filter(id => id !== 'owner')

  const members = useQuery({ queryKey: ['members', org], queryFn: () => organizationsApi.members(org).then(r => r.data) })
  const refresh = () => Promise.all([
    client.invalidateQueries({ queryKey: ['members', org] }),
    client.invalidateQueries({ queryKey: ['groups', org] }),
    client.invalidateQueries({ queryKey: ['groupMembers', org] }),
    client.invalidateQueries({ queryKey: ['organizations'] }),
  ])

  const add = useMutation({
    mutationFn: () => organizationsApi.addMember(org, email.trim(), role),
    onSuccess: () => { setNotice(`${email.trim()} added.`); setEmail(''); setRole('member'); return refresh() },
  })
  const change = useMutation({
    mutationFn: ({ member, role }: { member: Member; role?: Role }) =>
      role ? organizationsApi.setRole(org, member.user_id, role) : organizationsApi.removeMember(org, member.user_id),
    onSuccess: (_, { member, role }) => {
      setNotice(role ? `${label(member)} is now ${aRole(role)}.` : `${label(member)} removed.`)
      setPending(undefined)
      return refresh()
    },
  })

  function ask(member: Member, role?: Role) {
    change.reset()
    setNotice('')
    setPending({ member, role })
  }

  const self = pending?.member.user_id === user?.id
  // The server decides; this only says what to do about the refusal.
  const lastOwner = pending?.member.role === 'owner' && members.data?.filter(item => item.role === 'owner').length === 1

  return <>
    {manages && <form className="line-form" onSubmit={event => { event.preventDefault(); setNotice(''); add.mutate() }}>
      <div><label htmlFor="member-email">Add a person by email</label>
        <input id="member-email" className="field" type="email" required value={email} onChange={event => setEmail(event.target.value)} aria-describedby="member-help" /></div>
      <div className="narrow"><label htmlFor="member-role">Role</label>
        <select id="member-role" className="field" value={role} onChange={event => setRole(event.target.value as Role)}>
          {assignable.map(id => <option key={id} value={id}>{roles[id].name}</option>)}
        </select></div>
      <button type="submit" className="button" disabled={!email.trim() || add.isPending}>{add.isPending ? 'Adding…' : 'Add person'}</button>
      <p className="fine" id="member-help">They need a DocuMind account here first.</p>
      {add.error && <p className="problem" role="alert">{getApiErrorMessage(add.error, FAILED)}</p>}
    </form>}
    <p className="status-line" role="status">{notice}</p>

    {members.isPending ? <p className="files-note" role="status">Loading people…</p> : members.isError ? <LoadError what="The people here" retry={() => void members.refetch()} />
      : <table className="ledger people">
        <thead><tr><th scope="col">Person</th><th scope="col">Role</th>{manages && <th scope="col"><span className="sr-only">Actions</span></th>}</tr></thead>
        <tbody>{members.data.map(member => {
          const editable = manages && (organization.role === 'owner' || member.role !== 'owner')
          return <tr key={member.user_id}>
            <th scope="row">{label(member)}{member.user_id === user?.id && ' (you)'}{member.full_name && <small>{member.email}</small>}</th>
            <td data-label="Role">{editable
              ? <select aria-label={`Role of ${label(member)}`} value={member.role} onChange={event => ask(member, event.target.value as Role)}>
                {assignable.map(id => <option key={id} value={id}>{roles[id].name}</option>)}
              </select>
              : roles[member.role].name}</td>
            {manages && <td className="act">{editable && <button type="button" className="link" aria-label={`Remove ${label(member)}`} onClick={() => ask(member)}>Remove</button>}</td>}
          </tr>
        })}</tbody>
      </table>}

    <h2 className="section">What each role can do</h2>
    <dl className="facts">{roleIds.map(id => <div key={id}><dt>{roles[id].name}</dt><dd>{roles[id].about}</dd></div>)}</dl>

    {pending && <ConfirmDialog
      title={pending.role ? `Make ${label(pending.member)} ${aRole(pending.role)}?` : `Remove ${label(pending.member)}?`}
      action={pending.role ? 'Change role' : 'Remove'}
      destructive={!pending.role}
      busy={change.isPending}
      error={change.error ? `${getApiErrorMessage(change.error, FAILED).replace(/\.?$/, '.')}${lastOwner ? ' Make someone else an owner first.' : ''}` : undefined}
      onConfirm={() => change.mutate(pending)}
      onClose={() => setPending(undefined)}
    >
      {pending.role
        ? `${pending.role === 'member' ? 'A' : 'An'} ${roles[pending.role].name.toLowerCase()} c${roles[pending.role].about.slice(1)}${self ? ' This is your own role, so you may not be able to undo it.' : ''}`
        : `${self ? 'You' : 'They'} lose access to every file in ${organization.name}, including through groups. Files ${self ? 'you' : 'they'} uploaded stay here.`}
    </ConfirmDialog>}
  </>
}

function LoadError({ what, retry }: { what: string; retry: () => void }) {
  return <div className="notice is-bad" role="alert"><strong>{what} couldn’t be loaded</strong>
    <button type="button" className="button" onClick={retry}>Try again</button></div>
}

function Groups({ organization, manages }: { organization: Organization; manages: boolean }) {
  const client = useQueryClient()
  const org = organization.id
  const [name, setName] = useState('')
  const [open, setOpen] = useState<string>()
  const [removing, setRemoving] = useState<Group>()
  const groups = useQuery({ queryKey: ['groups', org], queryFn: () => organizationsApi.groups(org).then(r => r.data) })
  const refresh = () => client.invalidateQueries({ queryKey: ['groups', org] })
  const create = useMutation({ mutationFn: () => organizationsApi.createGroup(org, name.trim()), onSuccess: () => { setName(''); return refresh() } })
  const remove = useMutation({
    mutationFn: (group: Group) => organizationsApi.deleteGroup(org, group.id),
    onSuccess: () => { setRemoving(undefined); return refresh() },
  })

  return <>
    {manages && <form className="line-form" onSubmit={event => { event.preventDefault(); create.mutate() }}>
      <div><label htmlFor="group-name">New group</label>
        <input id="group-name" className="field" required maxLength={200} value={name} onChange={event => setName(event.target.value)} /></div>
      <button type="submit" className="button" disabled={!name.trim() || create.isPending}>{create.isPending ? 'Creating…' : 'Create group'}</button>
      {create.error && <p className="problem" role="alert">{getApiErrorMessage(create.error, FAILED)}</p>}
    </form>}
    {groups.isPending ? <p className="files-note" role="status">Loading groups…</p> : groups.isError ? <LoadError what="The groups" retry={() => void groups.refetch()} />
      : !groups.data.length ? <p className="files-note">No groups yet. Share a file with a group and everyone in it gets the same access.</p>
      : <ul className="groups">{groups.data.map(group => <li key={group.id}>
        <div className="group-head">
          <button type="button" className="group-name" aria-expanded={open === group.id} onClick={() => setOpen(open === group.id ? undefined : group.id)}>
            {group.name}<small>{group.member_count} {group.member_count === 1 ? 'person' : 'people'}</small>
          </button>
          {manages && <button type="button" className="link" aria-label={`Delete ${group.name}`} onClick={() => { remove.reset(); setRemoving(group) }}>Delete</button>}
        </div>
        {open === group.id && <GroupPeople org={org} group={group} manages={manages} />}
      </li>)}</ul>}
    {removing && <ConfirmDialog title={`Delete ${removing.name}?`} action="Delete group" destructive busy={remove.isPending}
      error={remove.error ? getApiErrorMessage(remove.error, FAILED) : undefined}
      onConfirm={() => remove.mutate(removing)} onClose={() => setRemoving(undefined)}>
      Everyone in it loses the access they had through this group. The people and the files stay.
    </ConfirmDialog>}
  </>
}

function GroupPeople({ org, group, manages }: { org: string; group: Group; manages: boolean }) {
  const client = useQueryClient()
  const [person, setPerson] = useState('')
  const people = useQuery({ queryKey: ['groupMembers', org, group.id], queryFn: () => organizationsApi.groupMembers(org, group.id).then(r => r.data) })
  const members = useQuery({ queryKey: ['members', org], queryFn: () => organizationsApi.members(org).then(r => r.data), enabled: manages })
  const change = useMutation({
    mutationFn: ({ id, add }: { id: string; add: boolean }) =>
      add ? organizationsApi.addGroupMember(org, group.id, id) : organizationsApi.removeGroupMember(org, group.id, id),
    onSuccess: () => {
      setPerson('')
      return Promise.all([
        client.invalidateQueries({ queryKey: ['groupMembers', org, group.id] }),
        client.invalidateQueries({ queryKey: ['groups', org] }),
      ])
    },
  })
  if (people.isPending) return <p className="files-note" role="status">Loading people…</p>
  if (people.isError) return <LoadError what="The people in this group" retry={() => void people.refetch()} />
  const outside = members.data?.filter(member => !people.data.some(item => item.user_id === member.user_id)) ?? []

  return <div className="group-people">
    {people.data.length ? <ul>{people.data.map(item => <li key={item.user_id}>
      <span>{label(item)}{item.full_name && <small>{item.email}</small>}</span>
      {manages && <button type="button" className="link" disabled={change.isPending} aria-label={`Take ${label(item)} out of ${group.name}`}
        onClick={() => change.mutate({ id: item.user_id, add: false })}>Take out</button>}
    </li>)}</ul> : <p className="files-note">Nobody is in this group yet.</p>}
    {manages && outside.length > 0 && <form className="line-form" onSubmit={event => { event.preventDefault(); if (person) change.mutate({ id: person, add: true }) }}>
      <div><label htmlFor={`add-${group.id}`}>Add to {group.name}</label>
        <select id={`add-${group.id}`} className="field" value={person} onChange={event => setPerson(event.target.value)}>
          <option value="">Choose a person…</option>
          {outside.map(item => <option key={item.user_id} value={item.user_id}>{label(item)}</option>)}
        </select></div>
      <button type="submit" className="button" disabled={!person || change.isPending}>Add</button>
    </form>}
    {change.error && <p className="problem" role="alert">{getApiErrorMessage(change.error, FAILED)}</p>}
  </div>
}
