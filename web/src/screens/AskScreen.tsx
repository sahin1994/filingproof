import { useState } from 'react'
import { EXAMPLES } from '../examples'
import { useApp } from '../logic/app'
import { AskBox } from '../parts/AskBox'
import { Segmented } from '../parts/Controls'

const GROUPS = Object.keys(EXAMPLES)

export function AskScreen() {
  const { ask, notice, reports, reportsProblem } = useApp()
  const [group, setGroup] = useState(GROUPS[0]!)
  const nothingReady = reports !== null && !reports.some((report) => report.ready)
  return (
    <div className="ask-screen enter">
      <h1>Ask about a company. See the exact line that proves it.</h1>
      <p className="lead">Every answer is checked against the company's own annual report.</p>
      <AskBox key={notice?.question.question} start={notice?.question.question} />
      {notice && notice.kind !== 'stopped' && (
        <div className="message" role="alert">
          <p>{notice.message}</p>
          {notice.kind === 'error' && (
            <button className="button" onClick={() => ask(notice.question.question)}>
              Try again
            </button>
          )}
          {notice.kind === 'many_companies' && (
            <p>To ask what one company's report says about the other, choose that company above.</p>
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
      <div className="examples">
        <Segmented
          label="Example questions"
          value={group}
          options={GROUPS.map((name) => [name, name])}
          onChange={setGroup}
        />
        <ul className="questions">
          {EXAMPLES[group]!.map((question) => (
            <li key={question}>
              <button onClick={() => ask(question, { company: null, year: null })}>
                {question}
              </button>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}
