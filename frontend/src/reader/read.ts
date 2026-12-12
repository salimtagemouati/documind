import { splitPage, type Source } from './search'

export async function readFile(file: File): Promise<Source> {
  if (file.size > 10 * 1024 ** 2) throw Error('Choose a file under 10 MB.')
  const pages: string[][] = []
  if (/\.pdf$/i.test(file.name)) {
    const pdf = await import('pdfjs-dist')
    pdf.GlobalWorkerOptions.workerSrc = (
      await import('pdfjs-dist/build/pdf.worker.min.mjs?url')
    ).default
    const task = pdf.getDocument({
      data: await file.arrayBuffer(),
      isEvalSupported: false,
      useSystemFonts: true,
    })
    try {
      const doc = await task.promise
      if (doc.numPages > 150) throw Error('Choose a PDF with up to 150 pages.')
      let size = 0
      for (let i = 1; i <= doc.numPages; i++) {
        const page = await doc.getPage(i)
        const { items } = await page.getTextContent()
        const text = items
          .map((item) =>
            'str' in item ? item.str + (item.hasEOL ? '\n' : '') : '',
          )
          .join(' ')
        size += text.length
        if (size > 500000)
          throw Error('Choose a shorter document (500,000 characters max).')
        pages.push(splitPage(text))
        page.cleanup()
      }
    } catch (error) {
      if (error instanceof Error && error.message.startsWith('Choose '))
        throw error
      throw Object.assign(
        new Error('Could not read this PDF. Try an unlocked, text-based PDF.'),
        { cause: error },
      )
    } finally {
      await task.destroy()
    }
  } else if (/\.(md|txt)$/i.test(file.name)) {
    const text = await file.text()
    if (text.length > 500000)
      throw Error('Choose a shorter document (500,000 characters max).')
    pages.push(splitPage(text))
  } else throw Error('Choose a PDF, TXT or Markdown file.')
  if (!pages.some((page) => page.length))
    throw Error('No readable text. For scans, run OCR first.')
  return { name: file.name, pages }
}
