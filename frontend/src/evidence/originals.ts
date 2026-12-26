import sample from '../samples/linden-agreement.pdf?url'

export const SAMPLE_PDF = 'linden-agreement.pdf'

// PDFs added in this tab, so their answers can open on the real page.
// They stay in memory only: a reload or sign-out falls back to the extracted text.
const added = new Map<string, string>()

export function rememberOriginal(id: string, file: File) {
  if (/\.pdf$/i.test(file.name)) added.set(id, URL.createObjectURL(file))
}

export function forgetOriginals() {
  added.forEach(url => URL.revokeObjectURL(url))
  added.clear()
}

export function originalUrl(id: string, name: string, isDemo: boolean): string | undefined {
  return isDemo && name === SAMPLE_PDF ? sample : added.get(id)
}
