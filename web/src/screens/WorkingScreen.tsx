import { useApp } from '../logic/app'
import { rows } from '../logic/progress'
import type { Running } from '../logic/useQuestions'
import { PassageMap } from '../parts/PassageMap'

export function WorkingScreen({ running }: { running: Running }) {
  const { stop } = useApp()
  const { question, progress } = running
  const steps = rows(progress, question.settings.model)
  const now = steps.find((row) => row.state === 'on')
  return (
    <div className="working">
      <h1>{question.question}</h1>
      <div>
        <ol className="steps" aria-busy="true">
          {steps.map((row) => (
            <li key={row.step} className={row.state}>
              <i />
              <span>
                <strong>{row.name}</strong>
                <small>{row.note}</small>
              </span>
            </li>
          ))}
        </ol>
        <button className="button" onClick={stop}>
          Stop
        </button>
      </div>
      <div>
        {progress.scope && (
          <>
            <p className="quiet">
              {progress.scope.company}, fiscal {progress.scope.fiscal_year}. Each square is one
              passage of the report.
            </p>
            <PassageMap
              total={progress.total}
              candidates={progress.candidates}
              read={progress.read}
              source={null}
            />
          </>
        )}
      </div>
      <p className="for-readers" role="status">
        {now?.name}
      </p>
    </div>
  )
}
