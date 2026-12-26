import { useCallback, useState } from 'react'
import { useDropzone } from 'react-dropzone'

interface Props {
  onDrop: (file: File) => void
  loading: boolean
}

export default function UploadZone({ onDrop, loading }: Props) {
  const [error, setError] = useState<string | null>(null)
  const handleDrop = useCallback((accepted: File[]) => {
    setError(null)
    if (accepted[0]) onDrop(accepted[0])
  }, [onDrop])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop: handleDrop,
    accept: { 'application/pdf': ['.pdf'], 'text/plain': ['.txt'], 'application/vnd.openxmlformats-officedocument.wordprocessingml.document': ['.docx'], 'text/markdown': ['.md'] },
    maxFiles: 1,
    maxSize: 20 * 1024 * 1024,
    onDropRejected: (rejected) => setError(rejected[0]?.errors[0]?.message || 'This file cannot be uploaded.'),
    disabled: loading,
  })

  return <div {...getRootProps({ role: 'button', 'aria-label': 'Upload document', 'aria-disabled': loading, className: `upload ${isDragActive ? 'is-over' : ''}` })}>
    <input {...getInputProps({ 'aria-label': 'Choose document file' })} />
    <strong>{loading ? 'Uploading…' : isDragActive ? 'Drop to upload' : 'Add a file'}</strong>
    <small>PDF, Word, text or Markdown, up to 20 MB</small>
    {error && <p role="alert">{error}</p>}
  </div>
}
