// @vitest-environment node
import { readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'
import { expect, it } from 'vitest'
import { remoteReferences } from './check-bundle.mjs'

it('reports anything a page, stylesheet or script would load from another origin', () => {
  expect(remoteReferences('a.html', '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=X">')).toHaveLength(1)
  expect(remoteReferences('a.html', '<script src="//cdn.example.net/a.js"></script>')).toEqual(['//cdn.example.net/a.js'])
  expect(remoteReferences('a.css', '@font-face{src:url(https://fonts.gstatic.com/a.woff2)}')).toEqual(['https://fonts.gstatic.com/a.woff2'])
  expect(remoteReferences('a.js', 'fetch("https://analytics.example.net/v1")')).toEqual(['https://analytics.example.net/v1'])
  expect(remoteReferences('a.js', 'const base="http://localhost:8000/api/v1"')).toEqual(['http://localhost:8000/api/v1'])
})

it('accepts local assets, plain links, namespaces and the configured API of a public build', () => {
  expect(remoteReferences('a.html', '<a href="https://github.com/x">code</a><script src="/assets/a.js"></script>')).toEqual([])
  expect(remoteReferences('a.css', 'a{background:url(/assets/a.woff2)}')).toEqual([])
  expect(remoteReferences('a.js', 'e.createElementNS("http://www.w3.org/2000/svg","svg")')).toEqual([])
  expect(remoteReferences('a.js', 'const u="https://api.example.net/api/v1"', 'https://api.example.net/api/v1')).toEqual([])
})

it('keeps remote assets out of the source pages and styles', () => {
  const root = join(import.meta.dirname, '..')
  const styles = readdirSync(join(root, 'src'), { recursive: true }).map(String).filter(name => name.endsWith('.css')).map(name => join('src', name))
  expect(styles.length).toBeGreaterThan(4)
  for (const name of ['index.html', 'reader/index.html', ...styles]) {
    expect(remoteReferences(name, readFileSync(join(root, name), 'utf8')), name).toEqual([])
  }
})
