import { useEffect, useState } from 'react'
import { documentsApi } from '../services/api'
import sample from '../samples/linden-agreement.pdf?url'

export const SAMPLE_PDF = 'linden-agreement.pdf'

const isPdf = (name: string) => /\.pdf$/i.test(name)

// PDFs opened or added in this tab, so their answers can open on the real page.
// They stay in memory only, and signing out drops them.
const added = new Map<string, string>()
const blobs = new Map<string, Blob>()
const pending = new Map<string, Promise<string>>()

function remember(id: string, blob: Blob) {
  const url = URL.createObjectURL(blob)
  added.set(id, url)
  blobs.set(url, blob)
  return url
}

export function rememberOriginal(id: string, file: File) {
  if (isPdf(file.name)) remember(id, file)
}

/** The bytes behind a local address. A strict content policy (connect-src 'self') forbids fetching blob: addresses. */
export const originalBytes = (url: string) => blobs.get(url)?.arrayBuffer()

export function forgetOriginals() {
  added.forEach(url => URL.revokeObjectURL(url))
  added.clear()
  blobs.clear()
  pending.clear()
}

export function originalUrl(id: string, name: string, isDemo: boolean): string | undefined {
  return isDemo && name === SAMPLE_PDF ? sample : added.get(id)
}

function fetchPdf(id: string): Promise<string> {
  let request = pending.get(id)
  if (!request) {
    request = (async () => {
      const { data } = await documentsApi.file(id)
      // The type is fixed here, so stored bytes can never open as a web page on this origin.
      return remember(id, new Blob([data], { type: 'application/pdf' }))
    })().finally(() => pending.delete(id))
    pending.set(id, request)
  }
  return request
}

/** The PDF behind a source: the local copy, or the stored original once it is `wanted`. */
export function useOriginal(id: string | undefined, name: string, isDemo: boolean, wanted: boolean) {
  // The sample library asks by file name alone: its answers come without a document id.
  const known = originalUrl(id ?? '', name, isDemo)
  const [result, setResult] = useState<{ id: string; url?: string }>()
  const fetching = !!id && !known && !isDemo && wanted && isPdf(name)

  useEffect(() => {
    if (!fetching || !id) return
    let active = true
    fetchPdf(id).then(
      url => { if (active) setResult({ id, url }) },
      () => { if (active) setResult({ id }) },
    )
    return () => { active = false }
  }, [fetching, id])

  return {
    url: known ?? (result?.id === id ? result?.url : undefined),
    loading: fetching && result?.id !== id,
  }
}

/** Open a stored PDF in a new tab, or save any other type. */
export async function openOriginal(id: string, name: string) {
  const link = document.createElement('a')
  if (isPdf(name)) {
    link.href = added.get(id) ?? await fetchPdf(id)
    link.target = '_blank'
    link.rel = 'noreferrer'
    link.click()
    return
  }
  const { data } = await documentsApi.file(id)
  saveBlob(data, name)
}

export function saveBlob(data: Blob, name: string) {
  const link = document.createElement('a')
  link.href = URL.createObjectURL(new Blob([data], { type: 'application/octet-stream' }))
  link.download = name
  link.click()
  window.setTimeout(() => URL.revokeObjectURL(link.href), 60_000)
}
