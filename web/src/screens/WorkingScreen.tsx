import { useApp } from '../logic/app'
import { type PlanRow, planRows } from '../logic/plan'
import { rows } from '../logic/progress'
import type { Running } from '../logic/useQuestions'
import { PassageMap } from '../parts/PassageMap'

export function WorkingScreen({ running }: { running: Running }) {
  const { stop } = useApp()
  const { question, plan } = running
  const { reading } = plan
  const steps: PlanRow[] =
    plan.path === 'agent'
      ? planRows(plan, question.settings)
      : rows(reading, question.settings).map((row) => ({ ...row, id: row.step }))
  const now = steps.find((row) => row.state === 'on')
  return (
    <div className={plan.path === 'agent' ? 'working with-plan' : 'working'}>
      <h1>{question.question}</h1>
      <div>
        <ol className="steps" aria-busy="true">
          {steps.map((row) => (
            <li key={row.id} className={row.state}>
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
      <div className="reading">
        {reading.scope && (
          <>
            <p className="quiet">
              {reading.scope.company}, fiscal {reading.scope.fiscal_year}. Each square is one
              passage of the report.
            </p>
            <PassageMap
              total={reading.total}
              candidates={reading.candidates}
              read={reading.read}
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
