import { useEffect, useRef, useState } from 'react'
import { locateAll } from './cite'
import { originalBytes } from './originals'

interface Props {
  url: string
  page: number
  quotes: string[]
  onFail: () => void
}

interface Box { left: number; top: number; width: number; height: number }

/** One stroke per line: a PDF often splits a line into several runs, and overlapping strokes look darker. */
function joinLines(boxes: Box[]): Box[] {
  return boxes.reduce<Box[]>((lines, box) => {
    const last = lines[lines.length - 1]
    if (!last || Math.abs(last.top - box.top) > last.height / 2 || box.left > last.left + last.width + 0.03 || box.left < last.left) return [...lines, box]
    const right = Math.max(last.left + last.width, box.left + box.width)
    return [...lines.slice(0, -1), { ...last, width: right - last.left }]
  }, [])
}

/** The original PDF page with the quoted sentence marked where it sits on the page. */
export default function PdfPage({ url, page, quotes, onFail }: Props) {
  const canvas = useRef<HTMLCanvasElement>(null)
  const [marks, setMarks] = useState<Box[]>()
  const quoted = quotes.join('\n')

  useEffect(() => {
    let active = true
    let close = () => {}

    async function draw() {
      const pdf = await import('pdfjs-dist')
      pdf.GlobalWorkerOptions.workerSrc = (await import('pdfjs-dist/build/pdf.worker.min.mjs?url')).default
      const data = await originalBytes(url)
      if (!active) return
      const task = pdf.getDocument({ ...(data ? { data } : { url }), isEvalSupported: false })
      close = () => void task.destroy()
      const sheet = await (await task.promise).getPage(page)
      const target = canvas.current
      if (!active || !target) return

      const natural = sheet.getViewport({ scale: 1 })
      const shown = target.parentElement?.clientWidth || 640
      const viewport = sheet.getViewport({ scale: (shown / natural.width) * Math.min(window.devicePixelRatio || 1, 2) })
      target.width = viewport.width
      target.height = viewport.height
      const [content] = await Promise.all([
        sheet.getTextContent(),
        sheet.render({ canvas: target, viewport }).promise,
      ])
      if (!active) return

      let text = ''
      const runs: { start: number; end: number; x: number; y: number; width: number; height: number }[] = []
      for (const item of content.items) {
        if (!('str' in item)) continue
        const start = text.length
        text += item.str + (item.hasEOL ? '\n' : '')
        if (item.str.trim()) {
          runs.push({ start, end: start + item.str.length, x: item.transform[4], y: item.transform[5], width: item.width, height: item.height })
        }
      }
      const upright = sheet.rotate === 0
      const [originX, originY] = sheet.view
      setMarks(!upright ? [] : joinLines(locateAll(quoted.split('\n'), text).flatMap(([from, to]) => runs
        .filter(run => run.start < to && run.end > from)
        .map(run => {
          const length = run.end - run.start
          const before = Math.max(0, from - run.start) / length
          const after = Math.min(length, to - run.start) / length
          return {
            left: (run.x - originX + run.width * before - 3) / natural.width,
            width: (run.width * (after - before) + 6) / natural.width,
            top: 1 - (run.y - originY + run.height * 0.98) / natural.height,
            height: (run.height * 1.34) / natural.height,
          }
        }))))
    }

    draw().catch(() => { if (active) onFail() })
    return () => { active = false; close() }
  }, [url, page, quoted, onFail])

  return <div className="sheet sheet-pdf" aria-busy={!marks}>
    <canvas ref={canvas} role="img" aria-label={quoted ? `Page ${page}. Marked: ${quoted}` : `Page ${page}`} />
    {marks?.map((mark, i) => <span key={i} className="marker" style={{
      left: `${mark.left * 100}%`, top: `${mark.top * 100}%`,
      width: `${mark.width * 100}%`, height: `${mark.height * 100}%`, animationDelay: `${120 + i * 160}ms`,
    }} />)}
    {!marks && <p className="sheet-wait" role="status">Opening page {page}…</p>}
  </div>
}
