import { useEffect, useRef, useState, useCallback } from 'react'
import { websocketBase } from '../services/websocketUrl'

export interface ProgressEvent {
  stage: 'extracting' | 'chunking' | 'embedding' | 'analyzing' | 'complete' | 'error' | 'waiting'
  progress: number
  message: string
  document_id?: string
}

interface UseDocumentProgressOptions {
  documentId: string | null
  enabled?: boolean
  onComplete?: () => void
  onError?: (message: string) => void
}

/**
 * Hook for real-time document processing progress via WebSocket.
 *
 * Connects to the backend WebSocket endpoint and receives processing
 * stage updates. Automatically reconnects on failure (up to 3 attempts).
 *
 * Usage:
 *   const { progress, stage, message, isConnected } = useDocumentProgress({
 *     documentId: doc.id,
 *     enabled: doc.status === 'processing' || doc.status === 'pending',
 *     onComplete: () => queryClient.invalidateQueries(['documents']),
 *   })
 */
export function useDocumentProgress({
  documentId,
  enabled = true,
  onComplete,
  onError,
}: UseDocumentProgressOptions) {
  const [event, setEvent] = useState<ProgressEvent | null>(null)
  const [isConnected, setIsConnected] = useState(false)
  const wsRef = useRef<WebSocket | null>(null)
  const retryCountRef = useRef(0)
  const retryTimerRef = useRef<number | null>(null)
  const connectRef = useRef<() => void>(() => undefined)
  const maxRetries = 3

  const connect = useCallback(() => {
    if (!documentId || !enabled) return

    const token = localStorage.getItem('access_token')
    if (!token) return

    // Build WebSocket URL
    const wsBase = websocketBase(import.meta.env.VITE_API_URL || '', window.location.origin)

    const wsUrl = `${wsBase}/ws/documents/${documentId}?token=${token}`

    try {
      const ws = new WebSocket(wsUrl)
      wsRef.current = ws

      ws.onopen = () => {
        setIsConnected(true)
        retryCountRef.current = 0
      }

      ws.onmessage = (e) => {
        try {
          const data: ProgressEvent = JSON.parse(e.data)
          setEvent(data)

          if (data.stage === 'complete') {
            onComplete?.()
          } else if (data.stage === 'error') {
            onError?.(data.message)
          }
        } catch {
          // Ignore malformed messages
        }
      }

      ws.onclose = (e) => {
        setIsConnected(false)
        wsRef.current = null

        // Don't retry on normal closure or auth failure
        if (e.code === 4001 || e.code === 1000) return

        // Retry with backoff
        if (retryCountRef.current < maxRetries) {
          const delay = Math.min(1000 * Math.pow(2, retryCountRef.current), 5000)
          retryCountRef.current += 1
          retryTimerRef.current = window.setTimeout(() => connectRef.current(), delay)
        }
      }

      ws.onerror = () => {
        // onclose will fire after onerror, so handle retry there
      }
    } catch {
      // WebSocket constructor can throw in some environments
    }
  }, [documentId, enabled, onComplete, onError])

  useEffect(() => {
    connectRef.current = connect
  }, [connect])

  useEffect(() => {
    connect()

    return () => {
      if (retryTimerRef.current) {
        clearTimeout(retryTimerRef.current)
      }
      if (wsRef.current) {
        wsRef.current.close(1000)
        wsRef.current = null
      }
      setIsConnected(false)
    }
  }, [connect])

  return {
    event,
    stage: event?.stage ?? null,
    progress: event?.progress ?? 0,
    message: event?.message ?? '',
    isConnected,
  }
}


/**
 * Manages WebSocket progress for multiple documents simultaneously.
 * Tracks progress for all documents that are in pending/processing state.
 */
export function useMultiDocumentProgress(
  documents: Array<{ id: string; status: string }>,
  onDocumentComplete?: () => void,
) {
  const [progressMap, setProgressMap] = useState<Record<string, ProgressEvent>>({})
  // Only a change in the processing set should replace the subscriptions.
  const ids = documents.filter(d => d.status === 'pending' || d.status === 'processing')
    .map(d => d.id).sort().join(',')

  useEffect(() => {
    const token = localStorage.getItem('access_token')
    if (!ids || !token) return
    const base = websocketBase(import.meta.env.VITE_API_URL || '', window.location.origin)
    const sockets: WebSocket[] = []
    for (const id of ids.split(',')) {
      try {
        const ws = new WebSocket(`${base}/ws/documents/${id}?token=${token}`)
        sockets.push(ws)
        ws.onmessage = event => {
          let data: ProgressEvent
          try { data = JSON.parse(event.data) } catch { return }
          if (!data?.stage) return
          if (data.stage === 'complete' || data.stage === 'error') {
            ws.onmessage = null
            onDocumentComplete?.()
          } else {
            setProgressMap(prev => ({ ...prev, [id]: data }))
          }
        }
      } catch {
        // The dashboard also polls while uploads are in progress.
      }
    }
    return () => {
      for (const ws of sockets) {
        ws.onmessage = null
        ws.close(1000)
      }
      setProgressMap({})
    }
  }, [ids, onDocumentComplete])

  return progressMap
}
