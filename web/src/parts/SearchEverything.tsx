import { type KeyboardEvent, useEffect, useRef, useState } from 'react'
import { examplesFor } from '../examples'
import { go, useApp } from '../logic/app'
import { SCREENS } from './Sidebar'

interface Found {
  text: string
  small: string
  open: () => void
}

/** Cmd+K or Ctrl+K: screens, companies, earlier answers and questions in one box. */
export function SearchEverything({ onClose }: { onClose: () => void }) {
  const { ask, reports, answers } = useApp()
  const [text, setText] = useState('')
  const [at, setAt] = useState(0)
  const dialog = useRef<HTMLDialogElement>(null)
  useEffect(() => dialog.current?.showModal(), [])

  const words = text.toLowerCase().split(/\s+/).filter(Boolean)
  const matches = (found: Found) =>
    words.every((word) => `${found.text} ${found.small}`.toLowerCase().includes(word))
  const companies = new Map((reports ?? []).map((r) => [r.ticker, r.company]))
  const everything: Found[] = [
    ...SCREENS.map(([name, title]) => ({
      text: title,
      small: 'Screen',
      open: () => go(`/${name}`),
    })),
    ...answers.map(({ id, answer }) => ({
      text: answer.question,
      small: 'Answered',
      open: () => go(`/answer/${id}`),
    })),
    ...[...companies].map(([ticker, company]) => ({
      text: company,
      small: ticker,
      open: () => go(`/filings/${ticker}`),
    })),
    ...Object.values(examplesFor(reports ?? []))
      .flat()
      .map((question) => ({ text: question, small: 'Example', open: () => ask(question) })),
  ]
  const found = everything.filter(matches).slice(0, 12)
  if (words.length > 1)
    found.push({ text: text.trim(), small: 'Ask this', open: () => ask(text.trim()) })
  const chosen = Math.min(at, found.length - 1)

  const open = (one?: Found) => {
    if (!one) return
    dialog.current?.close()
    one.open()
  }
  const onKeyDown = (event: KeyboardEvent) => {
    if (event.key === 'Enter') {
      event.preventDefault()
      open(found[chosen])
    }
    if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return
    event.preventDefault()
    const next = chosen + (event.key === 'ArrowDown' ? 1 : -1)
    const index = (next + found.length) % found.length
    setAt(index)
    document.getElementById(`found-${index}`)?.scrollIntoView({ block: 'nearest' })
  }

  return (
    <dialog
      ref={dialog}
      className="search-everything"
      aria-label="Search questions, companies and screens"
      onClose={onClose}
      onClick={(event) => event.target === dialog.current && dialog.current.close()}
    >
      <input
        role="combobox"
        aria-label="Search"
        aria-expanded="true"
        aria-controls="found"
        aria-activedescendant={found.length ? `found-${chosen}` : undefined}
        placeholder="Search, or type a question"
        autoComplete="off"
        autoFocus
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          setAt(0)
        }}
        onKeyDown={onKeyDown}
      />
      <ul id="found" role="listbox" aria-label="Results">
        {found.map((one, i) => (
          <li
            key={`${one.small} ${one.text} ${i}`}
            id={`found-${i}`}
            role="option"
            aria-selected={i === chosen}
            onClick={() => open(one)}
          >
            {one.text} <small>{one.small}</small>
          </li>
        ))}
        {!found.length && <li>Nothing matches.</li>}
      </ul>
    </dialog>
  )
}
