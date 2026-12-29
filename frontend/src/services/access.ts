import type { DocumentItem, DocumentPermission, Organization } from '../types'

export const permissions: { id: DocumentPermission; name: string; about: string }[] = [
  { id: 'read', name: 'Open the file', about: 'See it in the list, read its overview and open the original.' },
  { id: 'query', name: 'Ask questions', about: 'Also opens the file, because answers quote it.' },
  { id: 'manage', name: 'Reprocess it', about: 'Read or index the file again. Includes asking questions.' },
  { id: 'delete', name: 'Delete it', about: 'Remove it for everyone. Also opens the file.' },
  { id: 'share', name: 'Share it', about: 'Give other people access or take it away. Also opens the file.' },
]
export const permissionName = (id: DocumentPermission) => permissions.find(item => item.id === id)?.name ?? id

export const roles = {
  owner: { name: 'Owner', about: 'Can manage people, groups and other owners.' },
  admin: { name: 'Admin', about: 'Can manage people and groups, but not owners.' },
  member: { name: 'Member', about: 'Can upload files and open what is shared with them.' },
  auditor: { name: 'Auditor', about: 'Can read the audit log, but not upload.' },
}

export const aRole = (role: keyof typeof roles) => `${role === 'member' ? 'a' : 'an'} ${roles[role].name.toLowerCase()}`

/** Who can see a document, as far as its metadata says. Only the sharing dialog lists people. */
export function audience(doc: DocumentItem, organizations: Organization[], userId?: string) {
  if (!doc.organization_id) return { short: 'Only you', long: 'Personal. Only you can see this file.' }
  const name = organizations.find(item => item.id === doc.organization_id)?.name ?? 'Organization'
  return doc.owner_user_id && doc.owner_user_id === userId
    ? { short: name, long: `${name}. Only you and the people you share it with can see this file.` }
    : { short: `${name}, shared`, long: `${name}. Its owner and the people it’s shared with can see this file.` }
}

/** Unless the server lists permissions, let it decide: it checks every call anyway. */
export const may = (doc: DocumentItem, permission: DocumentPermission) =>
  !doc.permissions || doc.permissions.includes(permission) || (permission === 'query' && doc.permissions.includes('manage'))
