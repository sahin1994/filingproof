import { type FormEvent, useState } from 'react'
import { useApp } from '../logic/app'
import { PathPicker, ScopePickers } from './Picker'

export function AskBox({ start = '' }: { start?: string }) {
  const { ask, chosen, choose } = useApp()
  const [text, setText] = useState(start)
  const [empty, setEmpty] = useState(false)

  const submit = (event: FormEvent) => {
    event.preventDefault()
    if (text.trim()) ask(text.trim(), chosen)
    else setEmpty(true)
  }

  return (
    <>
      <form className="ask-box" onSubmit={submit}>
        <input
          aria-label="Your question"
          placeholder="Ask about one company, or compare several"
          autoComplete="off"
          value={text}
          onChange={(event) => {
            setText(event.target.value)
            setEmpty(false)
          }}
        />
        <div className="row">
          <ScopePickers chosen={chosen} onChoose={choose} />
          <PathPicker path={chosen.path} onChoose={(path) => choose({ ...chosen, path })} />
          <button className="button primary">Ask</button>
        </div>
      </form>
      {empty && (
        <p className="message" role="alert">
          Type a question first.
        </p>
      )}
    </>
  )
}
