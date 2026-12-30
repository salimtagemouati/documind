import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { documentsApi, getApiErrorMessage, organizationsApi } from '../services/api'
import { may, permissionName, permissions } from '../services/access'
import type { DocumentItem, DocumentPermission, Grant } from '../types'
import Dialog from './Dialog'

interface Props {
  doc: DocumentItem & { organization_id: string }
  onClose: () => void
}

export default function ShareDialog({ doc, onClose }: Props) {
  const client = useQueryClient()
  const [grantee, setGrantee] = useState('')
  const [chosen, setChosen] = useState<DocumentPermission[]>(['query'])
  const [notice, setNotice] = useState('')
  const name = (doc.original_filename || doc.filename).replace(/_/g, ' ')

  const access = useQuery({
    queryKey: ['access', doc.id],
    queryFn: () => documentsApi.access(doc.id).then(r => r.data),
    retry: false,
    staleTime: 0,
  })
  const canShare = access.data?.can_share === true
  const org = doc.organization_id
  const members = useQuery({ queryKey: ['members', org], queryFn: () => organizationsApi.members(org).then(r => r.data), enabled: canShare })
  const groups = useQuery({ queryKey: ['groups', org], queryFn: () => organizationsApi.groups(org).then(r => r.data), enabled: canShare })

  const [type, id] = grantee.split(':') as ['user' | 'group', string]
  const held = access.data?.grants.filter(item => item.grantee_type === type && item.grantee_id === id).map(item => item.permission) ?? []
  const adding = chosen.filter(item => !held.includes(item) && may(doc, item))

  const refresh = () => client.invalidateQueries({ queryKey: ['access', doc.id] })
  const grant = useMutation({
    mutationFn: () => documentsApi.grant(doc.id, type, id, adding),
    onSuccess: () => {
      setNotice('Access given.')
      setGrantee('')
      setChosen(['query'])
      return refresh()
    },
  })
  const revoke = useMutation({
    mutationFn: (item: Grant) => documentsApi.revoke(doc.id, item.id),
    onSuccess: (_, item) => {
      setNotice(`${item.grantee_name} no longer has “${permissionName(item.permission)}”.`)
      return refresh()
    },
  })
  const failure = grant.error ?? revoke.error

  const refused = access.data?.can_share === false
    || (isAxiosError(access.error) && [403, 404].includes(access.error.response?.status ?? 0))

  const people = [...new Map((access.data?.grants ?? []).map(item => [`${item.grantee_type}:${item.grantee_id}`, item])).values()]

  return <Dialog title="Share this file" onClose={onClose} wide>
    <p className="dialog-lead">{name}</p>
    {refused ? <div className="notice">
      <strong>You can’t change who sees this file</strong>
      <p>{access.data?.owner.email ? `Ask its owner, ${access.data.owner.email}, or someone they let share it.` : 'Ask its owner, or someone they let share it.'}</p>
    </div> : access.isError ? <div className="notice is-bad" role="alert">
      <strong>Who has access couldn’t be loaded</strong>
      <button type="button" className="button" onClick={() => access.refetch()}>Try again</button>
    </div> : !access.data ? <p className="files-note" role="status">Loading who has access…</p> : <>
      <form className="share-form" onSubmit={event => {
        event.preventDefault()
        setNotice('')
        revoke.reset()
        if (adding.length) grant.mutate()
      }}>
        <label htmlFor="grantee">Person or group</label>
        <select id="grantee" className="field" required value={grantee} onChange={event => setGrantee(event.target.value)}>
          <option value="">{members.isError || groups.isError ? 'The list couldn’t be loaded' : 'Choose…'}</option>
          {!!groups.data?.length && <optgroup label="Groups">
            {groups.data.map(item => <option key={item.id} value={`group:${item.id}`}>{item.name} ({item.member_count})</option>)}
          </optgroup>}
          <optgroup label="People">
            {members.data?.filter(item => item.user_id !== access.data.owner.user_id).map(item =>
              <option key={item.user_id} value={`user:${item.user_id}`}>{item.full_name ? `${item.full_name}, ${item.email}` : item.email}</option>)}
          </optgroup>
        </select>
        <fieldset>
          <legend>They can</legend>
          {permissions.map(item => {
            const already = held.includes(item.id)
            const allowed = may(doc, item.id)
            return <label key={item.id}>
              <input type="checkbox" checked={already || (allowed && chosen.includes(item.id))} disabled={already || !allowed}
                onChange={event => setChosen(event.target.checked ? [...chosen, item.id] : chosen.filter(other => other !== item.id))} />
              <span>{item.name}<small>{already ? 'They already have this.' : allowed ? item.about : 'You don’t have this yourself, so you can’t give it.'}</small></span>
            </label>
          })}
        </fieldset>
        <button type="submit" className="button" disabled={!grantee || !adding.length || grant.isPending}>{grant.isPending ? 'Giving access…' : 'Give access'}</button>
      </form>
      <p className="share-status" role="status">{notice}</p>
      {failure && <p className="problem" role="alert">{getApiErrorMessage(failure, 'That didn’t work. Nothing was changed.')}</p>}

      <h3>Who has access</h3>
      <ul className="access">
        <li><strong>{access.data.owner.email}</strong><small>Owner, can do everything</small></li>
        {people.map(person => <li key={person.grantee_id}>
          <strong>{person.grantee_name}</strong>{person.grantee_type === 'group' && <small>Group</small>}
          <ul>
            {access.data.grants.filter(item => item.grantee_id === person.grantee_id && item.grantee_type === person.grantee_type).map(item =>
              <li key={item.id}>{permissionName(item.permission)}
                <button type="button" className="link" disabled={revoke.isPending} aria-label={`Remove “${permissionName(item.permission)}” from ${person.grantee_name}`}
                  onClick={() => { setNotice(''); grant.reset(); revoke.mutate(item) }}>Remove</button></li>)}
          </ul>
        </li>)}
      </ul>
      <p className="fine">Removing one permission leaves the others. Someone may still see the file through a group.</p>
    </>}
  </Dialog>
}
