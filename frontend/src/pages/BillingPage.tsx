import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Files, MessagesSquare } from 'lucide-react'
import { Link, useSearchParams } from 'react-router-dom'
import { billingApi, getApiErrorMessage } from '../services/api'
import { useAuthStore } from '../store/authStore'
import './BillingPage.css'

interface Quota {
  used: number
  limit: number | null
  remaining: number | null
}

interface BillingStatus {
  status: string
  is_pro: boolean
  has_subscription: boolean
  limits: { documents: Quota; queries_per_day: Quota }
}

function Usage({ title, quota, hint }: { title: string; quota: Quota; hint: string }) {
  return <div className="usage-row">
    <h3>{title}</h3>
    <strong>{quota.used} {quota.limit === null ? 'used · Unlimited' : `of ${quota.limit}`}</strong>
    {quota.limit !== null && quota.limit > 0 &&
      <progress value={quota.used} max={quota.limit} aria-label={title} />}
    <p>{hint}</p>
  </div>
}

export default function BillingPage() {
  const { user, logout } = useAuthStore()
  const demo = Boolean(user?.is_demo)
  const client = useQueryClient()
  const [search] = useSearchParams()
  const plan = useQuery<BillingStatus>({
    queryKey: ['billingStatus'],
    queryFn: () => billingApi.getStatus().then(r => r.data),
    enabled: !demo,
    refetchOnMount: 'always',
  })
  const config = useQuery({
    queryKey: ['billingConfig'],
    queryFn: () => billingApi.getConfig().then(r => r.data),
    enabled: !demo,
  })
  const action = useMutation({
    mutationFn: async (kind: 'sync' | 'portal' | 'checkout') => {
      if (kind === 'sync') {
        const { data } = await billingApi.sync()
        client.setQueryData(['billingStatus'], data)
        return
      }
      const url = kind === 'portal'
        ? (await billingApi.createPortal()).data.portal_url
        : (await billingApi.createCheckout()).data.checkout_url
      window.location.assign(url)
    },
    onError: () => client.invalidateQueries({ queryKey: ['billingStatus'] }),
  })

  const billing = plan.data
  const returned = search.get('status')
  const manage = billing?.has_subscription || billing?.is_pro
  const pending = returned === 'success' && !billing?.is_pro
  const busy = action.isPending || plan.isFetching
  return <div className="billing">
    <nav>
      <Link to="/dashboard"><ArrowLeft size={16} /> Dashboard</Link>
      <button onClick={logout}>Sign out</button>
    </nav>
    <main>
      <h1>Plan and usage</h1>
      <p>{user?.email}</p>
      {demo ? <section>
        <h2>Read-only demo</h2>
        <p>Explore the fictional documents in the sample library. Billing is unavailable in this workspace.</p>
        <Link to="/dashboard">Back to sample library</Link>
      </section> : plan.isError ? <section role="alert">
        <h2>Couldn’t load your plan</h2>
        <button onClick={() => plan.refetch()}>Try again</button>
      </section> : !billing ? <p role="status">Loading your plan…</p> : <>
        <section>
          <h2>{billing.is_pro ? 'Pro plan' : 'Free plan'}</h2>
          {billing.has_subscription && !billing.is_pro &&
            <p role="status">Subscription status is {billing.status.split('_').join(' ')}. Free limits apply.</p>}
          {pending && <p role="status">Pro access hasn’t been confirmed. Refresh your plan to check again.</p>}
          {returned === 'canceled' && <p role="status">Checkout was canceled.</p>}
          {config.isError ? <p role="alert">Couldn’t check payment availability. <button onClick={() => config.refetch()}>Retry</button></p>
            : config.data?.payments_enabled ? <>
              {!manage && !pending && <p>Pro removes the document and daily question limits. Review pricing at checkout.</p>}
              <div className="billing-actions">
                {manage ? <button className="primary" disabled={busy} onClick={() => action.mutate('portal')}>Manage subscription</button>
                  : !pending && <button className="primary" disabled={busy} onClick={() => action.mutate('checkout')}>Upgrade to Pro</button>}
                <button disabled={busy} onClick={() => action.mutate('sync')}>Refresh plan</button>
              </div>
              {action.isPending && <p role="status">{action.variables === 'sync' ? 'Checking your plan…' : 'Opening Stripe…'}</p>}
              {action.isSuccess && action.variables === 'sync' && <p role="status">Plan refreshed.</p>}
              {action.isError && <p role="alert">{getApiErrorMessage(action.error, 'Couldn’t complete this request. Try again.')}</p>}
            </> : config.data && <p>Payments are disabled in this workspace.</p>}
        </section>
        <section>
          <h2>Workspace usage</h2>
          <div className="billing-quota">
            <Files aria-hidden="true" />
            <Usage title="Documents" quota={billing.limits.documents} hint="Deleting a file frees a document slot." />
          </div>
          <div className="billing-quota">
            <MessagesSquare aria-hidden="true" />
            <Usage title="Questions today" quota={billing.limits.queries_per_day} hint="Resets at midnight UTC." />
          </div>
        </section>
      </>}
    </main>
  </div>
}
