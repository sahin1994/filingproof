import { useEffect, useState } from 'react'
import { type Effect, getEffect } from '../logic/api'
import { useApp } from '../logic/app'
import { TESTED, differences, searchQuery } from '../logic/settings'
import { Segmented, Setting, Switch } from '../parts/Controls'
import { SearchSettings } from '../parts/SearchSettings'

export function SettingsScreen() {
  const { settings, change, models, toast } = useApp()
  const changed = differences(settings, TESTED).length
  const names = [...new Set([...(models?.models ?? []), settings.model])]
  return (
    <div className="page enter">
      <h1>Settings</h1>
      <p className="quiet">
        Saved in this browser.{' '}
        {changed
          ? `${changed} ${changed > 1 ? 'settings differ' : 'setting differs'} from the tested setup.`
          : 'You are using the tested setup.'}
      </p>
      <div className="settings">
        <div>
          <section>
            <h2>Search</h2>
            <Setting
              name="Only search the chosen report"
              about="Always on. It stops figures from another company or year getting in."
            >
              <Switch label="Only search the chosen report" on />
            </Setting>
            <SearchSettings />
          </section>
          <section>
            <h2>Answers</h2>
            <Setting
              name="Model"
              about={
                models?.problem ??
                'The models Ollama has on this computer. The tests were done with ornith:9b.'
              }
            >
              <Segmented
                label="Model"
                value={settings.model}
                options={names.map((name) => [name, name])}
                onChange={(model) => change({ model })}
              />
            </Setting>
            <Setting
              name="Require an exact quote"
              about="Always on. An answer without a word-for-word quote is never shown."
            >
              <Switch label="Require an exact quote" on />
            </Setting>
            <Setting
              name="Extra tries after a failed check"
              about="The model is told what was wrong and writes the answer again."
            >
              <Segmented
                label="Extra tries after a failed check"
                value={settings.extra_tries}
                options={[
                  [0, 'None'],
                  [1, '1'],
                  [2, '2'],
                ]}
                onChange={(extra_tries) => change({ extra_tries })}
              />
            </Setting>
            <Setting
              name="If a number is only near the quote"
              about="It is in the same passage, but outside the quote."
            >
              <Segmented
                label="If a number is only near the quote"
                value={settings.show_nearby}
                options={[
                  [true, 'Show and mark it'],
                  [false, 'Hide the answer'],
                ]}
                onChange={(show_nearby) => change({ show_nearby })}
              />
            </Setting>
          </section>
          <section>
            <h2>Display</h2>
            <Setting name="Theme">
              <Segmented
                label="Theme"
                value={settings.theme}
                options={[
                  ['system', 'System'],
                  ['light', 'Light'],
                  ['dark', 'Dark'],
                ]}
                onChange={(theme) => change({ theme })}
              />
            </Setting>
            <Setting name="Text size">
              <Segmented
                label="Text size"
                value={settings.size}
                options={[
                  ['small', 'Small'],
                  ['medium', 'Medium'],
                  ['large', 'Large'],
                ]}
                onChange={(size) => change({ size })}
              />
            </Setting>
            <Setting name="Animations">
              <Switch
                label="Animations"
                on={settings.animations}
                onChange={(animations) => change({ animations })}
              />
            </Setting>
            <Setting
              name="Show search scores"
              about="Adds each passage's rank and score in the Passages tab."
            >
              <Switch
                label="Show search scores"
                on={settings.scores}
                onChange={(scores) => change({ scores })}
              />
            </Setting>
          </section>
          <button
            className="button"
            disabled={!changed}
            onClick={() => {
              change(TESTED)
              toast('Using the tested setup')
            }}
          >
            Use the tested setup
          </button>
        </div>
        <EffectOnTests />
      </div>
    </div>
  )
}

/** How many test questions still find their passage. The server works it out from saved scores. */
function EffectOnTests() {
  const { settings } = useApp()
  const [tested, setTested] = useState<Effect | null>(null)
  const [effect, setEffect] = useState<Effect | null>(null)
  const query = searchQuery(settings)
  useEffect(() => {
    getEffect(TESTED).then(setTested, () => {})
  }, [])
  useEffect(() => {
    let current = true
    getEffect(settings).then(
      (next) => current && setEffect(next),
      () => {},
    )
    return () => {
      current = false
    }
  }, [query])

  if (!effect?.questions.length || !tested) return null
  const count = (one: Effect) => one.questions.filter((question) => question.found).length
  const total = effect.questions.length
  const same = query === searchQuery(TESTED)
  return (
    <aside className="effect" aria-label="Effect of the search settings">
      <h2>Effect on the test questions</h2>
      <p className="big" role="status">
        {count(effect)} <small>of {total}</small>
      </p>
      <p>
        expected passages are among the {settings.passages_read} the model reads.{' '}
        {same ? 'This is the tested setup.' : `The tested setup finds ${count(tested)}.`}
      </p>
      <ul className="squares">
        {effect.questions.map((question) => (
          <li key={question.id}>
            <span
              className={question.found ? 'found' : undefined}
              title={question.question}
              role="img"
              aria-label={`${question.found ? 'Found' : 'Missed'}: ${question.question}`}
            >
              {question.id}
            </span>
          </li>
        ))}
      </ul>
      <p className="quiet">
        These are the {total} development questions that have an answer. With so few, a difference
        of one or two can be chance.
      </p>
    </aside>
  )
}
