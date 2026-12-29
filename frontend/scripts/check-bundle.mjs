/**
 * Fails when a built app names a remote origin it could load from.
 *   npm run check:bundle            checks dist
 *   npm run check:bundle -- <dir>   checks another build
 * A build whose VITE_API_URL is absolute may name that origin; a private build uses /api/v1.
 */
import { readdirSync, readFileSync } from 'node:fs'
import { extname, join, relative, resolve } from 'node:path'
import { pathToFileURL } from 'node:url'

// Text that looks like an address but is never requested. A new origin must be added here on purpose.
const NOT_LOADED = [
  { prefix: 'http://www.w3.org/', why: 'XML and SVG namespaces' },
  { prefix: 'http://www.xfa.org/', why: 'XFA namespaces in the PDF reader' },
  { prefix: 'http://ns.adobe.com/', why: 'PDF metadata namespaces' },
  { prefix: 'https://reactjs.org/', why: 'links in React error messages' },
  { prefix: 'https://react.dev/', why: 'links in React error messages' },
  { prefix: 'https://reactrouter.com/', why: 'links in router warnings' },
  { prefix: 'https://github.com/', why: 'links a reader can follow, and library notices' },
  { prefix: 'https://salimtagemouati.dev', why: 'link in the landing page footer' },
  { prefix: 'https://developer.mozilla.org/', why: 'links in library comments' },
  { prefix: 'http://fb.me/', why: 'link in a React error message' },
  { prefix: 'http://www.apache.org/licenses/', why: 'license text in the PDF reader' },
  // Whole strings only: these are parsed as sample addresses, never fetched.
  { exact: 'http://localhost', why: 'base for resolving relative addresses' },
  { exact: 'http://example.com', why: 'URL support test in the PDF reader' },
  { exact: 'https://foo.bar', why: 'URL support test in the PDF reader' },
]
const known = url => NOT_LOADED.some(item => item.exact ? url === item.exact : url.startsWith(item.prefix))

const REMOTE = /(?:https?|wss?):\/\/[a-z0-9[][^\s"'`<>()\\]*/gi

export function remoteReferences(name, content, apiUrl = '') {
  const found = new Set()
  const type = extname(name)
  if (type === '.html') {
    // Everything but a plain link is fetched when the page opens.
    for (const [tag] of content.matchAll(/<(?!a\b)[a-z][^>]*>/gi)) {
      for (const [, url] of tag.matchAll(/\b(?:src|href|srcset|data|poster)\s*=\s*["']?\s*((?:https?:)?\/\/[^"'\s>]+)/gi)) found.add(url)
    }
  }
  if (type === '.css' || type === '.html') {
    for (const [, url] of content.matchAll(/(?:url\(\s*["']?|@import\s+["'])((?:https?:)?\/\/[^"')\s]+)/gi)) found.add(url)
  }
  if (type === '.js' || type === '.mjs' || type === '.html') {
    // The configured API of a public build.
    const api = /^https?:/.test(apiUrl) ? new URL(apiUrl).origin : ''
    for (const [url] of content.matchAll(REMOTE)) {
      if (known(url)) continue
      if (api && url.startsWith(api)) continue
      found.add(url)
    }
  }
  return [...found]
}

function files(directory) {
  return readdirSync(directory, { withFileTypes: true }).flatMap(item =>
    item.isDirectory() ? files(join(directory, item.name)) : [join(directory, item.name)])
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const root = resolve(process.argv[2] ?? 'dist')
  const checked = files(root).filter(file => ['.html', '.css', '.js', '.mjs'].includes(extname(file)))
  const problems = checked.flatMap(file => remoteReferences(file, readFileSync(file, 'utf8'), process.env.VITE_API_URL)
    .map(url => `${relative(root, file)}: ${url.slice(0, 160)}`))
  if (!checked.some(file => file.endsWith('.html'))) problems.push(`${root} has no HTML page: build first`)
  problems.forEach(problem => console.error(problem))
  console.log(problems.length ? `${problems.length} remote references` : `${checked.length} files checked, no remote origin to load from`)
  process.exitCode = problems.length ? 1 : 0
}
