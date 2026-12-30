import { useQuery } from '@tanstack/react-query'
import { systemApi } from '../services/api'
import type { Mode, SystemStatus } from '../types'

const modes: Mode[] = ['demo', 'private', 'cloud']

function checked(data: SystemStatus): SystemStatus {
  if (!modes.includes(data?.mode)) throw new Error('Unrecognized status')
  return data
}

/** What this deployment says about itself. The interface never decides the mode on its own. */
export function useSystemStatus() {
  const query = useQuery({
    queryKey: ['systemStatus'],
    queryFn: async () => checked((await systemApi.status()).data),
    // While a local model is missing, notice when it comes back.
    refetchInterval: ({ state }) => state.data?.mode === 'private' && !state.data.generation?.available ? 15_000 : false,
  })
  return {
    /** Undefined while loading and whenever the last read failed: an old status is not shown as current. */
    status: query.isError ? undefined : query.data,
    /** Business features stay in place through one failed refresh. */
    isPrivate: query.data?.mode === 'private',
    loading: query.isPending,
    failed: query.isError,
    checking: query.isFetching,
    refetch: query.refetch,
  }
}
