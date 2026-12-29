import type { Read, Task } from '../logic/api'
import type { Row } from '../logic/progress'

/** A tool call as code: get_figure(ticker: "IBM", measure: "net income", fiscal_years: [2025]) */
export function Call({ task }: { task: Task }) {
  const given = Object.entries(task.arguments).filter(([, value]) => value !== null)
  const shown = given.map(([name, value]) => `${name}: ${written(value)}`)
  return (
    <code className="call">
      {task.tool}({shown.join(', ')})
    </code>
  )
}

function written(value: unknown): string {
  return Array.isArray(value) ? `[${value.map(written).join(', ')}]` : JSON.stringify(value)
}

/** The steps inside the call that is running now. */
export function StepsNow({ steps }: { steps: Row[] }) {
  return (
    <ul className="inside">
      {steps.map((row) => (
        <li key={row.step} className={row.state}>
          <i />
          <span>{row.name}</span> {row.note && <small>{row.note}</small>}
        </li>
      ))}
    </ul>
  )
}

/** The steps inside a finished call, and the text the model got back. */
export function Inside({ task }: { task: Task }) {
  return (
    <details className="happened">
      <summary>What happened inside</summary>
      {task.reads.map((read, i) => (
        <ul key={i} className="inside">
          {steps(read).map((step) => (
            <li key={step} className="done">
              <i />
              <span>{step}</span>
            </li>
          ))}
        </ul>
      ))}
      <p className="quiet">The model got this back:</p>
      <pre>{task.told}</pre>
    </details>
  )
}

function steps(read: Read): string[] {
  const best = `The model read the best ${read.read}`
  return [
    `Opened ${read.company}'s report for fiscal ${read.fiscal_year}`,
    `Searched it for "${read.question}"`,
    `${read.candidates} of ${read.passages} passages looked relevant`,
    read.status === 'not_found' ? `${best} and found no answer` : `${best} and quoted a line`,
    ...(read.checks ? [`${read.checks_passed} of ${read.checks} checks passed`] : []),
    ...(read.status === 'blocked' ? ['The answer failed a check, so it was not used'] : []),
  ]
}
