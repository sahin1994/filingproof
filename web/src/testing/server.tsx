/** A stand-in for the server, for tests of whole screens. */
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { vi } from 'vitest'
import App from '../App'
import type { Line, Report, Results } from '../logic/api'

const REPORT: Report = {
  ticker: 'AAPL',
  company: 'Apple',
  fiscal_year: 2024,
  period_end: '2024-09-28',
  filed: '2024-11-01',
  url: 'https://www.sec.gov/filing.htm',
  ready: true,
  tables_readable: true,
}
const REPORTS: Report[] = [
  REPORT,
  { ...REPORT, fiscal_year: 2025, period_end: '2025-09-27', tables_readable: false },
  { ...REPORT, ticker: 'KO', company: 'Coca-Cola', ready: false },
]
const RUN = {
  date: '2026-12-27',
  scores: { figures: '29 of 30', refused: '5 of 45', typical_seconds: 5.1 },
  questions: [
    {
      id: 1,
      question: 'What was revenue?',
      answerable: true,
      status: 'answered',
      sentence: '$5 million.',
      grade: 'right',
      passage_found: true,
    },
    {
      id: 2,
      question: 'What was the target?',
      answerable: true,
      status: 'blocked',
      sentence: null,
      grade: 'refused, but there is an answer',
      passage_found: true,
      failed: ['The answer is about 2034, not 2026.'],
    },
    {
      id: 3,
      question: 'Why did sales fall?',
      answerable: true,
      status: 'answered',
      sentence: 'Fewer stores.',
      grade: 'needs a person',
      passage_found: true,
    },
  ],
}
const RESULTS: Results = {
  targets: [
    { name: 'Correct figure', shown: '95%', measure: 'figures', at_least: 0.95 },
    { name: 'Wrongly refused', shown: 'under 10%', measure: 'refused', under: 0.1 },
    { name: 'Time', shown: 'under 8 seconds', measure: 'typical_seconds', under: 8 },
  ],
  sets: [
    {
      name: 'fresh',
      title: '60 fresh questions',
      note: 'Asked once.',
      filingproof: RUN,
      plain: RUN,
    },
  ],
}

/** A server that replies with real shapes. `send` gives the next lines of a question. */
function startServer() {
  const asked: {
    body: Record<string, any>
    signal: AbortSignal
    send: (...lines: Line[]) => Promise<void>
  }[] = []
  const replies: Record<string, unknown> = {
    '/api/reports': REPORTS,
    '/api/results': RESULTS,
    '/api/models': { models: ['ornith:9b', 'qwen3.5'], chosen: 'ornith:9b', problem: null },
    '/api/effect': { questions: [{ id: 1, question: 'Why?', found: true }] },
  }
  vi.stubGlobal('fetch', async (address: string, options?: RequestInit) => {
    if (address !== '/api/ask') return Response.json(replies[address.split('?')[0]!])
    let stream!: ReadableStreamDefaultController
    const body = new ReadableStream({ start: (controller) => void (stream = controller) })
    asked.push({
      body: JSON.parse(options!.body as string),
      signal: options!.signal!,
      send: (...lines) =>
        act(async () => {
          for (const line of lines)
            stream.enqueue(new TextEncoder().encode(JSON.stringify(line) + '\n'))
          await new Promise((done) => setTimeout(done, 5))
        }),
    })
    return new Response(body)
  })
  return asked
}

/** Opens the app at an address, beside the stand-in server. */
export async function open(hash = '') {
  location.hash = hash
  const asked = startServer()
  const user = userEvent.setup()
  render(<App />)
  await screen.findByText('ornith:9b is ready')
  return { asked, user }
}
