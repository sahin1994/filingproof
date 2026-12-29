import { useState } from 'react'
import { useApp } from '../logic/app'
import { isReport } from '../logic/storage'
import { Icon, type IconName } from './Icons'

export const SCREENS: [IconName, string][] = [
  ['ask', 'Ask'],
  ['filings', 'Filings'],
  ['results', 'Test results'],
  ['settings', 'Settings'],
]

interface SidebarProps {
  screen: string
  detail?: string
  onSearch: () => void
}

export function Sidebar({ screen, detail, onSearch }: SidebarProps) {
  const { answers, running, models, settings } = useApp()
  const [folded, setFolded] = useState(false)
  const shortcut = /Mac/.test(navigator.platform) ? '⌘K' : 'Ctrl K'
  return (
    <aside className={folded ? 'sidebar folded' : 'sidebar'} aria-label="App">
      <div className="brand">
        <a className="logo" href="#/ask" aria-label="FilingProof, ask a question">
          <span className="full">Filing</span>
          <b>{folded ? 'F' : 'Proof'}</b>
        </a>
        <button
          className="icon-button"
          aria-label={folded ? 'Expand sidebar' : 'Collapse sidebar'}
          aria-expanded={!folded}
          onClick={() => setFolded(!folded)}
        >
          <Icon name="fold" />
        </button>
      </div>
      <button className="find" onClick={onSearch} aria-label="Search">
        <Icon name="search" />
        <span className="full">Search</span>
        <kbd className="full">{shortcut}</kbd>
      </button>
      <nav aria-label="Main">
        {SCREENS.map(([name, text]) => (
          <a
            key={name}
            href={`#/${name}`}
            aria-current={screen === name ? 'page' : undefined}
            title={text}
          >
            <Icon name={name} />
            <span className="full">{text}</span>
          </a>
        ))}
      </nav>
      <section className="recent full" aria-labelledby="recent">
        <h2 id="recent">Recent</h2>
        <ul>
          {running && (
            <li>
              <a href="#/working" aria-current={screen === 'working' ? 'page' : undefined}>
                {running.question.question} <span className="quiet">Working on it</span>
              </a>
            </li>
          )}
          {answers.map(({ id, answer }) => (
            <li key={id}>
              <a href={`#/answer/${id}`} aria-current={detail === id ? 'page' : undefined}>
                {answer.question}
                {isReport(answer) && <span className="quiet">Agent</span>}
              </a>
            </li>
          ))}
        </ul>
        {!answers.length && !running && <p>Your questions will appear here.</p>}
      </section>
      <a className="status" href="#/settings">
        <i className={models?.models.includes(settings.model) ? 'on' : undefined} />
        <span className="full">{modelStatus(models, settings.model)}</span>
      </a>
    </aside>
  )
}

function modelStatus(models: ReturnType<typeof useApp>['models'], model: string): string {
  if (!models) return 'Looking for the model'
  if (models.problem) return "Ollama isn't running"
  return models.models.includes(model) ? `${model} is ready` : `${model} isn't installed`
}
