import { act, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, test, vi } from 'vitest'
import App from './App'
import type { Answer, Line, Report, Results } from './logic/api'
import { TESTED } from './logic/settings'
import { LINES, PASSED, answer } from './testing/recorded'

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

async function open(hash = '') {
  location.hash = hash
  const asked = startServer()
  const user = userEvent.setup()
  render(<App />)
  await screen.findByText('ornith:9b is ready')
  return { asked, user }
}

async function askSomething(...lines: Line[]) {
  const { asked, user } = await open()
  await user.type(screen.getByLabelText('Your question'), 'Why?{Enter}')
  if (lines.length) await asked[0]!.send(...lines)
  return { asked, user, send: asked[0]!.send }
}

const showing = (changes: Partial<Answer>) =>
  askSomething({ type: 'answer', answer: answer(changes) })
const highlighted = () => document.querySelectorAll('.sheet tr.quoted')

test('a question shows its real steps and then the answer', async () => {
  const { send } = await askSomething(...LINES.slice(0, 4))
  expect(screen.getByText('3 of 6 passages look relevant')).toBeTruthy()
  expect(document.querySelectorAll('.map i')).toHaveLength(6)
  expect(document.querySelectorAll('.map i.candidate')).toHaveLength(3)
  await send(...LINES.slice(4))
  expect(screen.getByRole('heading', { level: 1 }).textContent).toContain('Greater China')
  expect(screen.getByText('Every number is in the quote')).toBeTruthy()
  expect(highlighted()).toHaveLength(1)
  expect(highlighted()[0]!.querySelector('.figure')!.textContent).toBe('$66,952')
})

test('an empty question is not sent', async () => {
  const { asked, user } = await open()
  await user.click(screen.getByRole('button', { name: 'Ask' }))
  expect(asked).toHaveLength(0)
  expect(screen.getByText('Type a question first.')).toBeTruthy()
})

test('a number in the answer opens the source', async () => {
  const { user } = await showing({})
  await user.click(screen.getByRole('tab', { name: 'Passages' }))
  expect(highlighted()).toHaveLength(0)
  await user.click(screen.getByRole('button', { name: /\$66,952 million/ }))
  expect(screen.getByRole('tab', { name: 'Source' }).getAttribute('aria-selected')).toBe('true')
  expect(highlighted()).toHaveLength(1)
})

test('a corrected answer says what the first try was', async () => {
  await showing({ status: 'corrected', first_try: 'Sales were $66.9 billion.' })
  expect(screen.getByText('Corrected before you saw it')).toBeTruthy()
  expect(screen.getByText('Sales were $66.9 billion.')).toBeTruthy()
})

test('a first reply without a quote is not called a failed answer', async () => {
  await showing({ status: 'corrected', first_try: null })
  expect(screen.getByText('Corrected before you saw it')).toBeTruthy()
  expect(screen.getByText(/had no quote that could be checked/)).toBeTruthy()
  expect(screen.queryByText(/same words/)).toBeNull()
})

test('replies without a quote are not called a failed check', async () => {
  const nothing = { sentence: null, figures: [], quote: null, highlight: null, checks: [] }
  await showing({ status: 'blocked', ...nothing })
  expect(screen.getByText(/had no quote that could be checked/)).toBeTruthy()
  expect(screen.queryByText(/failed a check/)).toBeNull()
})

test('a check never says more than was checked', async () => {
  await showing({
    sentence: 'The loan matures in 2031.',
    figures: [],
    checks: [
      PASSED[0]!,
      { name: 'numbers', status: 'pass', detail: 'No figures' },
      { name: 'unit', status: 'pass', detail: 'No figures' },
      { name: 'year', status: 'pass', detail: 'From the fiscal 2024 report' },
    ],
  })
  expect(screen.queryByText('The year is right')).toBeNull()
  expect(screen.getByText('From the fiscal 2024 report')).toBeTruthy()
  expect(screen.getByText("Years and dates in the sentence aren't checked")).toBeTruthy()
})

test('a small number in a table is highlighted too', async () => {
  const row = 'Purchase of investments  (176)  (84)'
  const text = `2024  2023\n${row}`
  await showing({
    sentence: 'It spent $176 million.',
    figures: [[9, 21]],
    quote: row,
    highlight: [11, text.length],
    read: [{ ...answer().read[0]!, text }],
  })
  expect(highlighted()).toHaveLength(1)
  expect(highlighted()[0]!.querySelector('.figure')!.textContent).toBe('(176)')
})

test('the steps describe the settings that were used', async () => {
  const settings = { ...TESTED, search_by: 'keyword' as const, rerank: false }
  const { user } = await showing({ settings })
  await user.click(screen.getByRole('tab', { name: 'Steps' }))
  expect(screen.getByText('Search by keyword')).toBeTruthy()
  expect(screen.getByText('Keep the first 2 passages found')).toBeTruthy()
  expect(screen.getByText(/Search by, Rank them again/)).toBeTruthy()
})

test('a blocked answer shows why, and no answer', async () => {
  const checks = [
    { ...PASSED[1]!, status: 'fail' as const, detail: '$66.9 billion is not in the quote.' },
  ]
  await showing({
    status: 'blocked',
    sentence: null,
    figures: [],
    quote: null,
    highlight: null,
    checks,
  })
  expect(screen.getByText(/No answer is shown/)).toBeTruthy()
  expect(screen.getByText('$66.9 billion is not in the quote.')).toBeTruthy()
  expect(screen.getByText(/Closest passage/)).toBeTruthy()
  expect(screen.queryByRole('button', { name: /Copy/ })).toBeNull()
})

test('a filing without an answer shows the closest passage', async () => {
  await showing({
    status: 'not_found',
    sentence: null,
    figures: [],
    quote: null,
    highlight: null,
    checks: [],
  })
  expect(screen.getByText(/The filing doesn't say/)).toBeTruthy()
  expect(highlighted()).toHaveLength(0)
})

test('a number that is only nearby is marked in the source', async () => {
  const text = 'The rate rose 23 basis points. Pricing in China drove sales.'
  const quote = 'Pricing in China drove sales.'
  await showing({
    status: 'nearby',
    sentence: 'It rose 23 basis points.',
    figures: [[8, 10]],
    quote,
    highlight: [31, text.length],
    checks: [
      { ...PASSED[1]!, status: 'nearby', detail: '23 is in the passage, but not in the quote.' },
    ],
    read: [{ ...answer().read[0]!, text }],
  })
  expect(document.querySelector('.sheet .near')!.textContent).toBe('23')
  expect(document.querySelector('.sentence .near')!.textContent).toBe('23')
  expect(document.querySelector('.sheet mark')!.textContent).toBe(quote)
})

test('only the nearby number itself is marked, in text and in tables', async () => {
  const text = 'It rose 23 points, not 23,000 or 23.5%, or 2023.\n2024  2023\nPoints  23  19'
  const quote = 'It rose'
  await showing({
    status: 'nearby',
    sentence: 'It rose 23 points.',
    figures: [[8, 10]],
    quote,
    highlight: [0, quote.length],
    read: [{ ...answer().read[0]!, text }],
  })
  const marked = [...document.querySelectorAll('.sheet .near')]
  expect(marked.map((one) => [one.tagName, one.textContent])).toEqual([
    ['SPAN', '23'],
    ['TD', '23'],
  ])
})

test('a question without a company asks for one', async () => {
  const problem: Line = { type: 'problem', kind: 'no_company', message: 'Name one company.' }
  const { asked, user } = await askSomething(problem)
  expect(screen.getByText('Name one company.')).toBeTruthy()
  expect((screen.getByLabelText('Your question') as HTMLInputElement).value).toBe('Why?')
  await user.click(screen.getByRole('button', { name: /Company from question/ }))
  await user.click(screen.getByRole('button', { name: /^Apple/ }))
  await user.click(screen.getByRole('button', { name: 'Ask' }))
  expect(asked[1]!.body.company).toBe('AAPL')
})

test('an error says what to do and can be tried again', async () => {
  const { asked, user } = await askSomething({ type: 'error', message: "Ollama isn't running." })
  expect(screen.getByRole('alert').textContent).toContain("Ollama isn't running.")
  await user.click(screen.getByRole('button', { name: 'Try again' }))
  expect(asked[1]!.body.question).toBe('Why?')
})

test('trying again after an error keeps the company and year', async () => {
  const { asked, user } = await showing({})
  await user.click(screen.getByRole('button', { name: 'Ask again' }))
  await asked[1]!.send({ type: 'error', message: "Ollama isn't running." })
  await user.click(screen.getByRole('button', { name: 'Try again' }))
  expect(asked[2]!.body).toMatchObject({ company: 'AAPL', year: 2024 })
})

test('a company chosen for the ask box is not used for other questions', async () => {
  const { asked, user } = await open('#/filings/AAPL')
  await user.click(await screen.findByRole('button', { name: 'Ask about fiscal 2024' }))
  await user.click(screen.getByRole('link', { name: 'Test results' }))
  await user.click(await screen.findByRole('button', { name: 'What was revenue?' }))
  expect(asked[0]!.body).toMatchObject({ company: null, year: null })
})

test('only examples about reports that are ready are offered', async () => {
  await open()
  expect(await screen.findByText(/Apple's sales in Greater China/)).toBeTruthy()
  expect(screen.queryByText(/How much did IBM/)).toBeNull()
})

test('stopping ends the question and keeps its words', async () => {
  const { asked, user } = await askSomething(LINES[0]!)
  await user.click(screen.getByRole('button', { name: 'Stop' }))
  expect(asked[0]!.signal.aborted).toBe(true)
  expect((screen.getByLabelText('Your question') as HTMLInputElement).value).toBe('Why?')
})

test('answers are still there after a reload', async () => {
  await showing({})
  const address = location.hash
  document.body.innerHTML = ''
  await open(address)
  expect(screen.getByRole('heading', { level: 1 }).textContent).toContain('Greater China')
})

test('a saved answer that is gone says so', async () => {
  await open('#/answer/unknown')
  expect(screen.getByText(/no longer saved/)).toBeTruthy()
})

test('a changed setting is sent with the next question', async () => {
  const { asked, user } = await open('#/settings')
  await user.click(screen.getByRole('radio', { name: 'Keyword' }))
  await user.click(screen.getByRole('link', { name: 'Ask' }))
  await user.type(await screen.findByLabelText('Your question'), 'Why?{Enter}')
  expect(asked[0]!.body.settings).toEqual({ ...TESTED, search_by: 'keyword' })
})

test('missed targets are marked in words', async () => {
  await open('#/results')
  const row = (await screen.findByText('Wrongly refused')).closest('tr')!
  expect(within(row).getAllByText('Missed')).toHaveLength(2)
  const met = screen.getByText('Correct figure').closest('tr')!
  expect(within(met).queryByText('Missed')).toBeNull()
  expect(within(met).getAllByText('97%')).toHaveLength(2)
})

test('answers that no person has marked yet are counted', async () => {
  await open('#/results')
  const waiting = await screen.findByText(/no person has marked yet/)
  expect(waiting.textContent).toBe(
    'FilingProof has 1 text answer that no person has marked yet. It is not in these scores.',
  )
})

test('test questions can be cut down to the mistakes', async () => {
  const { user } = await open('#/results')
  expect(await screen.findByText('What was revenue?')).toBeTruthy()
  await user.click(screen.getByRole('radio', { name: 'Mistakes' }))
  expect(screen.queryByText('What was revenue?')).toBeNull()
  expect(screen.getAllByText('The answer is about 2034, not 2026.').length).toBeGreaterThan(0)
})

test('a report can be chosen from the filings', async () => {
  const { user } = await open('#/filings/AAPL')
  expect(await screen.findByText(/Tables couldn't be read/)).toBeTruthy()
  await user.click(screen.getByRole('button', { name: 'Ask about fiscal 2024' }))
  expect(screen.getByRole('button', { name: /^Apple/ })).toBeTruthy()
  expect(screen.getByRole('button', { name: /^Fiscal 2024/ })).toBeTruthy()
})

test('a company that is not ready says how to add it', async () => {
  await open('#/filings/KO')
  expect(await screen.findByText('uv run filingproof index KO')).toBeTruthy()
})

test('search opens a screen or asks what was typed', async () => {
  const { asked, user } = await open()
  await user.keyboard('{Control>}k{/Control}')
  await user.type(screen.getByRole('combobox'), 'How many stores?{Enter}')
  expect(asked[0]!.body.question).toBe('How many stores?')
})
