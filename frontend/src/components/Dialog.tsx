import { useId, useLayoutEffect, useRef, type ReactNode } from 'react'

interface Props {
  title: string
  onClose: () => void
  children: ReactNode
  wide?: boolean
}

/** The browser's own modal: it traps focus, makes the page behind it inert and closes on Escape. */
export default function Dialog({ title, onClose, children, wide = false }: Props) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()

  useLayoutEffect(() => {
    const dialog = ref.current
    const opener = document.activeElement
    dialog?.showModal()
    // Otherwise the browser starts on the close button.
    dialog?.querySelector<HTMLElement>('[data-first-focus], h2')?.focus()
    return () => {
      dialog?.close()
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus()
    }
  }, [])

  return <dialog ref={ref} className={`dialog ${wide ? 'is-wide' : ''}`} aria-labelledby={id}
    onCancel={event => { event.preventDefault(); onClose() }}
    onClick={event => { if (event.target === event.currentTarget) onClose() }}>
    <div className="dialog-sheet">
      <header>
        <h2 id={id} tabIndex={-1}>{title}</h2>
        <button type="button" className="dialog-close" aria-label="Close" onClick={onClose}>×</button>
      </header>
      {children}
    </div>
  </dialog>
}

interface ConfirmProps {
  title: string
  children: ReactNode
  action: string
  destructive?: boolean
  busy: boolean
  error?: string
  onConfirm: () => void
  onClose: () => void
}

export function ConfirmDialog({ title, children, action, destructive = false, busy, error, onConfirm, onClose }: ConfirmProps) {
  return <Dialog title={title} onClose={onClose}>
    <p>{children}</p>
    {error && <p className="problem" role="alert">{error}</p>}
    <div className="dialog-actions">
      <button type="button" className="button quiet" onClick={onClose}>Cancel</button>
      <button type="button" className={`button ${destructive ? 'danger' : ''}`} disabled={busy} onClick={onConfirm}>{busy ? 'One moment…' : action}</button>
    </div>
  </Dialog>
}
