/** Follows the agent while it works: its plan, and the report it is reading now. */
import type { PlanLine, StepLine, Task } from './api'
import { NOTHING_YET, type Progress, type Row, follow, rows } from './progress'
import type { Choices } from './settings'

export interface Plan {
  path: 'one' | 'agent' | null // null until the server has chosen
  why: string
  thinking: boolean // the model is choosing what to do next
  tasks: Task[]
  now: string | null // the task that is running
  reading: Progress
}

export interface PlanRow {
  id: string
  name: string
  state: 'waiting' | 'on' | 'done' | 'problem'
  note: string
  task?: Task
  steps?: Row[] // inside the call that is running
}

export const NO_PLAN: Plan = {
  path: null,
  why: '',
  thinking: false,
  tasks: [],
  now: null,
  reading: NOTHING_YET,
}

export function followPlan(plan: Plan, line: PlanLine | StepLine): Plan {
  switch (line.type) {
    case 'path':
      return { ...plan, path: line.path, why: line.why }
    case 'tasks':
      return { ...plan, thinking: false, tasks: [...plan.tasks, ...line.tasks] }
    case 'task_start':
      return { ...plan, now: line.task.id }
    case 'task_done':
      return {
        ...plan,
        now: null,
        tasks: plan.tasks.map((task) => (task.id === line.task.id ? line.task : task)),
      }
  }
  if (line.step === 'plan') return { ...plan, thinking: true }
  // Each new reading starts with finding its report.
  const before = line.type === 'start' && line.step === 'scope' ? NOTHING_YET : plan.reading
  return { ...plan, reading: follow(before, line) }
}

export function planRows(plan: Plan, settings: Choices): PlanRow[] {
  const started = plan.tasks.length > 0
  const list: PlanRow[] = [
    { id: 'plan', name: 'Plan the work', state: started ? 'done' : 'on', note: plan.why },
  ]
  for (const task of plan.tasks) {
    const row = { id: task.id, name: task.title, task }
    if (task.id === plan.now) {
      list.push({ ...row, state: 'on', note: '', steps: rows(plan.reading, settings) })
    } else if (task.found) {
      list.push({ ...row, state: 'done', note: task.found })
    } else if (task.problem) {
      list.push({ ...row, state: 'problem', note: task.problem })
    } else {
      list.push({ ...row, state: 'waiting', note: '' })
    }
  }
  if (started && plan.thinking) {
    list.push({ id: 'next', name: 'Decide what to do next', state: 'on', note: settings.model })
  }
  return list
}
