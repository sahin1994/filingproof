/* Replies in the shape the server sends, cut down from real ones. */
import type { AgentReport, Answer, Check, Line, Reading, Task } from '../logic/api'
import { TESTED } from '../logic/settings'

export const TABLE_TEXT = [
  'The following table shows net sales (in millions):',
  '2024  2023  2022',
  'Greater China:',
  'Net sales  $  66,952  $  72,559  $  74,200',
  'Operating income  $  27,082  $  30,328  $  31,153',
].join('\n')
const ROW = 'Net sales  $  66,952  $  72,559  $  74,200'
const start = TABLE_TEXT.indexOf(ROW)

export const PASSED: Check[] = [
  { name: 'quote', status: 'pass', detail: 'Financial Statements and Notes' },
  { name: 'numbers', status: 'pass', detail: '$66,952 million' },
  { name: 'unit', status: 'pass', detail: 'The table is in millions' },
  { name: 'year', status: 'pass', detail: 'Fiscal 2024' },
]

export function answer(changes: Partial<Answer> = {}): Answer {
  const sentence = 'Net sales in Greater China were $66,952 million.'
  const figure = '$66,952 million'
  const at = sentence.indexOf(figure)
  return {
    question: "What were Apple's sales in Greater China in fiscal 2024?",
    ticker: 'AAPL',
    company: 'Apple',
    fiscal_year: 2024,
    years: [2024],
    period_end: '2024-09-28',
    url: 'https://www.sec.gov/filing.htm',
    passages: 6,
    status: 'answered',
    sentence,
    figures: [[at, at + figure.length]],
    quote: ROW,
    highlight: [start, start + ROW.length],
    first_try: null,
    checks: PASSED,
    source: 2,
    read: [
      {
        position: 2,
        section: 'Financial Statements and Notes',
        text: TABLE_TEXT,
        meaning_rank: 1,
        keyword_rank: 3,
        score: 7.25,
      },
      {
        position: 5,
        section: 'Risk Factors',
        text: 'Sales in China depend on trade rules.',
        meaning_rank: 2,
        keyword_rank: null,
        score: -1.5,
      },
    ],
    candidates: [2, 5, 6],
    seconds: { scope: 0.01, search: 0.1, rank: 0.4, write: 4, check: 0.01 },
    settings: TESTED,
    ...changes,
  }
}

export const LINES: Line[] = [
  { type: 'start', step: 'scope' },
  {
    type: 'done',
    step: 'scope',
    scope: { ticker: 'AAPL', company: 'Apple', fiscal_year: 2024, years: [2024], passages: 6 },
  },
  { type: 'start', step: 'search' },
  { type: 'done', step: 'search', positions: [2, 5, 6] },
  { type: 'start', step: 'rank' },
  { type: 'done', step: 'rank', positions: [2, 5] },
  { type: 'start', step: 'write' },
  { type: 'done', step: 'write' },
  { type: 'start', step: 'check' },
  { type: 'done', step: 'check', checks: PASSED },
  { type: 'answer', answer: answer() },
]

const IBM_TEXT = [
  '(in millions):',
  'For the year ended December 31:  2025  2024',
  'Total revenue  $  67,535  $  62,753',
].join('\n')
const APPLE_TEXT = ['(in millions):', '2025  2024', 'Total net sales  $  416,161  $  391,035'].join(
  '\n',
)

function reading(id: string, company: string, text: string): Reading {
  return {
    id,
    company,
    fiscal_year: 2025,
    period_end: company === 'IBM' ? '2025-12-31' : '2025-09-27',
    url: `https://www.sec.gov/${company}.htm`,
    question: `What was ${company}'s total revenue in fiscal 2025?`,
    section: 'Financial Statements and Notes',
    text,
    highlight: [text.indexOf('Total'), text.length],
    checks: PASSED,
    seconds: 4.2,
  }
}

const COMPARED =
  "Apple's total revenue was $416,161 million in fiscal 2025, $348,626 million more than IBM's, " +
  'which was $67,535 million.'

const lookUp = (id: string, ticker: string, company: string, found: string, ids: string[]) => ({
  id,
  turn: 1,
  tool: 'get_figure',
  title: `${company}: total revenue, fiscal 2025`,
  arguments: { ticker, measure: 'total revenue', fiscal_years: [2025] },
  told: `${ids[0]}. ${company}, total revenue, fiscal 2025: ${found}`,
  reads: [
    {
      company,
      fiscal_year: 2025,
      question: `What was ${company}'s total revenue in fiscal 2025?`,
      passages: 512,
      candidates: 30,
      read: 8,
      status: 'answered' as const,
      checks_passed: 4,
      checks: 4,
      seconds: 3.9,
    },
  ],
  found,
  problem: null,
  ids,
  seconds: 4,
})

export const TASKS: Task[] = [
  lookUp('T1', 'AAPL', 'Apple', '$416,161 million', ['F1']),
  lookUp('T2', 'IBM', 'IBM', '$67,535 million', ['F2']),
  {
    id: 'T3',
    turn: 2,
    tool: 'calculate',
    title: 'Work out the difference',
    arguments: { operation: 'difference', ids: ['F1', 'F2'] },
    told: `C1. ${COMPARED}`,
    reads: [],
    found: '$348,626 million',
    problem: null,
    ids: ['C1'],
    seconds: 0.01,
  },
]

export function report(changes: Partial<AgentReport> = {}): AgentReport {
  const figure = {
    measure: 'total revenue',
    year: 2025,
    kind: 'money' as const,
    called: null,
    doubt: null,
  }
  return {
    question: 'compare apple and ibm sales in 2025',
    status: 'answered',
    lines: [{ text: COMPARED, cites: ['F1', 'F2'], result: 'C1', about: null, doubt: null }],
    figures: [
      {
        ...figure,
        id: 'F1',
        ticker: 'AAPL',
        company: 'Apple',
        amount: 416_161e6,
        shown: '$416,161 million',
        cell: '$416,161',
        called: 'Total net sales',
        reading: 'R1',
      },
      {
        ...figure,
        id: 'F2',
        ticker: 'IBM',
        company: 'IBM',
        amount: 67_535e6,
        shown: '$67,535 million',
        cell: '$67,535',
        reading: 'R2',
      },
    ],
    results: [
      {
        id: 'C1',
        operation: 'difference',
        shown: '$348,626 million',
        sentence: COMPARED,
        formula: '$416,161 million − $67,535 million = $348,626 million',
      },
    ],
    statements: [],
    readings: [reading('R1', 'Apple', APPLE_TEXT), reading('R2', 'IBM', IBM_TEXT)],
    notes: ["These years don't end together."],
    tasks: TASKS,
    thinking: [3.1, 1.4],
    seconds: 17.2,
    settings: TESTED,
    ...changes,
  }
}

const IBM_SCOPE = { ticker: 'IBM', company: 'IBM', fiscal_year: 2025, years: [2025], passages: 5 }

/** The agent compares two companies, up to its second reading. */
export const AGENT_LINES: Line[] = [
  { type: 'path', path: 'agent', why: 'It compares companies.' },
  { type: 'start', step: 'plan' },
  { type: 'tasks', tasks: TASKS.slice(0, 2).map((t) => ({ ...t, found: null, seconds: 0 })) },
  { type: 'task_start', task: { ...TASKS[0]!, found: null } },
  { type: 'task_done', task: TASKS[0]! },
  { type: 'task_start', task: { ...TASKS[1]!, found: null } },
  { type: 'start', step: 'scope', task: 'T2' },
  { type: 'done', step: 'scope', task: 'T2', scope: IBM_SCOPE },
  { type: 'start', step: 'search', task: 'T2' },
  { type: 'done', step: 'search', task: 'T2', positions: [1, 3] },
]
