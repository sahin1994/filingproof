import { useApp } from '../logic/app'
import type { SavedAnswer } from '../logic/storage'

export function WasItRight({ saved }: { saved: SavedAnswer }) {
  const { mark } = useApp()
  return (
    <div className="row was-it-right" role="group" aria-label="Was this right?">
      <span className="quiet">Was this right?</span>
      {(['right', 'wrong'] as const).map((choice) => (
        <button
          key={choice}
          className="button"
          aria-pressed={saved.mark === choice}
          onClick={() => mark(saved.id, choice)}
        >
          {choice === 'right' ? 'Right' : 'Wrong'}
        </button>
      ))}
    </div>
  )
}
