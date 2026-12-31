import axios, { AxiosError, type AxiosAdapter } from 'axios'
import { afterEach, expect, it, vi } from 'vitest'
import api, { authApi, getApiErrorMessage } from './api'
import { useAuthStore } from '../store/authStore'

const tokens = () => ({ access_token: crypto.randomUUID(), refresh_token: crypto.randomUUID() })

function signIn() {
  const pair = tokens()
  localStorage.setItem('login_id', crypto.randomUUID())
  localStorage.setItem('access_token', pair.access_token)
  localStorage.setItem('refresh_token', pair.refresh_token)
  return pair
}

afterEach(() => {
  vi.restoreAllMocks()
  localStorage.clear()
})

it('never retries a delayed 401 under a different account', async () => {
  signIn()
  const refresh = vi.spyOn(axios, 'post').mockRejectedValue(new Error())
  const adapter: AxiosAdapter = async config => {
    signIn()
    throw { config, response: { status: 401 } }
  }
  await expect(api.post('/documents/upload', {}, { adapter })).rejects.toBeInstanceOf(axios.CanceledError)
  expect(refresh).not.toHaveBeenCalled()
})

it('does not render a response that arrived after logout', async () => {
  signIn()
  const adapter: AxiosAdapter = async config => {
    localStorage.clear()
    return { data: [], headers: {}, config, status: 200, statusText: 'OK' }
  }
  await expect(api.get('/documents/', { adapter })).rejects.toBeInstanceOf(axios.CanceledError)
})

it('uses an already rotated login for a late 401 without refreshing again', async () => {
  signIn()
  const next = tokens()
  const refresh = vi.spyOn(axios, 'post').mockRejectedValue(new Error())
  let attempts = 0
  const adapter: AxiosAdapter = async config => {
    if (++attempts === 1) {
      localStorage.setItem('access_token', next.access_token)
      localStorage.setItem('refresh_token', next.refresh_token)
      throw { config, response: { status: 401 } }
    }
    return { data: config.headers.Authorization === `Bearer ${next.access_token}`, headers: {}, config, status: 200, statusText: 'OK' }
  }
  expect((await api.get('/documents/', { adapter })).data).toBe(true)
  expect(refresh).not.toHaveBeenCalled()
})

it('shares one refresh for concurrent failures in a single tab', async () => {
  signIn()
  const next = tokens()
  const refresh = vi.spyOn(axios, 'post').mockResolvedValue({ data: next })
  const adapter: AxiosAdapter = async config => {
    if (config.headers.Authorization !== `Bearer ${next.access_token}`) throw { config, response: { status: 401 } }
    return { data: [], headers: {}, config, status: 200, statusText: 'OK' }
  }
  await Promise.all([api.get('/documents/', { adapter }), api.get('/analytics/me', { adapter })])
  expect(refresh).toHaveBeenCalledOnce()
})

it('keeps the current session if loading a new profile fails', async () => {
  const current = signIn()
  vi.spyOn(authApi, 'loginDemo').mockResolvedValue({ data: tokens() } as never)
  vi.spyOn(authApi, 'me').mockRejectedValue(new Error('Profile unavailable'))
  await expect(useAuthStore.getState().loginAsDemo()).rejects.toThrow('Profile unavailable')
  expect(localStorage.getItem('access_token') === current.access_token).toBe(true)
  expect(localStorage.getItem('refresh_token') === current.refresh_token).toBe(true)
})

it('distinguishes a full workspace from a temporary rate limit', () => {
  const detail = 'Document limit reached: 3 documents. Delete a document to free a slot.'
  const err = new AxiosError('Quota', undefined, undefined, undefined, { status: 429, headers: {}, data: { detail } } as never)
  expect(getApiErrorMessage(err, 'Retry')).toBe(detail)
})

it('names a waiting time only when the server sends one', () => {
  const limited = (headers: Record<string, string>) =>
    new AxiosError('Limit', undefined, undefined, undefined, { status: 429, headers, data: { error: 'Rate limit exceeded: 60 per 1 hour' } } as never)
  expect(getApiErrorMessage(limited({}), 'Retry')).toBe('Too many requests. Please try again later.')
  expect(getApiErrorMessage(limited({ 'retry-after': '12' }), 'Retry')).toBe('Too many requests. Try again in 12 seconds.')
})
