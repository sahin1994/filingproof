import type { Report } from './logic/api'

/** Questions to start with. The engine has answered, or rightly refused, each one in a test run. */
const EXAMPLES: Record<string, string[]> = {
  'Across reports': [
    'Compare Apple and IBM sales in fiscal 2025.',
    "How much did IBM's sales grow from fiscal 2023 to fiscal 2025?",
    'Which of Apple, Walmart, IBM, FedEx and ConocoPhillips had the highest net income in fiscal 2024?',
    'What share of its revenue did Walmart keep as operating income in fiscal 2025?',
    'What do Apple and Walmart each say about tariffs in their fiscal 2025 reports?',
  ],
  Figures: [
    "What were Apple's sales in Greater China in fiscal 2024?",
    'How much did IBM spend on advertising in fiscal 2025?',
    "What were Walmart's total assets at the end of fiscal 2026?",
    'How many people did ConocoPhillips employ at the end of fiscal 2023?',
    'How much did FedEx pay for ShopRunner in fiscal 2021?',
  ],
  Explanations: [
    "Why did Apple's iPhone revenue fall in fiscal 2023?",
    "Why did FedEx's operating income improve in fiscal 2024?",
    'Did Walmart split its shares in fiscal 2024?',
    "What lifted Apple's iPhone sales in fiscal 2022?",
  ],
  'Not in the filing': [
    'How many Apple stores were open in India at the end of fiscal 2026?',
    'How much revenue did IBM earn from quantum computing in fiscal 2025?',
    'How much did Walmart earn from selling bananas in fiscal 2024?',
  ],
}

const COMPANIES = ['Apple', 'Walmart', 'IBM', 'FedEx', 'ConocoPhillips']

/** The examples whose companies have reports that are ready to search. */
export function examplesFor(reports: Report[]): Record<string, string[]> {
  const ready = new Set(reports.filter((report) => report.ready).map((report) => report.company))
  const canAsk = (question: string) =>
    COMPANIES.filter((company) => question.includes(company)).every((company) => ready.has(company))
  const groups = Object.entries(EXAMPLES).map(([name, all]) => [name, all.filter(canAsk)] as const)
  return Object.fromEntries(groups.filter(([, questions]) => questions.length))
}
