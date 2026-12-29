import { useState } from 'react'
import type { AgentReport, Figure, Reading, Statement, Task } from '../logic/api'
import { NOTHING_CHOSEN, longDate, useApp } from '../logic/app'
import { LABELS, TESTED, differences } from '../logic/settings'
import type { SavedAnswer } from '../logic/storage'
import { AskBox } from '../parts/AskBox'
import { Checks } from '../parts/Checks'
import { Evidence } from '../parts/Evidence'
import { FiguresTable } from '../parts/FiguresTable'
import { FilingText } from '../parts/FilingText'
import { CheckIcon, Icon } from '../parts/Icons'
import { WasItRight } from '../parts/WasItRight'

const TABS = ['Source', 'Steps'] as const
type Tab = (typeof TABS)[number]
type Source = Figure | Statement

/** An answer from several reports. Each number in a black square leads to one filing. */
export function AgentAnswerScreen({ report, saved }: { report: AgentReport; saved: SavedAnswer }) {
  const sources: Source[] = [...report.figures, ...report.statements]
  const [tab, setTab] = useState<Tab>('Source')
  const [shown, setShown] = useState({ id: sources[0]?.id, times: 0 })
  const show = (id: string) => {
    setTab('Source')
    setShown((before) => ({ id, times: before.times + 1 }))
  }
  const source = sources.find(({ id }) => id === shown.id)
  return (
    <div className="answer">
      <section className="left" aria-labelledby="question">
        <Said report={report} saved={saved} sources={sources} shown={shown.id} onShow={show} />
      </section>
      <Evidence tabs={TABS} tab={tab} onTab={setTab} shownAt={shown.times}>
        {tab === 'Steps' && <Steps report={report} />}
        {tab === 'Source' && !source && <p>There is no source to show.</p>}
        {tab === 'Source' && source && (
          <>
            {sources.length > 1 && (
              <div className="row sources" role="group" aria-label="Sources">
                {sources.map((one, i) => (
                  <button
                    key={one.id}
                    className="button"
                    aria-pressed={one === source}
                    onClick={() => show(one.id)}
                  >
                    {i + 1}. {one.company} {one.year}
                  </button>
                ))}
              </div>
            )}
            <Proof
              source={source}
              reading={report.readings.find(({ id }) => id === source.reading)!}
            />
          </>
        )}
      </Evidence>
    </div>
  )
}

interface SaidProps {
  report: AgentReport
  saved: SavedAnswer
  sources: Source[]
  shown: string | undefined
  onShow: (id: string) => void
}

function Said({ report, saved, sources, shown, onShow }: SaidProps) {
  const app = useApp()
  const { lines, notes, figures, results, status } = report
  const tickers = new Set(figures.map((figure) => figure.ticker))
  // The company may have been picked by hand, and not be named in the question.
  const company = tickers.size === 1 ? [...tickers][0]! : null
  const askAgain = () => app.ask(report.question, { ...NOTHING_CHOSEN, company, path: 'agent' })
  const copy = () =>
    navigator.clipboard.writeText(withSources(report, sources)).then(
      () => app.toast('Copied with its sources'),
      () => app.toast('Your browser blocked copying'),
    )
  const formulas = results.filter((result) => result.formula)
  const told = new Set(lines.map((line) => line.result))
  return (
    <>
      <p className="row quiet">
        <span className="tag plain">Agent</span> {summary(report)}
      </p>
      <h1 id="question">{report.question}</h1>
      {status === 'not_found' && (
        <p className="sentence">
          <strong>No answer was found.</strong>
        </p>
      )}
      {status === 'partial' && (
        <div className="message" role="note">
          <strong>Something is missing</strong>
          {notes.map((note) => (
            <p key={note}>{note}</p>
          ))}
        </div>
      )}
      {lines.map((line, i) => (
        <div key={line.text} className={i || line.about ? 'said' : 'said first'}>
          {line.about && <strong>{line.about}</strong>}
          <p className="sentence">
            {pieces(
              line.text,
              figures.filter(({ id }) => line.cites.includes(id)),
            ).map(({ text, figure }, n) =>
              figure ? (
                <button
                  key={n}
                  className="number"
                  title="Show this number in the source"
                  onClick={() => onShow(figure.id)}
                >
                  {text}
                </button>
              ) : (
                text
              ),
            )}{' '}
            {sources.map(
              (source, n) =>
                line.cites.includes(source.id) && (
                  <button
                    key={source.id}
                    className="cite"
                    aria-label={`Show source ${n + 1}, ${source.company} fiscal ${source.year}`}
                    onClick={() => onShow(source.id)}
                  >
                    {n + 1}
                  </button>
                ),
            )}
          </p>
          {line.doubt && !line.cites.some((id) => id.startsWith('F')) && (
            <p className="quiet">Not confirmed: {line.doubt}</p>
          )}
        </div>
      ))}
      {figures.length > 0 && (
        <>
          <h2>Figures</h2>
          <FiguresTable figures={figures} shown={shown} onShow={onShow} />
        </>
      )}
      {formulas.length > 0 && (
        <>
          <h2>Calculations</h2>
          <ul className="formulas">
            {formulas.map((result) => (
              <li key={result.id}>
                {!told.has(result.id) && <span>{result.sentence}</span>}
                <output>{result.formula}</output>
              </li>
            ))}
          </ul>
        </>
      )}
      {status !== 'partial' && notes.length > 0 && (
        <>
          <h2>Notes</h2>
          <ul className="notes">
            {notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </>
      )}
      {lines.length > 0 && (
        <>
          <h2>Checks</h2>
          <HowChecked report={report} />
        </>
      )}
      <div className="row">
        {lines.length > 0 && (
          <button className="button" onClick={copy}>
            <Icon name="copy" /> Copy with sources
          </button>
        )}
        <button className="button" onClick={askAgain}>
          Ask again
        </button>
      </div>
      <WasItRight saved={saved} />
      <h2 className="ask-another">Ask another</h2>
      <AskBox />
    </>
  )
}

function HowChecked({ report }: { report: AgentReport }) {
  const { figures, results, statements } = report
  const unsure = unconfirmed(figures, 'figure')
  const unsureStatements = unconfirmed(statements, 'statement')
  return (
    <ul className="checks">
      {figures.length > 0 && (
        <li>
          <CheckIcon status={unsure ? 'unknown' : 'pass'} />
          <span>
            {unsure ?? 'Every figure is read from a quote in its filing'}
            <small>
              {unsure
                ? 'The reason is beside each one'
                : 'The quote, the unit and the year were each checked'}
            </small>
          </span>
        </li>
      )}
      {results.length > 0 && (
        <li>
          <CheckIcon status="pass" />
          <span>
            Code did the calculation and wrote the sentence
            <small>The model only chose what to look up and what to calculate</small>
          </span>
        </li>
      )}
      {statements.length > 0 && (
        <li>
          <CheckIcon status={unsureStatements ? 'unknown' : 'pass'} />
          <span>
            {unsureStatements ?? 'Every statement has a quote from its filing'}
            <small>The words are the model's, so read them beside the quote</small>
          </span>
        </li>
      )}
    </ul>
  )
}

/** The passage of the filing behind one figure or statement. */
function Proof({ source, reading }: { source: Source; reading: Reading }) {
  const figures = 'cell' in source ? [source.cell] : []
  return (
    <>
      <article className="sheet" aria-label="Source passage">
        <header>
          <strong>
            {reading.company} annual report, fiscal {reading.fiscal_year}
          </strong>
          <span className="quiet">
            {reading.section}. Year ended {longDate(reading.period_end)}
          </span>
        </header>
        <FilingText text={reading.text} highlight={reading.highlight} figures={figures} />
      </article>
      <p>
        <a className="button" href={reading.url} target="_blank" rel="noreferrer">
          <Icon name="open" /> Open the filing on sec.gov
        </a>
      </p>
      <h2>Checks on this source</h2>
      <p className="quiet">The agent asked this report: {reading.question}</p>
      <Checks checks={reading.checks} />
    </>
  )
}

function Steps({ report }: { report: AgentReport }) {
  const changed = differences(report.settings, TESTED).map((name) => LABELS[name])
  return (
    <div className="sheet">
      <h2>What the agent did</h2>
      <ol className="steps">
        {report.tasks.map((task) => (
          <li key={task.id} className={task.found ? 'done' : 'problem'}>
            <i />
            <span>
              <strong>{task.title}</strong>
              <small>{task.found ?? task.problem}</small>
            </span>
            <small>{seconds(task)}</small>
          </li>
        ))}
      </ol>
      <h2>Time</h2>
      <p>{report.seconds.toFixed(1)} s in all. The model used the rest of it to plan.</p>
      <h2>Settings</h2>
      <p>
        {changed.length
          ? `Not the same as in the tested setup: ${changed.join(', ')}.`
          : 'This answer was made with the tested setup.'}
      </p>
      <h2>What the model may do</h2>
      <p>
        It chooses what to look up, which calculation to use and which results to show. It can't
        write an amount or do a sum. Code reads each amount from the quoted line.
      </p>
    </div>
  )
}

function summary({ readings, seconds }: AgentReport): string {
  const reports = new Set(readings.map((r) => `${r.company} ${r.fiscal_year}`)).size
  const time = `${Math.round(seconds)} seconds`
  return reports ? `Used ${count(reports, 'report')} in ${time}` : `Looked for ${time}`
}

/** "1 of 2 figures isn't confirmed", or null when all of them are. */
function unconfirmed(sources: Source[], name: string): string | null {
  const unsure = sources.filter((source) => source.doubt).length
  if (!unsure) return null
  return `${unsure} of ${count(sources.length, name)} ${unsure > 1 ? "aren't" : "isn't"} confirmed`
}

function count(number: number, name: string): string {
  return `${number} ${name}${number === 1 ? '' : 's'}`
}

function seconds(task: Task): string {
  return task.seconds < 0.1 ? 'under 0.1 s' : `${task.seconds.toFixed(1)} s`
}

/** Cuts a sentence up so that each amount from a filing can be clicked.
 *
 * The last mention counts: in "rose by $50 million, from $50 million", the first is a sum.
 */
function pieces(text: string, figures: Figure[]): { text: string; figure?: Figure }[] {
  const found = figures
    .map((figure) => ({ figure, at: text.lastIndexOf(figure.shown) }))
    .filter(({ at }) => at >= 0)
    .sort((a, b) => a.at - b.at)
  const cut: { text: string; figure?: Figure }[] = []
  let end = 0
  for (const { figure, at } of found) {
    if (at < end) continue
    cut.push({ text: text.slice(end, at) }, { text: figure.shown, figure })
    end = at + figure.shown.length
  }
  return [...cut, { text: text.slice(end) }]
}

function withSources(report: AgentReport, sources: Source[]): string {
  const lines = report.lines.map((line) => (line.about ? `${line.about}: ${line.text}` : line.text))
  const from = sources.map((source, i) => {
    const what = 'shown' in source ? `, ${source.measure}: ${source.shown}` : ''
    const reading = report.readings.find(({ id }) => id === source.reading)
    const doubt = source.doubt ? ` (not confirmed: ${source.doubt})` : ''
    return `${i + 1}. ${source.company}, fiscal ${source.year}${what}${doubt}\n   ${reading?.url ?? ''}`
  })
  return [...lines, ...report.notes.map((note) => `Note: ${note}`), '\nSources', ...from].join('\n')
}
