import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import Brand from '../components/Brand'
import Specimen from '../components/Specimen'
import { getApiErrorMessage, waitForApi } from '../services/api'
import { useAuthStore } from '../store/authStore'
import '../evidence/evidence.css'
import './entry.css'

type DemoState = 'connecting' | 'waking' | 'error'

export default function DemoPage() {
  const { loginAsDemo } = useAuthStore()
  const navigate = useNavigate()
  const [demoState, setDemoState] = useState<DemoState>('connecting')
  const [error, setError] = useState<string | null>(null)
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    const wakeMessageTimer = window.setTimeout(() => setDemoState('waking'), 3000)

    const initDemo = async () => {
      setDemoState('connecting')
      setError(null)
      try {
        await waitForApi(60_000, controller.signal)
        if (controller.signal.aborted) return
        await loginAsDemo(controller.signal)
        if (!controller.signal.aborted) navigate('/dashboard', { replace: true })
      } catch (caught: unknown) {
        if (controller.signal.aborted) return
        setError(getApiErrorMessage(caught, 'The demo could not start. Please try again.'))
        setDemoState('error')
      } finally {
        window.clearTimeout(wakeMessageTimer)
      }
    }

    void initDemo()
    return () => {
      controller.abort()
      window.clearTimeout(wakeMessageTimer)
    }
  }, [attempt, loginAsDemo, navigate])

  return <div className="entry">
    <Brand />
    <main className="waiting">
      <div className="waiting-status">
        <h1>{demoState === 'error' ? 'The demo didn’t start' : 'Opening the demo'}</h1>
        <p aria-live="polite">
          {demoState === 'waking'
            ? 'The server is waking up, which can take 15–20 seconds. Here’s a taste while you wait.'
            : error ?? 'Preparing the sample library.'}
        </p>
        {demoState !== 'error' ? <div className="progress" role="status" aria-label="Connecting to the demo" /> : <div className="hero-actions">
          <button type="button" className="button" onClick={() => setAttempt(value => value + 1)}>Try again</button>
          <Link to="/" className="button quiet">Back to the home page</Link>
        </div>}
      </div>
      {demoState !== 'connecting' && <Specimen />}
    </main>
  </div>
}
