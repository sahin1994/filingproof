/** What every screen can use. */
import { createContext, useContext } from 'react'
import type { Models, Path, Report } from './api'
import type { Settings } from './settings'
import type { SavedAnswer } from './storage'
import type { Notice, Running } from './useQuestions'

/** What was picked by hand. Null means: take it from the question. */
export interface Chosen {
  company: string | null
  year: number | null
  path: Path
}

export const NOTHING_CHOSEN: Chosen = { company: null, year: null, path: 'auto' }

export interface AppState {
  settings: Settings
  change: (changes: Partial<Settings>) => void
  reports: Report[] | null // null while loading
  reportsProblem: string | null
  models: Models | null
  chosen: Chosen
  choose: (chosen: Chosen) => void
  ask: (question: string, chosen?: Chosen) => void // without `chosen`, all of it comes from the question
  stop: () => void
  running: Running | null
  notice: Notice | null
  answers: SavedAnswer[]
  mark: (id: string, mark: 'right' | 'wrong') => void
  toast: (text: string) => void
}

export const AppContext = createContext<AppState | null>(null)

export function useApp(): AppState {
  return useContext(AppContext)!
}

export function go(address: string) {
  location.hash = address
}

export function longDate(date: string): string {
  const options = { day: 'numeric', month: 'long', year: 'numeric' } as const
  return new Date(`${date}T12:00`).toLocaleDateString('en-GB', options)
}
