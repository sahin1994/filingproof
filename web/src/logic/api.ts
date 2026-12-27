/** The calls to the server, and the shapes it replies with. */
import type { Choices, SearchChoices } from './settings'
import { searchQuery } from './settings'

export type Step = 'scope' | 'search' | 'rank' | 'write' | 'check'
export type Place = [start: number, end: number]

export interface Check {
  name: 'quote' | 'numbers' | 'unit' | 'year'
  status: 'pass' | 'fail' | 'nearby' | 'unknown'
  detail: string
}

export interface Scope {
  ticker: string
  company: string
  fiscal_year: number
  years: number[]
  passages: number
}

export interface ReadPassage {
  position: number
  section: string
  text: string
  meaning_rank: number | null
  keyword_rank: number | null
  score: number
}

export interface Answer extends Scope {
  question: string
  period_end: string
  url: string
  status: 'answered' | 'corrected' | 'nearby' | 'not_found' | 'blocked'
  sentence: string | null
  figures: Place[]
  quote: string | null
  highlight: Place | null
  first_try: string | null
  checks: Check[]
  source: number | null
  read: ReadPassage[]
  candidates: number[]
  seconds: Partial<Record<Step, number>>
  settings: Choices
}

export type LastLine =
  | { type: 'answer'; answer: Answer }
  | { type: 'problem'; kind: string; message: string }
  | { type: 'error'; message: string }

export type Line =
  | { type: 'start'; step: Step }
  | { type: 'done'; step: 'scope'; scope: Scope }
  | { type: 'done'; step: 'search' | 'rank'; positions: number[] }
  | { type: 'done'; step: 'write' }
  | { type: 'done'; step: 'check'; checks: Check[] }
  | LastLine

export interface Question {
  question: string
  company: string | null
  year: number | null
  settings: Choices
}

export interface Report {
  ticker: string
  company: string
  fiscal_year: number
  period_end: string
  filed: string
  url: string
  ready: boolean
  tables_readable: boolean
}

export interface TestedQuestion {
  id: number
  question: string
  answerable: boolean
  status: string
  sentence: string | null
  grade: string
  passage_found: boolean
  failed?: string[]
}

export interface TestRun {
  date: string
  scores: Record<string, string | number>
  questions: TestedQuestion[]
}

export interface Target {
  name: string
  shown: string
  measure: string
  at_least?: number
  under?: number
}

export interface TestSet {
  name: string
  title: string
  note: string
  filingproof: TestRun
  plain: TestRun | null
}

export interface Results {
  targets: Target[]
  sets: TestSet[]
}

export interface Effect {
  questions: { id: number; question: string; found: boolean }[]
}

export interface Models {
  models: string[]
  chosen: string
  problem: string | null
}

const NOT_RUNNING =
  "The FilingProof server isn't running. Start it in the terminal with: uv run filingproof serve"
const CUT_OFF = 'The connection to the server stopped before the answer was ready.'
const PROBLEM = 'The FilingProof server had a problem. The terminal it runs in says more.'
const REFUSED = "The server didn't accept this question. Try again with the tested setup."

/** Asks a question. `hear` gets each line as it arrives. The last is an answer or a problem. */
export async function ask(
  question: Question,
  hear: (line: Line) => void,
  stop: AbortSignal,
): Promise<void> {
  let ended = false
  const pass = (line: Line) => {
    if (stop.aborted || ended) return
    ended = line.type !== 'start' && line.type !== 'done'
    hear(line)
  }
  let started = false
  try {
    const reply = await fetch('/api/ask', {
      method: 'POST',
      headers: { 'content-type': 'application/json' },
      body: JSON.stringify(question),
      signal: stop,
    })
    if (reply.status === 422) return pass({ type: 'error', message: REFUSED })
    if (!reply.ok || !reply.body) return pass({ type: 'error', message: await reason(reply) })
    started = true
    for await (const line of readLines(reply.body)) pass(JSON.parse(line))
    pass({ type: 'error', message: CUT_OFF })
  } catch {
    pass({ type: 'error', message: started ? CUT_OFF : NOT_RUNNING })
  }
}

async function* readLines(body: ReadableStream<Uint8Array>): AsyncGenerator<string> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let rest = ''
  for (;;) {
    const { done, value } = await reader.read()
    if (done) return
    const lines = (rest + decoder.decode(value, { stream: true })).split('\n')
    rest = lines.pop()!
    yield* lines.filter(Boolean)
  }
}

export const getReports = () => get<Report[]>('/api/reports')
export const getResults = () => get<Results>('/api/results')
export const getModels = () => get<Models>('/api/models')
export const getEffect = (choices: SearchChoices) =>
  get<Effect>(`/api/effect?${searchQuery(choices)}`)

async function get<T>(address: string): Promise<T> {
  const reply = await fetch(address).catch(() => null)
  if (!reply) throw new Error(NOT_RUNNING)
  if (!reply.ok) throw new Error(await reason(reply))
  return reply.json()
}

async function reason(reply: Response): Promise<string> {
  const body = await reply.json().catch(() => null)
  return typeof body?.detail === 'string' ? body.detail : PROBLEM
}
