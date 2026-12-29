import { useQuery } from '@tanstack/react-query'
import { create } from 'zustand'
import { organizationsApi } from '../services/api'
import type { Organization } from '../types'
import { useSystemStatus } from './useSystemStatus'

const KEY = 'organization_id'

// Only a preference: it is checked against the memberships the server returns.
const useChoice = create<{ id: string | null; choose: (id: string) => void }>(set => ({
  id: localStorage.getItem(KEY),
  choose: id => { localStorage.setItem(KEY, id); set({ id }) },
}))

const NONE: Organization[] = []

export function useOrganization() {
  const { isPrivate } = useSystemStatus()
  const { id, choose } = useChoice()
  const query = useQuery({
    queryKey: ['organizations'],
    queryFn: () => organizationsApi.list().then(r => r.data),
    enabled: isPrivate,
  })
  const organizations = query.data ?? NONE
  return {
    organizations,
    organization: organizations.find(item => item.id === id) ?? organizations[0] as Organization | undefined,
    choose,
    loading: isPrivate && query.isPending,
    failed: query.isError,
    refetch: query.refetch,
  }
}

export const canAdminister = (organization?: Organization) => organization?.role === 'owner' || organization?.role === 'admin'
export const canAudit = (organization?: Organization) => canAdminister(organization) || organization?.role === 'auditor'
export const canUpload = (organization?: Organization) => !!organization && organization.role !== 'auditor'
