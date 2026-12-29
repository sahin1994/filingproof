/** Settings and recent answers, kept in this browser only. */
import type { AgentReport, Answer } from './api'
import { ALLOWED, DEFAULTS, type Settings } from './settings'

export interface SavedAnswer {
  id: string
  answer: Answer | AgentReport
  mark?: 'right' | 'wrong'
}

/** Whether the agent gave this answer. */
export function isReport(answer: Answer | AgentReport): answer is AgentReport {
  return 'lines' in answer
}

export const MOST_ANSWERS = 20
const SETTINGS = 'filingproof.settings'
const ANSWERS = 'filingproof.answers'

export function loadSettings(): Settings {
  const saved = read(SETTINGS) as Partial<Settings> | null
  const names = Object.keys(DEFAULTS) as (keyof Settings)[]
  const good = names.filter((name) => ALLOWED[name](saved?.[name]))
  return { ...DEFAULTS, ...Object.fromEntries(good.map((name) => [name, saved![name]])) }
}

export function saveSettings(settings: Settings): void {
  write(SETTINGS, settings)
}

export function loadAnswers(): SavedAnswer[] {
  const saved = read(ANSWERS)
  return Array.isArray(saved) ? saved.filter(isAnswer) : []
}

/** Saves as many as fit, newest first, and gives back the ones that are kept. */
export function saveAnswers(answers: SavedAnswer[]): SavedAnswer[] {
  let kept = answers.slice(0, MOST_ANSWERS)
  while (kept.length && !write(ANSWERS, kept)) kept = kept.slice(0, -1)
  // The newest answer stays on the screen, even if the browser saves nothing at all.
  return kept.length ? kept : answers.slice(0, 1)
}

function isAnswer(saved: Partial<SavedAnswer> | null): boolean {
  const answer = saved?.answer
  if (!saved?.id || !answer?.question || !answer.settings) return false
  const lists = isReport(answer)
    ? [
        answer.lines,
        answer.figures,
        answer.results,
        answer.statements,
        answer.readings,
        answer.notes,
        answer.tasks,
        answer.thinking,
      ]
    : [answer.read, answer.checks, answer.figures, answer.candidates]
  return lists.every(Array.isArray)
}

function read(name: string): unknown {
  try {
    return JSON.parse(localStorage.getItem(name) ?? 'null')
  } catch {
    return null
  }
}

/** False when the browser has no room left, or allows no storage. */
function write(name: string, value: unknown): boolean {
  try {
    localStorage.setItem(name, JSON.stringify(value))
    return true
  } catch {
    return false
  }
}
