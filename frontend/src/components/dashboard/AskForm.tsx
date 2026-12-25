interface Props {
  label: string
  placeholder: string
  value: string
  onChange: (value: string) => void
  onAsk: () => void
  busy: boolean
  disabled?: boolean
  maxLength?: number
}

export default function AskForm({ label, placeholder, value, onChange, onAsk, busy, disabled = false, maxLength = 1000 }: Props) {
  return <form className="ask" onSubmit={event => { event.preventDefault(); onAsk() }}>
    <input className="field" aria-label={label} placeholder={placeholder} maxLength={maxLength} value={value}
      onChange={event => onChange(event.target.value)} disabled={busy || disabled} />
    <button type="submit" className="button" disabled={busy || disabled || value.trim().length < 5}>{busy ? 'Searching…' : 'Ask'}</button>
  </form>
}
