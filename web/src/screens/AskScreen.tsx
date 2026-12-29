import { useState } from 'react'
import { examplesFor } from '../examples'
import { NOTHING_CHOSEN, useApp } from '../logic/app'
import { AskBox } from '../parts/AskBox'
import { Segmented } from '../parts/Controls'

export function AskScreen() {
  const { ask, notice, reports, reportsProblem } = useApp()
  const [chosenGroup, setGroup] = useState('')
  const examples = examplesFor(reports ?? [])
  const groups = Object.keys(examples)
  const group = groups.includes(chosenGroup) ? chosenGroup : groups[0]
  const nothingReady = reports !== null && !reports.some((report) => report.ready)
  return (
    <div className="ask-screen enter">
      <h1>Ask about a company. See the exact line that proves it.</h1>
      <p className="lead">
        Ask one report, or compare companies and years. Every figure is checked against the
        company's own annual report.
      </p>
      <AskBox key={notice?.question.question} start={notice?.question.question} />
      {notice && notice.kind !== 'stopped' && (
        <div className="message" role="alert">
          <p>{notice.message}</p>
          {notice.kind === 'error' && (
            <button
              className="button"
              onClick={() => ask(notice.question.question, notice.question)}
            >
              Try again
            </button>
          )}
          {notice.kind === 'many_companies' && (
            <>
              <p>
                To ask what one company's report says about the other, choose that company above. To
                compare them, use the agent.
              </p>
              <button
                className="button"
                onClick={() => ask(notice.question.question, { ...NOTHING_CHOSEN, path: 'agent' })}
              >
                Let the agent try
              </button>
            </>
          )}
        </div>
      )}
      {reportsProblem && !notice && (
        <p className="message" role="alert">
          {reportsProblem}
        </p>
      )}
      {nothingReady && (
        <p className="message">
          No reports are ready to search yet. Add some in the terminal with{' '}
          <code>uv run filingproof index AAPL WMT</code>
        </p>
      )}
      {group && (
        <div className="examples">
          <Segmented
            label="Example questions"
            value={group}
            options={groups.map((name) => [name, name])}
            onChange={setGroup}
          />
          <ul className="questions">
            {examples[group]!.map((question) => (
              <li key={question}>
                <button onClick={() => ask(question)}>{question}</button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  )
}
