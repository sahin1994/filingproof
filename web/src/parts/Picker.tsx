import { type KeyboardEvent, useEffect, useRef, useState } from 'react'
import type { Path } from '../logic/api'
import { type Chosen, useApp } from '../logic/app'
import { Icon } from './Icons'

interface Option<T> {
  value: T
  text: string
  small?: string
}

interface PickerProps<T> {
  text: string
  options: Option<T>[]
  searchLabel?: string // shows a search box
  onPick: (value: T) => void
}

/** A button that opens a short list. */
export function Picker<T>({ text, options, searchLabel, onPick }: PickerProps<T>) {
  const [open, setOpen] = useState(false)
  const [search, setSearch] = useState('')
  const box = useRef<HTMLDivElement>(null)
  const button = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    if (!open) return
    box.current?.querySelector<HTMLElement>('.menu input, .menu button')?.focus()
    const outside = (event: Event) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', outside)
    return () => document.removeEventListener('pointerdown', outside)
  }, [open])

  const close = () => {
    setOpen(false)
    button.current?.focus()
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (!open) return
    if (event.key === 'Escape') close()
    if (event.key === 'Tab') setOpen(false)
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
    event.preventDefault()
    const items = [...box.current!.querySelectorAll<HTMLElement>('.menu input, .menu button')]
    const at = items.indexOf(document.activeElement as HTMLElement)
    const next = at + (event.key === 'ArrowDown' ? 1 : -1)
    items[(next + items.length) % items.length]?.focus()
  }
  const shown = options.filter((option) =>
    `${option.text} ${option.small ?? ''}`.toLowerCase().includes(search.toLowerCase()),
  )

  return (
    <div className="picker" ref={box} onKeyDown={onKeyDown}>
      <button
        type="button"
        className="chip"
        ref={button}
        aria-expanded={open}
        onClick={() => {
          setSearch('')
          setOpen(!open)
        }}
      >
        {text} <Icon name="down" />
      </button>
      {open && (
        <div className="menu">
          {searchLabel && (
            <input
              type="search"
              placeholder={searchLabel}
              aria-label={searchLabel}
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              onKeyDown={(event) => event.key === 'Enter' && event.preventDefault()}
            />
          )}
          <ul>
            {shown.map((option) => (
              <li key={option.text}>
                <button
                  type="button"
                  onClick={() => {
                    onPick(option.value)
                    close()
                  }}
                >
                  {option.text} {option.small && <small>{option.small}</small>}
                </button>
              </li>
            ))}
            {!shown.length && <li className="quiet">Nothing matches.</li>}
          </ul>
        </div>
      )}
    </div>
  )
}

/** Company and year, from the reports that are ready to search. */
export function ScopePickers({
  chosen,
  onChoose,
}: {
  chosen: Chosen
  onChoose: (c: Chosen) => void
}) {
  const ready = (useApp().reports ?? []).filter((report) => report.ready)
  const companies = new Map(ready.map((report) => [report.ticker, report.company]))
  const ofCompany = ready.filter((r) => !chosen.company || r.ticker === chosen.company)
  const years = [...new Set(ofCompany.map((r) => r.fiscal_year))].sort((a, b) => b - a)
  const name = chosen.company && (companies.get(chosen.company) ?? chosen.company)
  return (
    <>
      <Picker<string | null>
        text={name ?? 'Company from question'}
        searchLabel="Find a company"
        options={[
          { value: null, text: 'Company from question' },
          ...[...companies].map(([value, text]) => ({ value, text, small: value })),
        ]}
        onPick={(company) => onChoose({ ...chosen, company, year: null })}
      />
      <Picker<number | null>
        text={chosen.year ? `Fiscal ${chosen.year}` : 'Year from question'}
        options={[
          { value: null, text: 'Year from question' },
          ...years.map((year) => ({ value: year, text: `Fiscal ${year}` })),
        ]}
        onPick={(year) => onChoose({ ...chosen, year })}
      />
    </>
  )
}

const PATHS: Record<Path, { text: string; chip: string; small: string }> = {
  auto: { text: 'Choose for me', chip: 'Path chosen for me', small: 'By what is asked' },
  one: { text: 'One report', chip: 'One report', small: 'About 5 seconds' },
  agent: { text: 'Agent', chip: 'Agent', small: 'Uses several, about 20 s' },
}

/** One report, or the agent, which can use several. */
export function PathPicker({ path, onChoose }: { path: Path; onChoose: (path: Path) => void }) {
  return (
    <Picker<Path>
      text={PATHS[path].chip}
      options={(Object.keys(PATHS) as Path[]).map((value) => ({ value, ...PATHS[value] }))}
      onPick={onChoose}
    />
  )
}
