import type { AgentReport, Task } from '../logic/api'
import { LABELS, TESTED, differences } from '../logic/settings'
import { Call, Inside } from './ToolCall'

const TOOLS = [
  ['get_figure', 'reads one amount from a report, for one or more years'],
  ['ask_report', 'asks one report a question, for answers in words'],
  ['calculate', 'compares, ranks or adds up amounts that were already read'],
  ['answer', 'chooses which results to show you'],
]

/** Every tool call behind an answer, grouped by the decisions of the model. */
export function AgentSteps({ report }: { report: AgentReport }) {
  const changed = differences(report.settings, TESTED).map((name) => LABELS[name])
  const thinking = report.thinking.reduce((sum, seconds) => sum + seconds, 0)
  return (
    <div className="sheet">
      <h2>What the agent did</h2>
      <p>
        The model decides, a tool does the work, and the result goes back to the model. This repeats
        until it can answer.
      </p>
      {report.thinking.map((seconds, i) => {
        const tasks = report.tasks.filter((task) => task.turn === i + 1)
        return (
          tasks.length > 0 && <Decision key={i} number={i + 1} seconds={seconds} tasks={tasks} />
        )
      })}
      <h2>Time</h2>
      <p>
        {time(report.seconds)} in all. The model took {time(thinking)} of it to decide.
      </p>
      <h2>The tools</h2>
      <ul className="tools">
        {TOOLS.map(([name, does]) => (
          <li key={name}>
            <code>{name}</code> {does}
          </li>
        ))}
      </ul>
      <p>
        The model can't write an amount or do a sum. Code reads each amount from the quoted line,
        and does the calculation.
      </p>
      <h2>Settings</h2>
      <p>
        {changed.length
          ? `Not the same as in the tested setup: ${changed.join(', ')}.`
          : 'This answer was made with the tested setup.'}
      </p>
    </div>
  )
}

function Decision(props: { number: number; seconds: number; tasks: Task[] }) {
  const { number, seconds, tasks } = props
  const calls = `${tasks.length} tool call${tasks.length > 1 ? 's' : ''}`
  return (
    <section className="decision" aria-label={`Decision ${number}`}>
      <h3>Decision {number}</h3>
      <p className="quiet">
        The model made {calls} after {time(seconds)}
      </p>
      <ol className="steps">
        {tasks.map((task) => (
          <li key={task.id} className={task.found ? 'done' : 'problem'}>
            <i />
            <div>
              <strong>{task.title}</strong>
              <Call task={task} />
              <small>
                {task.ids.length > 0 && <b className="id">{task.ids.join(', ')}</b>} {result(task)}
              </small>
              {task.told && <Inside task={task} />}
            </div>
            <small>{time(task.seconds)}</small>
          </li>
        ))}
      </ol>
    </section>
  )
}

function result({ tool, found, problem }: Task): string | null {
  if (found) return found
  return tool === 'answer' ? `Sent back to the model: ${problem}` : problem
}

function time(seconds: number): string {
  return seconds < 0.1 ? 'under 0.1 s' : `${seconds.toFixed(1)} s`
}
