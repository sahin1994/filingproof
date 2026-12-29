import { screen, within } from '@testing-library/react'
import { expect, test } from 'vitest'
import type { AgentReport, Line } from './logic/api'
import { AGENT_LINES, LINES, TASKS, answer, report } from './testing/recorded'
import { open } from './testing/server'

const QUESTION = 'compare apple and ibm sales in 2025'

async function askAgent(...lines: Line[]) {
  const { asked, user } = await open()
  await user.type(screen.getByLabelText('Your question'), `${QUESTION}{Enter}`)
  await asked[0]!.send(...lines)
  return { asked, user, send: asked[0]!.send }
}

const showing = (changes: Partial<AgentReport> = {}) =>
  askAgent(AGENT_LINES[0]!, { type: 'report', report: report(changes) })
const evidence = () => screen.getByRole('complementary', { name: 'Evidence' })
const outlined = () => evidence().querySelector('.quoted .figure')!.textContent

test('the plan grows while the agent works', async () => {
  const { send } = await askAgent(...AGENT_LINES)
  const [plan, apple, ibm] = document.querySelectorAll('.steps > li')
  expect(plan!.textContent).toContain('It compares companies.')
  expect(apple!.className).toBe('done')
  expect(apple!.textContent).toContain('$416,161 million')
  expect(ibm!.className).toBe('on')
  expect(
    within(ibm as HTMLElement)
      .getByText('Search the report')
      .closest('li')!.className,
  ).toBe('done')
  expect(screen.getByText(/IBM, fiscal 2025\. Each square/)).toBeTruthy()
  expect(document.querySelectorAll('.map i.candidate')).toHaveLength(2)
  await send({ type: 'task_done', task: TASKS[1]! }, { type: 'start', step: 'plan' })
  expect(document.querySelector('.steps > li:last-child')!.textContent).toContain('next')
})

test('each tool call is shown as it is made, with the steps inside the one that runs', async () => {
  await askAgent(...AGENT_LINES)
  const [, apple, ibm] = document.querySelectorAll<HTMLElement>('.steps > li')
  const call = 'get_figure(ticker: "IBM", measure: "total revenue", fiscal_years: [2025])'
  expect(within(ibm!).getByText(call).tagName).toBe('CODE')
  const inside = within(ibm!).getAllByRole('listitem')
  expect(inside.map((step) => step.className)).toEqual([
    'done',
    'done',
    'waiting',
    'waiting',
    'waiting',
  ])
  expect(within(ibm!).getByText('2 of 5 passages look relevant')).toBeTruthy()
  expect(within(apple!).queryAllByRole('listitem')).toHaveLength(0)
})

test('a step that finds nothing says why', async () => {
  const { send } = await askAgent(...AGENT_LINES)
  const problem = 'IBM has no report that covers fiscal 2031.'
  await send({ type: 'task_done', task: { ...TASKS[1]!, found: null, problem } })
  expect(screen.getByText(problem).closest('li')!.className).toBe('problem')
})

test('the answer page leads from a sentence to each filing', async () => {
  const { user } = await showing()
  expect(screen.getByText(/348,626 million more than/)).toBeTruthy()
  expect(outlined()).toBe('$416,161')
  await user.click(screen.getByRole('button', { name: 'Show source 2, IBM fiscal 2025' }))
  expect(outlined()).toBe('$67,535')
  expect(within(evidence()).getByText(/IBM annual report, fiscal 2025/)).toBeTruthy()
  await user.click(screen.getByRole('button', { name: '$416,161 million' }))
  expect(outlined()).toBe('$416,161')
})

test('figures, calculations and notes are written out', async () => {
  const { user } = await showing()
  const figures = screen.getByRole('table', { name: 'Total revenue' })
  const rows = within(figures).getAllByRole('row')
  expect(rows.map((row) => row.textContent)).toEqual([
    expect.stringContaining('Apple'),
    expect.stringContaining('IBM'),
  ])
  expect(screen.getByText(/\$67,535 million = \$348,626 million/)).toBeTruthy()
  expect(screen.getByText("These years don't end together.")).toBeTruthy()
  await user.click(within(figures).getByRole('button', { name: /IBM/ }))
  expect(outlined()).toBe('$67,535')
})

test('the steps show what the agent did', async () => {
  const { user } = await showing()
  await user.click(screen.getByRole('tab', { name: 'Steps' }))
  expect(within(evidence()).getByText('Work out the difference')).toBeTruthy()
  expect(within(evidence()).getByText(/17\.2 s/)).toBeTruthy()
})

test('the tool calls are grouped by what the model decided', async () => {
  const { user } = await showing()
  await user.click(screen.getByRole('tab', { name: 'Steps' }))
  const steps = within(evidence())
  const first = within(steps.getByRole('region', { name: 'Decision 1' }))
  expect(first.getByText('The model made 2 tool calls after 3.1 s')).toBeTruthy()
  expect(first.getByText('F1')).toBeTruthy()
  const second = within(steps.getByRole('region', { name: 'Decision 2' }))
  expect(second.getByText('The model made 1 tool call after 1.4 s')).toBeTruthy()
  expect(second.getByText('calculate(operation: "difference", ids: ["F1", "F2"])')).toBeTruthy()
})

test('the answer leads to its tool calls', async () => {
  const { user } = await showing()
  await user.click(screen.getByRole('button', { name: 'See its 3 tool calls' }))
  expect(screen.getByRole('tab', { name: 'Steps' }).getAttribute('aria-selected')).toBe('true')
  expect(screen.getByRole('region', { name: 'Decision 1' })).toBeTruthy()
})

test('a tool call opens to show what happened inside', async () => {
  const { user } = await showing()
  await user.click(screen.getByRole('tab', { name: 'Steps' }))
  const first = within(screen.getByRole('region', { name: 'Decision 1' }))
  const [apple] = first.getAllByText('What happened inside')
  await user.click(apple!)
  const inside = within(apple!.closest('details')!)
  expect(inside.getByText("Opened Apple's report for fiscal 2025")).toBeTruthy()
  expect(inside.getByText('30 of 512 passages looked relevant')).toBeTruthy()
  expect(inside.getByText('The model read the best 8 and quoted a line')).toBeTruthy()
  expect(inside.getByText('4 of 4 checks passed')).toBeTruthy()
  expect(inside.getByText(TASKS[0]!.told)).toBeTruthy()
})

test('a reading without an answer, and an answer sent back, are explained', async () => {
  const read = { ...TASKS[0]!.reads[0]!, status: 'not_found' as const, checks: 0, checks_passed: 0 }
  const problem = 'The question also names IBM.'
  const back = { id: 'T2', tool: 'answer', title: 'Choose what to show', arguments: {}, reads: [] }
  const { user } = await showing({
    tasks: [
      { ...TASKS[0]!, found: null, problem: 'No clear amount.', ids: [], reads: [read] },
      { ...TASKS[1]!, ...back, ids: [], found: null, problem },
    ],
  })
  await user.click(screen.getByRole('tab', { name: 'Steps' }))
  expect(screen.getByText('The model read the best 8 and found no answer')).toBeTruthy()
  expect(screen.queryByText(/checks passed/)).toBeNull()
  expect(screen.getByText(`Sent back to the model: ${problem}`)).toBeTruthy()
})

test('a statement says whose report it is from', async () => {
  const text = 'New tariffs may raise costs.'
  const [reading] = report().readings
  await showing({
    lines: [{ text, cites: ['S1'], result: null, about: 'Apple, fiscal 2025', doubt: null }],
    figures: [],
    results: [],
    statements: [
      { id: 'S1', company: 'Apple', year: 2025, text, doubt: null, reading: reading!.id },
    ],
  })
  expect(screen.getByText('Apple, fiscal 2025')).toBeTruthy()
  expect(screen.queryByRole('heading', { name: 'Figures' })).toBeNull()
  expect(evidence().querySelector('.quoted')).toBeTruthy()
})

test('an answer with something missing says so first', async () => {
  const missing = 'There is no Nvidia report to read yet.'
  await showing({ status: 'partial', notes: [missing] })
  expect(screen.getByRole('note').textContent).toContain(missing)
})

test('finding nothing is said plainly', async () => {
  const empty = { lines: [], figures: [], results: [], readings: [] }
  await showing({ status: 'not_found', notes: ['IBM has no report for 2031.'], ...empty })
  expect(screen.getByText('No answer was found.')).toBeTruthy()
  expect(screen.getByText('IBM has no report for 2031.')).toBeTruthy()
  expect(screen.getByText('There is no source to show.')).toBeTruthy()
})

test('an unconfirmed figure is marked', async () => {
  const [apple, ibm] = report().figures
  const doubt = 'The table does not make clear which year 67,535 is for.'
  await showing({ figures: [apple!, { ...ibm!, doubt }] })
  expect(screen.getByText(/1 of 2 figures isn't confirmed/)).toBeTruthy()
  expect(screen.getByText(doubt)).toBeTruthy()
  expect(screen.queryByText(/were each checked/)).toBeNull()
})

test('a doubt goes along when the answer is copied', async () => {
  const [apple, ibm] = report().figures
  const { user } = await showing({ figures: [apple!, { ...ibm!, doubt: 'No unit.' }] })
  await user.click(screen.getByRole('button', { name: 'Copy with sources' }))
  expect(await navigator.clipboard.readText()).toContain(
    '$67,535 million (not confirmed: No unit.)',
  )
})

test('a statement that is not confirmed has no tick', async () => {
  const statement = {
    id: 'S1',
    company: 'IBM',
    year: 2025,
    text: 'IBM sold it.',
    doubt: 'No unit.',
    reading: report().readings[0]!.id,
  }
  const line = {
    text: statement.text,
    cites: ['S1'],
    result: null,
    about: 'IBM',
    doubt: 'No unit.',
  }
  await showing({ lines: [line], figures: [], results: [], statements: [statement] })
  expect(screen.getByText(/1 of 1 statement isn't confirmed/)).toBeTruthy()
})

test('an amount in a sentence leads to its filing even after the same amount', async () => {
  const [apple, ibm] = report().figures
  const old = { ...apple!, id: 'F1', year: 2024, shown: '$50 million', cell: '$50' }
  const now = { ...ibm!, id: 'F2', shown: '$100 million' }
  const text = 'Sales rose by $50 million, from $50 million to $100 million.'
  await showing({
    lines: [{ text, cites: ['F1', 'F2'], result: null, about: null, doubt: null }],
    figures: [old, now],
  })
  const before = screen.getByRole('button', { name: '$50 million' }).previousSibling!.textContent
  expect(before).toMatch(/from $/)
})

test('a damaged saved answer is left out', async () => {
  const saved = { id: 'x', answer: { ...report(), statements: null } }
  localStorage.setItem('filingproof.answers', JSON.stringify([saved]))
  await open()
  expect(screen.queryByText(QUESTION)).toBeNull()
})

test('the path can be chosen by hand', async () => {
  const { asked, user } = await open()
  await user.click(screen.getByRole('button', { name: 'Path chosen for me' }))
  await user.click(screen.getByRole('button', { name: /^Agent/ }))
  await user.type(screen.getByLabelText('Your question'), 'Why?{Enter}')
  expect(asked[0]!.body.path).toBe('agent')
})

test('examples and typed questions let the server choose the path', async () => {
  const { asked } = await askAgent()
  expect(asked[0]!.body).toMatchObject({ path: 'auto', company: null, year: null })
})

test('the agent can try what one report could not answer', async () => {
  const { asked, user } = await open()
  await user.type(screen.getByLabelText('Your question'), 'Why?{Enter}')
  const nothing = answer({ status: 'not_found', sentence: null, figures: [], quote: null })
  await asked[0]!.send(...LINES.slice(0, -1), { type: 'answer', answer: nothing })
  await user.click(screen.getByRole('button', { name: 'Let the agent try' }))
  expect(asked[1]!.body).toMatchObject({ path: 'agent', company: 'AAPL', year: 2024 })
})

test('a comparison asked of one report can be handed to the agent', async () => {
  const message = 'Ask about one company at a time.'
  const { asked, user } = await askAgent(
    { type: 'path', path: 'one', why: 'You chose it.' },
    { type: 'problem', kind: 'many_companies', message },
  )
  await user.click(screen.getByRole('button', { name: 'Let the agent try' }))
  expect(asked[1]!.body).toMatchObject({ path: 'agent', question: QUESTION })
})

test('asking an agent question again stays with the agent', async () => {
  const { asked, user } = await showing()
  await user.click(screen.getByRole('button', { name: 'Ask again' }))
  expect(asked[1]!.body).toMatchObject({ path: 'agent', question: QUESTION })
})

test('agent answers are kept and labelled in the list', async () => {
  await showing()
  const recent = screen.getByRole('region', { name: 'Recent' })
  expect(within(recent).getByText('Agent')).toBeTruthy()
  expect(JSON.parse(localStorage.getItem('filingproof.answers')!)[0].answer.lines).toHaveLength(1)
})
