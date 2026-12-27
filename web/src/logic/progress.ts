/** Follows a question while it runs, from the lines the server sends. */
import type { Check, Line, Scope, Step } from './api'
import type { Choices } from './settings'

const STEPS: [Step, string][] = [
  ['scope', 'Find the company and year'],
  ['search', 'Search the report'],
  ['rank', 'Rank what was found'],
  ['write', 'Write the answer'],
  ['check', 'Check it against the filing'],
]

export interface Progress {
  scope: Scope | null
  total: number // passages in the report
  candidates: number[]
  read: number[]
  tries: number
  checks: Check[] | null
  now: { step: Step; done: boolean } | null
}

export interface Row {
  step: Step
  name: string
  state: 'waiting' | 'on' | 'done'
  note: string
}

export const NOTHING_YET: Progress = {
  scope: null,
  total: 0,
  candidates: [],
  read: [],
  tries: 0,
  checks: null,
  now: null,
}

export function follow(progress: Progress, line: Line): Progress {
  if (line.type === 'start') {
    const now = { step: line.step, done: false }
    if (line.step !== 'write') return { ...progress, now }
    return { ...progress, now, tries: progress.tries + 1, checks: null }
  }
  if (line.type !== 'done') return progress
  const next = { ...progress, now: { step: line.step, done: true } }
  if (line.step === 'scope') return { ...next, scope: line.scope, total: line.scope.passages }
  if (line.step === 'search') return { ...next, candidates: line.positions }
  if (line.step === 'rank') return { ...next, read: line.positions }
  if (line.step === 'check') return { ...next, checks: line.checks }
  return next
}

export function rows(progress: Progress, settings: Choices): Row[] {
  const { now } = progress
  const reached = now ? STEPS.findIndex(([step]) => step === now.step) : -1
  return STEPS.map(([step, name], index) => {
    const done = index < reached || (index === reached && now!.done)
    const state = done ? 'done' : index === reached ? 'on' : 'waiting'
    return {
      step,
      name: step === 'rank' && !settings.rerank ? 'Keep the first ones found' : name,
      state,
      note: state === 'waiting' ? '' : note(step, done, progress, settings.model),
    }
  })
}

function note(step: Step, done: boolean, progress: Progress, model: string): string {
  if (step === 'write') {
    return progress.tries > 1 ? `Try ${progress.tries}. The first one didn't pass.` : model
  }
  if (!done) return ''
  if (step === 'scope') return `${progress.scope!.company}, fiscal ${progress.scope!.fiscal_year}`
  if (step === 'search') {
    return `${progress.candidates.length} of ${progress.total} passages look relevant`
  }
  if (step === 'rank') return `${progress.read.length} kept for the model`
  if (!progress.checks?.length) return 'There was no quote to check'
  const wrong = progress.checks.find((check) => check.status === 'fail')
  return wrong ? wrong.detail : 'Passed'
}
