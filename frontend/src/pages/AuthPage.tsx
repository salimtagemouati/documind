import { useState } from 'react'
import { useNavigate, Link } from 'react-router-dom'
import { useAuthStore } from '../store/authStore'
import toast from 'react-hot-toast'
import { showApiError } from '../services/toasts'
import Brand from '../components/Brand'
import './entry.css'

type Mode = 'login' | 'register'

export default function AuthPage({ mode }: { mode: Mode }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [loading, setLoading] = useState(false)
  const { login, register, user } = useAuthStore()
  const navigate = useNavigate()

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault()
    setLoading(true)
    try {
      if (mode === 'login') {
        await login(email, password)
        toast.success('Signed in')
      } else {
        await register(email, password, fullName)
        toast.success('Workspace created')
      }
      navigate('/dashboard')
    } catch (error: unknown) {
      showApiError(error, 'Something went wrong', 'auth-error')
    } finally {
      setLoading(false)
    }
  }

  const registering = mode === 'register'
  const temporary = import.meta.env.VITE_TEMPORARY_WORKSPACE === 'true'
  const privateSite = import.meta.env.VITE_PRIVATE_SITE === 'true'

  return <div className="entry">
    <Brand />
    <main className="entry-sheet">
      <h1>{registering ? 'Create a workspace' : 'Sign in'}</h1>
      {registering && <p>{temporary
        ? 'This is a temporary workspace. Accounts and uploads reset when the server restarts, so use fictional files only.'
        : 'Upload your own files and ask questions across them.'}</p>}
      {!registering && window.location.search === '?ended' && <p role="status">Your session ended. Sign in again to continue.</p>}
      <form onSubmit={handleSubmit}>
        {registering && <div>
          <label htmlFor="auth-name">Name (optional)</label>
          <input className="field" id="auth-name" autoComplete="name" value={fullName} onChange={e => setFullName(e.target.value)} />
        </div>}
        <div>
          <label htmlFor="auth-email">Email</label>
          <input className="field" id="auth-email" autoComplete="email" type="email" required value={email} onChange={e => setEmail(e.target.value)} />
        </div>
        <div>
          <label htmlFor="auth-password">Password</label>
          <input className="field" id="auth-password" autoComplete={registering ? 'new-password' : 'current-password'} type="password" required
            minLength={registering ? 8 : undefined} aria-describedby={registering ? 'password-rules' : undefined}
            value={password} onChange={e => setPassword(e.target.value)} />
          {registering && <small id="password-rules">At least 8 characters, with one capital letter and one number.</small>}
        </div>
        <button type="submit" className="button" disabled={loading}>{loading ? 'One moment…' : registering ? 'Create workspace' : 'Sign in'}</button>
      </form>
      <div className="entry-other">
        <p>{registering ? <>Already have one? <Link className="link" to="/login">Sign in</Link></> : <>New here? <Link className="link" to="/register">Create a workspace</Link></>}</p>
        {!privateSite && <button type="button" className="link" disabled={loading} onClick={() => navigate(user?.is_demo ? '/dashboard' : '/demo')}>
          {user?.is_demo ? 'Back to sample library' : 'Look around the demo first'}
        </button>}
      </div>
    </main>
  </div>
}
