import { useEffect, useState } from 'react'
import {
  type Results,
  type Target,
  type TestRun,
  type TestSet,
  type TestedQuestion,
  getResults,
} from '../logic/api'
import { useApp } from '../logic/app'
import { Segmented } from '../parts/Controls'

const GRADES: Record<string, string> = {
  right: 'Right',
  wrong: 'Wrong',
  'right to refuse': 'Right to refuse',
  'refused, but there is an answer': 'Refused, but there is an answer',
  'answered, but there is none': 'Answered, but there is none',
  'needs a person': 'Not marked yet',
}
const MISTAKES = ['wrong', 'refused, but there is an answer', 'answered, but there is none']
const FILTERS = {
  all: () => true,
  mistakes: (question: TestedQuestion) => MISTAKES.includes(question.grade),
  refused: (question: TestedQuestion) => question.grade === 'right to refuse',
  waiting: (question: TestedQuestion) => question.grade === 'needs a person',
}
type Filter = keyof typeof FILTERS

export function ResultsScreen() {
  const [results, setResults] = useState<Results | null>(null)
  const [problem, setProblem] = useState<string | null>(null)
  const [name, setName] = useState('')
  useEffect(() => {
    getResults().then(setResults, (error: Error) => setProblem(error.message))
  }, [])

  if (problem) return <p className="page message">{problem}</p>
  if (!results) return <p className="page quiet">Loading the scores</p>
  const set = results.sets.find((one) => one.name === name) ?? results.sets[0]
  if (!set)
    return <p className="page message">There are no test results in the evals folder yet.</p>
  return (
    <div className="page enter">
      <h1>Test results</h1>
      <p className="lead">
        {set.plain
          ? 'The same questions, asked to FilingProof and to a plain prompt that has the same search and the same model, but no quote and no checks.'
          : 'Questions that need several figures, asked to the agent.'}
      </p>
      <Segmented
        label="Questions"
        value={set.name}
        options={results.sets.map((one) => [one.name, one.title])}
        onChange={setName}
      />
      <p className="note">{set.note}</p>
      <Scores set={set} targets={results.targets} />
      <Questions key={set.name} set={set} />
    </div>
  )
}

function Scores({ set, targets }: { set: TestSet; targets: Target[] }) {
  const shown = targets.filter((target) => share(set.filingproof, target) !== null)
  const waiting = set.filingproof.questions.filter(FILTERS.waiting).length
  return (
    <section>
      <div className="scroll">
        <table className="table scoreboard">
          <thead>
            <tr>
              <th>Measure</th>
              <th>Target</th>
              <th>FilingProof</th>
              {set.plain && <th>Plain prompt</th>}
            </tr>
          </thead>
          <tbody>
            {shown.map((target) => (
              <tr key={target.measure}>
                <th scope="row">{target.name}</th>
                <td>{target.shown}</td>
                <Score run={set.filingproof} target={target} />
                {set.plain && <Score run={set.plain} target={target} />}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {waiting > 0 && (
        <p className="quiet">
          FilingProof has {waiting} text {waiting === 1 ? 'answer' : 'answers'} that no person has
          marked yet. {waiting === 1 ? 'It is' : 'They are'} not in these scores.
        </p>
      )}
    </section>
  )
}

function Score({ run, target }: { run: TestRun; target: Target }) {
  const value = share(run, target)
  if (value === null) return <td>None</td>
  const score = run.scores[target.measure]!
  const missed = value < (target.at_least ?? 0) || value >= (target.under ?? Infinity)
  return (
    <td>
      <b>{typeof score === 'string' ? `${Math.round(value * 100)}%` : `${score} s`}</b>
      {typeof score === 'string' && <small>{score}</small>}
      {missed && <span className="missed">Missed</span>}
    </td>
  )
}

/** "41 of 45" as a number between 0 and 1, a time as it is, or null when nothing was measured. */
function share(run: TestRun, target: Target): number | null {
  const score = run.scores[target.measure]
  if (typeof score === 'number') return score
  const [part, whole] = (score ?? '0 of 0').split(' of ').map(Number)
  return whole ? part! / whole : null
}

function Questions({ set }: { set: TestSet }) {
  const [filter, setFilter] = useState<Filter>('all')
  const { ask } = useApp()
  const plain = new Map(set.plain?.questions.map((question) => [question.id, question]))
  const shown = set.filingproof.questions.filter(FILTERS[filter])
  return (
    <section>
      <h2>Every question</h2>
      <Segmented
        label="Questions to show"
        value={filter}
        options={[
          ['all', 'All'],
          ['mistakes', 'Mistakes'],
          ['refused', 'Right to refuse'],
          ['waiting', 'Not marked yet'],
        ]}
        onChange={setFilter}
      />
      <p className="quiet">
        {shown.length} of {set.filingproof.questions.length} questions. Choose one to ask it again
        now.
      </p>
      <div className="scroll">
        <table className="table every-question">
          <thead>
            <tr>
              <th>Question</th>
              <th>FilingProof</th>
              {set.plain && <th className="not-on-phone">Plain prompt</th>}
            </tr>
          </thead>
          <tbody>
            {shown.map((question) => (
              <tr key={question.id}>
                <td>
                  <button className="link" onClick={() => ask(question.question)}>
                    {question.question}
                  </button>
                </td>
                <Outcome question={question} />
                {set.plain && (
                  <Outcome question={plain.get(question.id)} className="not-on-phone" />
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}

function Outcome({ question, className }: { question?: TestedQuestion; className?: string }) {
  if (!question) return <td className={className}>Not asked</td>
  return (
    <td className={className}>
      <strong>{GRADES[question.grade] ?? question.grade}</strong>
      {question.sentence && <small>{question.sentence}</small>}
      {question.failed?.map((why) => (
        <small key={why}>{why}</small>
      ))}
    </td>
  )
}
