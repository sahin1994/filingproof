import { type ReactNode, useState } from 'react'
import type { Answer } from '../logic/api'
import { longDate, useApp } from '../logic/app'
import { digitsOf } from '../logic/filingText'
import { LABELS, TESTED, differences } from '../logic/settings'
import type { SavedAnswer } from '../logic/storage'
import { AskBox } from '../parts/AskBox'
import { Checks, inWords } from '../parts/Checks'
import { Evidence } from '../parts/Evidence'
import { FilingText } from '../parts/FilingText'
import { Icon } from '../parts/Icons'
import { PassageMap } from '../parts/PassageMap'
import { ScopePickers } from '../parts/Picker'
import { SearchSettings } from '../parts/SearchSettings'
import { WasItRight } from '../parts/WasItRight'

const TABS = ['Source', 'Passages', 'Steps'] as const
type Tab = (typeof TABS)[number]

export function AnswerScreen({ answer, saved }: { answer: Answer; saved: SavedAnswer }) {
  const [tab, setTab] = useState<Tab>('Source')
  const [shownAt, setShownAt] = useState(0) // goes up each time a number is clicked
  const showSource = () => {
    setTab('Source')
    setShownAt((times) => times + 1)
  }
  return (
    <div className="answer">
      <section className="left" aria-labelledby="question">
        <Said answer={answer} saved={saved} onShowSource={showSource} />
      </section>
      <Evidence tabs={TABS} tab={tab} onTab={setTab} shownAt={shownAt}>
        {tab === 'Source' && <Source answer={answer} />}
        {tab === 'Passages' && <Passages answer={answer} />}
        {tab === 'Steps' && <Steps answer={answer} />}
      </Evidence>
    </div>
  )
}

interface SaidProps {
  answer: Answer
  saved: SavedAnswer
  onShowSource: () => void
}

/** The left side: the answer, its checks, and what can be done with it. */
function Said({ answer, saved, onShowSource }: SaidProps) {
  const app = useApp()
  const scope = { company: answer.ticker, year: answer.fiscal_year, path: 'one' as const }
  const askAgain = () => app.ask(answer.question, scope)
  const copy = () =>
    navigator.clipboard.writeText(withSource(answer)).then(
      () => app.toast('Copied with its source'),
      () => app.toast('Your browser blocked copying'),
    )
  return (
    <>
      <div className="row">
        <span className="quiet">Looking in</span>
        <ScopePickers chosen={scope} onChoose={(chosen) => app.ask(answer.question, chosen)} />
      </div>
      <h1 id="question">{answer.question}</h1>
      {answer.sentence === null ? (
        <NoAnswer answer={answer} />
      ) : (
        <>
          <Sentence answer={answer} onShowSource={onShowSource} />
          {answer.status === 'corrected' && <Corrected answer={answer} />}
          <h2>Checks</h2>
          <Checks checks={answer.checks} />
        </>
      )}
      <div className="row">
        {answer.sentence && (
          <button className="button" onClick={copy}>
            <Icon name="copy" /> Copy with source
          </button>
        )}
        <button className="button" onClick={askAgain}>
          Ask again
        </button>
        {!answer.sentence && (
          <button
            className="button"
            onClick={() => app.ask(answer.question, { ...scope, path: 'agent' })}
          >
            Let the agent try
          </button>
        )}
      </div>
      <WasItRight saved={saved} />
      <h2 className="ask-another">Ask another</h2>
      <AskBox />
    </>
  )
}

function Sentence({ answer, onShowSource }: { answer: Answer; onShowSource: () => void }) {
  const sentence = answer.sentence!
  const near = numbersOutsideQuote(answer)
  const [only] = answer.figures.length === 1 && !near.length ? answer.figures : []
  const figure = only && sentence.slice(...only)
  const nothingElse = figure === sentence.trim().replace(/\.$/, '')
  const cite = (
    <button className="cite" onClick={onShowSource} aria-label="Show the source">
      1
    </button>
  )
  return (
    <>
      {figure && (
        <p className="big-figure">
          <span>{figure}</span>
          {nothingElse && cite}
        </p>
      )}
      {!nothingElse && (
        <p className="sentence">
          {pieces(sentence, answer.figures).map((piece, i) =>
            piece.isFigure ? (
              <button
                key={i}
                className={near.includes(digitsIn(piece.text)[0] ?? '') ? 'number near' : 'number'}
                title="Show this number in the source"
                onClick={onShowSource}
              >
                {piece.text}
              </button>
            ) : (
              piece.text
            ),
          )}
          {cite}
        </p>
      )}
    </>
  )
}

function Corrected({ answer }: { answer: Answer }) {
  const { first_try, sentence } = answer
  return (
    <div className="failed">
      <b>Corrected before you saw it</b>
      {first_try === null && (
        <p>The first reply had no quote that could be checked, so it was written again.</p>
      )}
      {first_try !== null && first_try === sentence && (
        <p>The first try had the same words, but its quote failed a check.</p>
      )}
      {first_try !== null && first_try !== sentence && (
        <p>
          The first try failed a check. It said: <s>{first_try}</s>
        </p>
      )}
    </div>
  )
}

function NoAnswer({ answer }: { answer: Answer }) {
  if (answer.status === 'not_found') {
    return (
      <>
        <p className="sentence">
          <strong>The filing doesn't say.</strong> None of the {answer.read.length} closest passages
          answers this question.
        </p>
        <p>The closest passage is shown here, so you can check for yourself.</p>
      </>
    )
  }
  if (!answer.checks.length) {
    return (
      <p className="sentence">
        <strong>No answer is shown.</strong> The model's reply had no quote that could be checked.
      </p>
    )
  }
  const failed = answer.checks.filter((check) => check.status !== 'pass').map(inWords)
  return (
    <>
      <p className="sentence">
        <strong>No answer is shown.</strong> The model wrote one, but it failed a check.
      </p>
      <div className="failed">
        {failed.map(({ name, title, detail }) => (
          <p key={name}>
            <b>{title}</b>
            <br />
            <span>{detail}</span>
          </p>
        ))}
      </div>
    </>
  )
}

function Source({ answer }: { answer: Answer }) {
  const passage = answer.read.find((p) => p.position === answer.source)
  if (!passage) return <p>There was no passage to show.</p>
  const figures = answer.figures.map((place) => answer.sentence!.slice(...place))
  const near = numbersOutsideQuote(answer)
  return (
    <>
      <article className="sheet" aria-label="Source passage">
        <header>
          <strong>
            {answer.sentence ? 'Source' : 'Closest passage'}: {answer.company} annual report, fiscal{' '}
            {answer.fiscal_year}
          </strong>
          <span className="quiet">
            {passage.section}. Year ended {longDate(answer.period_end)}
          </span>
        </header>
        <FilingText
          text={passage.text}
          highlight={answer.highlight}
          figures={figures}
          near={near}
        />
      </article>
      <p>
        <a className="button" href={answer.url} target="_blank" rel="noreferrer">
          <Icon name="open" /> Open the filing on sec.gov
        </a>
      </p>
    </>
  )
}

function Passages({ answer }: { answer: Answer }) {
  const { settings, ask } = useApp()
  const changed = differences(settings, answer.settings).length > 0
  return (
    <>
      <details className="adjust">
        <summary>Adjust the search</summary>
        <SearchSettings />
        <p className="row">
          <button
            className="button"
            disabled={!changed}
            onClick={() =>
              ask(answer.question, {
                company: answer.ticker,
                year: answer.fiscal_year,
                path: 'one',
              })
            }
          >
            Ask again with these settings
          </button>
        </p>
      </details>
      <p className="quiet">The {answer.read.length} passages the model read, best first.</p>
      <ol className="passages">
        {answer.read.map((passage, i) => (
          <li key={passage.position}>
            <details>
              <summary>
                <span className="place">{i + 1}</span>
                <span>
                  <strong>{passage.section}</strong>
                  <span className="preview">{passage.text.slice(0, 160)}</span>
                  {settings.scores && (
                    <span className="scores">
                      Meaning {passage.meaning_rank ?? 'not found'}, keyword{' '}
                      {passage.keyword_rank ?? 'not found'}, ranking score{' '}
                      {passage.score.toFixed(1)}
                    </span>
                  )}
                </span>
                {answer.sentence && passage.position === answer.source && (
                  <span className="tag">Source</span>
                )}
              </summary>
              <FilingText text={passage.text} />
            </details>
          </li>
        ))}
      </ol>
    </>
  )
}

function Steps({ answer }: { answer: Answer }) {
  const { seconds, settings } = answer
  const times: [string, number | undefined][] = [
    [SEARCHES[settings.search_by], seconds.search],
    [
      settings.rerank
        ? `Rank ${answer.candidates.length} passages`
        : `Keep the first ${answer.read.length} passages found`,
      seconds.rank,
    ],
    [`Write the answer with ${settings.model}`, seconds.write],
    ['Check it against the filing', seconds.check],
  ]
  const changed = differences(settings, TESTED).map((name) => LABELS[name])
  return (
    <div className="sheet">
      <h2>
        {answer.company}, fiscal {answer.fiscal_year}: {answer.passages} passages
      </h2>
      <p className="quiet">Each square is one passage of the report, in order.</p>
      <PassageMap
        total={answer.passages}
        candidates={answer.candidates}
        read={answer.read.map((passage) => passage.position)}
        source={answer.sentence ? answer.source : null}
      />
      <h2>Time</h2>
      <dl className="times">
        {times.map(([name, time]) => (
          <div key={name}>
            <dt>{name}</dt>
            <dd>{!time || time < 0.1 ? 'under 0.1 s' : `${time.toFixed(1)} s`}</dd>
          </div>
        ))}
      </dl>
      <h2>Settings</h2>
      <p>
        {changed.length
          ? `Not the same as in the tested setup: ${changed.join(', ')}.`
          : 'This answer was made with the tested setup.'}
      </p>
      <h2>What the model was told</h2>
      <p>
        Use only the numbered passages. Answer in one sentence, name the passage, and copy the
        shortest quote that proves it. If the passages don't have the answer, say so.
      </p>
    </div>
  )
}

const SEARCHES = {
  both: 'Search by meaning and keyword',
  meaning: 'Search by meaning',
  keyword: 'Search by keyword',
}

/** The numbers of a "nearby" answer that are in the passage but not in the quote. */
function numbersOutsideQuote(answer: Answer): string[] {
  if (answer.status !== 'nearby') return []
  const quoted = digitsIn(answer.quote ?? '')
  const said = answer.figures.flatMap((place) => digitsIn(answer.sentence!.slice(...place)))
  return said.filter((number) => !quoted.includes(number))
}

function digitsIn(text: string): string[] {
  return (text.match(/\d[\d,]*(?:\.\d+)?/g) ?? []).map((number) => number.replace(/,$/, ''))
}

function pieces(sentence: string, figures: Answer['figures']) {
  const found: { text: string; isFigure: boolean }[] = []
  let at = 0
  for (const [start, end] of figures) {
    found.push({ text: sentence.slice(at, start), isFigure: false })
    found.push({
      text: sentence.slice(start, end),
      isFigure: digitsOf(sentence.slice(start, end)) !== '',
    })
    at = end
  }
  found.push({ text: sentence.slice(at) + ' ', isFigure: false })
  return found as { text: ReactNode & string; isFigure: boolean }[]
}

function withSource(answer: Answer): string {
  const section = answer.read.find((p) => p.position === answer.source)?.section
  return [
    answer.sentence,
    `\nQuote: "${answer.quote?.replace(/\s+/g, ' ')}"`,
    `Source: ${answer.company} annual report, fiscal ${answer.fiscal_year}, ${section}`,
    answer.url,
  ].join('\n')
}
