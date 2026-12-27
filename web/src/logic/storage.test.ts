import { expect, test, vi } from 'vitest'
import { answer } from '../testing/recorded'
import { MOST_ANSWERS, loadAnswers, loadSettings, saveAnswers, saveSettings } from './storage'
import { DEFAULTS } from './settings'

const saved = (id: string) => ({ id, answer: answer({ question: `Question ${id}?` }) })

test('settings come back as they were saved', () => {
  saveSettings({ ...DEFAULTS, theme: 'dark', passages_read: 5 })
  expect(loadSettings()).toEqual({ ...DEFAULTS, theme: 'dark', passages_read: 5 })
})

test.each([
  ['nothing saved', null],
  ['damaged', '{"theme":'],
  ['not an object', '7'],
  [
    'values that no longer exist',
    '{"theme":"pink","passages_read":99,"candidates":"many","old":1}',
  ],
])('settings fall back to the defaults: %s', (_, text) => {
  if (text) localStorage.setItem('filingproof.settings', text)
  expect(loadSettings()).toEqual(DEFAULTS)
})

test('one bad value does not lose the good ones', () => {
  localStorage.setItem('filingproof.settings', '{"theme":"dark","extra_tries":9}')
  expect(loadSettings()).toEqual({ ...DEFAULTS, theme: 'dark' })
})

test('answers come back, newest first, up to a limit', () => {
  const many = Array.from({ length: MOST_ANSWERS + 3 }, (_, i) => saved(String(i)))
  saveAnswers(many)
  expect(loadAnswers().map((s) => s.id)).toEqual(many.slice(0, MOST_ANSWERS).map((s) => s.id))
})

test.each(['{', '{}', '[{"id":"1"}]', '[null, 3]'])('damaged answers are left out: %s', (text) => {
  localStorage.setItem('filingproof.answers', text)
  expect(loadAnswers()).toEqual([])
})

test('when the browser is full, the oldest answers go first', () => {
  const real = Storage.prototype.setItem
  vi.spyOn(Storage.prototype, 'setItem').mockImplementation(function (this: Storage, key, text) {
    if (JSON.parse(text).length > 2) throw new DOMException('Full', 'QuotaExceededError')
    real.call(this, key, text)
  })
  expect(saveAnswers(['c', 'b', 'a'].map(saved)).map((s) => s.id)).toEqual(['c', 'b'])
  expect(loadAnswers().map((s) => s.id)).toEqual(['c', 'b'])
})
