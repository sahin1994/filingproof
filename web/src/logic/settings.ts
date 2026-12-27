/** What can be changed for a question. The names are the server's own. */
export interface SearchChoices {
  search_by: 'both' | 'meaning' | 'keyword'
  candidates: number
  rerank: boolean
  passages_read: number
}

export interface Choices extends SearchChoices {
  model: string
  extra_tries: number
  show_nearby: boolean
}

export interface Settings extends Choices {
  theme: 'system' | 'light' | 'dark'
  size: 'small' | 'medium' | 'large'
  animations: boolean
  scores: boolean
}

/** The setup that was tested. */
export const TESTED: Choices = {
  search_by: 'both',
  candidates: 50,
  rerank: true,
  passages_read: 8,
  model: 'ornith:9b',
  extra_tries: 1,
  show_nearby: true,
}

export const DEFAULTS: Settings = {
  ...TESTED,
  theme: 'system',
  size: 'medium',
  animations: true,
  scores: true,
}

/** What each setting may be. Used to check settings that were saved earlier. */
export const ALLOWED: { [Name in keyof Settings]: (value: unknown) => boolean } = {
  search_by: oneOf('both', 'meaning', 'keyword'),
  candidates: whole(10, 50),
  rerank: isBoolean,
  passages_read: whole(1, 12),
  model: (value) => typeof value === 'string' && value !== '',
  extra_tries: whole(0, 2),
  show_nearby: isBoolean,
  theme: oneOf('system', 'light', 'dark'),
  size: oneOf('small', 'medium', 'large'),
  animations: isBoolean,
  scores: isBoolean,
}

/** The names on the screen. */
export const LABELS: Record<keyof Choices, string> = {
  search_by: 'Search by',
  candidates: 'Passages from each search',
  rerank: 'Rank them again',
  passages_read: 'Passages the model reads',
  model: 'Model',
  extra_tries: 'Extra tries after a failed check',
  show_nearby: 'If a number is only near the quote',
}

const NAMES = Object.keys(TESTED) as (keyof Choices)[]
const SEARCH_NAMES = ['search_by', 'candidates', 'rerank', 'passages_read'] as const

export function choicesOf(settings: Choices): Choices {
  return Object.fromEntries(NAMES.map((name) => [name, settings[name]])) as unknown as Choices
}

/** The names of the settings that are not the same in both. */
export function differences(a: Choices, b: Choices): (keyof Choices)[] {
  return NAMES.filter((name) => a[name] !== b[name])
}

export function searchQuery(settings: SearchChoices): string {
  return SEARCH_NAMES.map((name) => `${name}=${settings[name]}`).join('&')
}

function oneOf(...values: string[]) {
  return (value: unknown) => values.includes(value as string)
}

function whole(least: number, most: number) {
  return (value: unknown) => Number.isInteger(value) && least <= +value! && +value! <= most
}

function isBoolean(value: unknown) {
  return typeof value === 'boolean'
}
