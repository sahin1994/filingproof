import { expect, test } from 'vitest'
import { LINES as ALL, PASSED } from '../testing/recorded'
import type { StepLine } from './api'
import { NOTHING_YET, follow, rows } from './progress'
import { TESTED } from './settings'

const LINES = ALL.slice(0, -1) as StepLine[] // without the answer

const after = (lines: StepLine[]) => lines.reduce(follow, NOTHING_YET)
const states = (lines: StepLine[]) => rows(after(lines), TESTED).map((row) => row.state)
const notes = (lines: StepLine[]) => rows(after(lines), TESTED).map((row) => row.note)

test('five steps are waiting at first', () => {
  expect(states([])).toEqual(['waiting', 'waiting', 'waiting', 'waiting', 'waiting'])
})

test('each step is on and then done', () => {
  expect(states(LINES.slice(0, 1))[0]).toBe('on')
  expect(states(LINES.slice(0, 3)).slice(0, 3)).toEqual(['done', 'on', 'waiting'])
})

test('steps say what they really found', () => {
  expect(notes(LINES)).toEqual([
    'Apple, fiscal 2024',
    '3 of 6 passages look relevant',
    '2 kept for the model',
    'ornith:9b',
    'Passed',
  ])
})

const FAILED: StepLine = {
  type: 'done',
  step: 'check',
  checks: [{ ...PASSED[1]!, status: 'fail', detail: '$66.9 billion is not in the quote.' }],
}

test('a failed check sends the answer back to be written again', () => {
  const failed = [...LINES.slice(0, 9), FAILED]
  expect(notes(failed)[4]).toBe('$66.9 billion is not in the quote.')
  const again = [...failed, { type: 'start', step: 'write' } as StepLine]
  expect(states(again).slice(3)).toEqual(['on', 'waiting'])
  expect(notes(again)[3]).toBe("Try 2. The first one didn't pass.")
})

test('the map gets the passages of each step', () => {
  expect(after(LINES.slice(0, 4))).toMatchObject({ total: 6, candidates: [2, 5, 6], read: [] })
  expect(after(LINES)).toMatchObject({ read: [2, 5] })
})

test('the ranking step says when ranking is off', () => {
  const names = rows(NOTHING_YET, { ...TESTED, rerank: false }).map((row) => row.name)
  expect(names[2]).toBe('Keep the first ones found')
})
