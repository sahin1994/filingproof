import { type KeyboardEvent, type ReactNode, useEffect, useRef, useState } from 'react'
import type { Answer, Check } from '../logic/api'
import { longDate, useApp } from '../logic/app'
import { digitsOf } from '../logic/filingText'
import { LABELS, TESTED, differences } from '../logic/settings'
import type { SavedAnswer } from '../logic/storage'
import { AskBox } from '../parts/AskBox'
import { FilingText } from '../parts/FilingText'
import { CheckIcon, Icon } from '../parts/Icons'
import { PassageMap } from '../parts/PassageMap'
import { ScopePickers } from '../parts/Picker'
import { SearchSettings } from '../parts/SearchSettings'

const TABS = ['Source', 'Passages', 'Steps'] as const
type Tab = (typeof TABS)[number]

export function AnswerScreen({ saved }: { saved: SavedAnswer }) {
  const { answer } = saved
  const [tab, setTab] = useState<Tab>('Source')
  const [shownAt, setShownAt] = useState(0) // goes up each time a number is clicked
  const evidence = useRef<HTMLElement>(null)

  // Bring the quoted line into view, and flash it when the user asked for it.
  useEffect(() => {
    if (tab !== 'Source') return
    const line = evidence.current?.querySelector('tr.quoted, mark')
    const box = evidence.current
    if (!line || !box) return
    if (shownAt) {
      line.scrollIntoView({ block: 'center' })
      line.classList.remove('flash')
      requestAnimationFrame(() => line.classList.add('flash'))
    } else if (box.scrollHeight > box.clientHeight) {
      const below = line.getBoundingClientRect().top - box.getBoundingClientRect().top
      if (below > box.clientHeight * 0.7) box.scrollTop = below - box.clientHeight / 2
    }
  }, [tab, shownAt])

  const showSource = () => {
    setTab('Source')
    setShownAt((times) => times + 1)
  }
  const onTabKey = (event: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!step) return
    const next = TABS[(TABS.indexOf(tab) + step + TABS.length) % TABS.length]!
    setTab(next)
    document.getElementById(`tab-${next}`)?.focus()
  }

  return (
    <div className="answer">
      <section className="left" aria-labelledby="question">
        <Said saved={saved} onShowSource={showSource} />
      </section>
      <aside className="right" aria-label="Evidence" ref={evidence}>
        <div className="tabs" role="tablist" aria-label="Evidence" onKeyDown={onTabKey}>
          {TABS.map((name) => (
            <button
              key={name}
              id={`tab-${name}`}
              role="tab"
              aria-controls="evidence"
              aria-selected={name === tab}
              tabIndex={name === tab ? 0 : -1}
              onClick={() => setTab(name)}
            >
              {name}
            </button>
          ))}
        </div>
        <div id="evidence" className="pane" role="tabpanel" aria-labelledby={`tab-${tab}`}>
          {tab === 'Source' && <Source answer={answer} />}
          {tab === 'Passages' && <Passages answer={answer} />}
          {tab === 'Steps' && <Steps answer={answer} />}
        </div>
      </aside>
    </div>
  )
}

/** The left side: the answer, its checks, and what can be done with it. */
function Said({ saved, onShowSource }: { saved: SavedAnswer; onShowSource: () => void }) {
  const { answer, id, mark } = saved
  const app = useApp()
  const scope = { company: answer.ticker, year: answer.fiscal_year }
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
          <ul className="checks">
            {answer.checks.map(inWords).map(({ name, status, title, detail }) => (
              <li key={name}>
                <CheckIcon status={status} />
                <span>
                  {title}
                  {detail && <small>{detail}</small>}
                </span>
              </li>
            ))}
          </ul>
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
      </div>
      <div className="row was-it-right" role="group" aria-label="Was this right?">
        <span className="quiet">Was this right?</span>
        {(['right', 'wrong'] as const).map((choice) => (
          <button
            key={choice}
            className="button"
            aria-pressed={mark === choice}
            onClick={() => app.mark(id, choice)}
          >
            {choice === 'right' ? 'Right' : 'Wrong'}
          </button>
        ))}
      </div>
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
              ask(answer.question, { company: answer.ticker, year: answer.fiscal_year })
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

const CHECK_NAMES: Record<Check['name'], Record<Check['status'], string>> = {
  quote: {
    pass: 'The quote is word for word in the filing',
    fail: 'The quote is not in the filing',
    nearby: 'The quote is not in the filing',
    unknown: 'The quote is not confirmed',
  },
  numbers: {
    pass: 'Every number is in the quote',
    fail: 'A number is not in the quote',
    nearby: 'A number is near the quote, not in it',
    unknown: 'The numbers are not confirmed',
  },
  unit: {
    pass: 'The unit is right',
    fail: 'The unit is wrong',
    nearby: 'The unit is not confirmed',
    unknown: 'The unit is not confirmed',
  },
  year: {
    pass: 'The year is right',
    fail: 'The year is wrong',
    nearby: 'The year is not confirmed',
    unknown: 'The year is not confirmed',
  },
}

/** A check as the screen says it. A tick only stands beside something that was checked. */
function inWords({ name, status, detail }: Check) {
  if (detail === 'No figures') {
    return name === 'unit'
      ? { name, status: 'unknown' as const, title: 'There is no unit to check', detail: '' }
      : {
          name,
          status: 'unknown' as const,
          title: 'There are no figures to check',
          detail: "Years and dates in the sentence aren't checked",
        }
  }
  // The filing names no year beside the figure, so all we know is which report it is from.
  if (detail.startsWith('From the fiscal')) return { name, status, title: detail, detail: '' }
  return { name, status, title: CHECK_NAMES[name][status], detail }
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
