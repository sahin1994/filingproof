import { expect, test, vi } from 'vitest'
import { LINES } from '../testing/recorded'
import { type Question, ask, getReports, type Line } from './api'
import { TESTED } from './settings'

const QUESTION: Question = {
  question: 'Why?',
  company: null,
  year: null,
  path: 'auto',
  settings: TESTED,
}

function serverSends(...pieces: string[]) {
  const body = new ReadableStream({
    start(stream) {
      for (const piece of pieces) stream.enqueue(new TextEncoder().encode(piece))
      stream.close()
    },
  })
  const fetched = vi.fn(async (_url: string, _options: RequestInit) => new Response(body))
  vi.stubGlobal('fetch', fetched)
  return fetched
}

async function heard() {
  const lines: Line[] = []
  await ask(QUESTION, (line) => lines.push(line), new AbortController().signal)
  return lines
}

test('lines are read whole, wherever the pieces are cut', async () => {
  const text = LINES.map((line) => JSON.stringify(line) + '\n').join('')
  serverSends(text.slice(0, 40), text.slice(40, 333), text.slice(333))
  expect(await heard()).toEqual(LINES)
})

test('a character cut in half between two pieces survives', async () => {
  const bytes = new TextEncoder().encode('{"type":"error","message":"It’s off"}\n')
  const body = new ReadableStream({
    start(stream) {
      stream.enqueue(bytes.slice(0, 30))
      stream.enqueue(bytes.slice(30))
      stream.close()
    },
  })
  vi.stubGlobal('fetch', async () => new Response(body))
  expect(await heard()).toEqual([{ type: 'error', message: 'It’s off' }])
})

test('the question goes with its company, year and settings', async () => {
  const fetched = serverSends('{"type":"error","message":"x"}\n')
  await ask({ ...QUESTION, company: 'AAPL', year: 2024 }, () => {}, new AbortController().signal)
  const [url, options] = fetched.mock.calls[0]!
  expect(url).toBe('/api/ask')
  expect(JSON.parse(options.body as string)).toEqual({
    question: 'Why?',
    company: 'AAPL',
    year: 2024,
    path: 'auto' as const,
    settings: TESTED,
  })
})

test('a server that is not running gives a message that says what to do', async () => {
  vi.stubGlobal('fetch', async () => {
    throw new TypeError('Failed to fetch')
  })
  const [line] = await heard()
  expect(line).toMatchObject({
    type: 'error',
    message: expect.stringContaining('filingproof serve'),
  })
})

test('a connection that stops half way ends in an error', async () => {
  serverSends('{"type":"start","step":"scope"}\n')
  expect((await heard()).at(-1)).toMatchObject({ type: 'error' })
})

test('a refused request ends in an error', async () => {
  vi.stubGlobal('fetch', async () => new Response('{"detail":[]}', { status: 422 }))
  expect(await heard()).toMatchObject([{ type: 'error' }])
})

test('nothing more is said after the question is stopped', async () => {
  const stop = new AbortController()
  vi.stubGlobal('fetch', async () => {
    stop.abort()
    throw new DOMException('Stopped', 'AbortError')
  })
  const lines: Line[] = []
  await ask(QUESTION, (line) => lines.push(line), stop.signal)
  expect(lines).toEqual([])
})

test('a server with a problem says what it is, not that it is stopped', async () => {
  const detail = "The Qdrant database isn't running."
  vi.stubGlobal('fetch', async () => Response.json({ detail }, { status: 503 }))
  await expect(getReports()).rejects.toThrow(detail)
  vi.stubGlobal('fetch', async () => new Response('Internal Server Error', { status: 500 }))
  await expect(getReports()).rejects.toThrow(/had a problem/)
})
