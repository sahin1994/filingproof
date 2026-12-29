import { type ReactNode, useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { type Models, type Report, getModels, getReports } from './logic/api'
import { AppContext, type AppState, type Chosen, NOTHING_CHOSEN, go } from './logic/app'
import { choicesOf } from './logic/settings'
import { isReport, loadSettings, saveSettings } from './logic/storage'
import { useQuestions } from './logic/useQuestions'
import { SearchEverything } from './parts/SearchEverything'
import { Sidebar } from './parts/Sidebar'
import { AnswerScreen } from './screens/AnswerScreen'
import { AskScreen } from './screens/AskScreen'
import { AgentAnswerScreen } from './screens/AgentAnswerScreen'
import { FilingsScreen } from './screens/FilingsScreen'
import { ResultsScreen } from './screens/ResultsScreen'
import { SettingsScreen } from './screens/SettingsScreen'
import { WorkingScreen } from './screens/WorkingScreen'

export default function App() {
  const [screen = 'ask', detail] = useAddress()
  const [settings, setSettings] = useState(loadSettings)
  const [reports, setReports] = useState<Report[] | null>(null)
  const [reportsProblem, setReportsProblem] = useState<string | null>(null)
  const [models, setModels] = useState<Models | null>(null)
  const [chosen, choose] = useState<Chosen>(NOTHING_CHOSEN)
  const [searching, setSearching] = useState(false)
  const [toastText, toast] = useToast()
  const main = useRef<HTMLElement>(null)

  const questions = useQuestions(
    (id) => {
      if (isWorking()) location.replace(`#/answer/${id}`)
      else toast('Your answer is ready. It is first under Recent.')
    },
    () => {
      if (isWorking()) location.replace('#/ask')
      else toast('Your question ended without an answer. Open Ask to see why.')
      loadModels()
    },
  )
  const loadModels = useCallback(() => void getModels().then(setModels, () => {}), [])

  useEffect(() => {
    getReports().then(setReports, (error: Error) => setReportsProblem(error.message))
    loadModels()
  }, [loadModels])

  useEffect(() => {
    saveSettings(settings)
    const page = document.documentElement
    page.dataset.theme = settings.theme
    page.dataset.size = settings.size
    page.dataset.animations = settings.animations ? 'on' : 'off'
  }, [settings])

  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        setSearching(true)
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [])

  const { start, stop, running, notice, answers, mark } = questions
  const state = useMemo<AppState>(
    () => ({
      settings,
      change: (changes) => setSettings((old) => ({ ...old, ...changes })),
      reports,
      reportsProblem,
      models,
      chosen,
      choose,
      ask: (question, scope = NOTHING_CHOSEN) => {
        start({ question, ...scope, settings: choicesOf(settings) })
        go('/working')
      },
      stop: () => {
        stop()
        go('/ask')
      },
      running,
      notice,
      answers,
      mark,
      toast,
    }),
    [
      settings,
      reports,
      reportsProblem,
      models,
      chosen,
      start,
      stop,
      running,
      notice,
      answers,
      mark,
      toast,
    ],
  )

  const saved = screen === 'answer' ? answers.find((one) => one.id === detail) : undefined
  const title = saved?.answer.question ?? TITLES[screen] ?? 'Ask'
  // A new screen starts at the top, and a screen reader starts reading there.
  const address = `${screen}/${detail}`
  const shownBefore = useRef(address)
  useEffect(() => {
    document.title = `${title} | FilingProof`
    if (shownBefore.current === address) return
    shownBefore.current = address
    main.current?.focus({ preventScroll: true })
    main.current?.scrollTo?.(0, 0)
    window.scrollTo(0, 0)
  }, [address, title])

  let shown: ReactNode = <AskScreen />
  if (screen === 'working' && running) shown = <WorkingScreen running={running} />
  if (screen === 'answer') {
    const answer = saved?.answer
    if (!saved || !answer) shown = <Gone />
    else if (isReport(answer)) {
      shown = <AgentAnswerScreen key={saved.id} report={answer} saved={saved} />
    } else shown = <AnswerScreen key={saved.id} answer={answer} saved={saved} />
  }
  if (screen === 'filings') shown = <FilingsScreen ticker={detail} />
  if (screen === 'results') shown = <ResultsScreen />
  if (screen === 'settings') shown = <SettingsScreen />

  return (
    <AppContext value={state}>
      <a className="skip" href="#main" onClick={(event) => skipTo(event, main.current)}>
        Skip to content
      </a>
      <div className="app">
        <Sidebar screen={screen} detail={detail} onSearch={() => setSearching(true)} />
        <main id="main" tabIndex={-1} ref={main}>
          {shown}
        </main>
      </div>
      {searching && <SearchEverything onClose={() => setSearching(false)} />}
      <div className={toastText ? 'toast on' : 'toast'} role="status">
        {toastText}
      </div>
    </AppContext>
  )
}

const TITLES: Record<string, string> = {
  working: 'Working on it',
  answer: 'Answer',
  filings: 'Filings',
  results: 'Test results',
  settings: 'Settings',
}

function Gone() {
  return (
    <div className="page">
      <h1>This answer is no longer saved</h1>
      <p>
        The browser keeps the last 20 answers. <a href="#/ask">Ask the question again</a>
      </p>
    </div>
  )
}

/** The parts of an address such as #/filings/AAPL. */
function useAddress(): string[] {
  const read = () => location.hash.split('/').slice(1).filter(Boolean)
  const [parts, setParts] = useState(read)
  useEffect(() => {
    const onChange = () => setParts(read())
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return parts
}

function useToast(): [string, (text: string) => void] {
  const [text, setText] = useState('')
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined)
  const show = useCallback((next: string) => {
    clearTimeout(timer.current)
    setText(next)
    timer.current = setTimeout(() => setText(''), 3000)
  }, [])
  useEffect(() => () => clearTimeout(timer.current), [])
  return [text, show]
}

function isWorking() {
  return location.hash === '#/working'
}

/** The address holds the screen, so a normal jump link would leave it. */
function skipTo(event: { preventDefault: () => void }, main: HTMLElement | null) {
  event.preventDefault()
  main?.focus()
}
