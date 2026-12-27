import { useCallback, useEffect, useRef, useState } from 'react'
import { ask, type Question } from './api'
import { NOTHING_YET, follow, type Progress } from './progress'
import { loadAnswers, saveAnswers } from './storage'

export interface Running {
  question: Question
  progress: Progress
}

/** Why a question ended without an answer page. */
export interface Notice {
  kind: string
  message: string
  question: Question
}

/** Runs one question at a time and keeps the answers. A new question stops the one before. */
export function useQuestions(whenAnswered: (id: string) => void, whenNotAnswered: () => void) {
  const [answers, setAnswers] = useState(loadAnswers)
  const [running, setRunning] = useState<Running | null>(null)
  const [notice, setNotice] = useState<Notice | null>(null)
  const stopper = useRef<AbortController>(undefined)
  const tell = useRef({ whenAnswered, whenNotAnswered })
  tell.current = { whenAnswered, whenNotAnswered }

  const start = useCallback((question: Question) => {
    stopper.current?.abort()
    const mine = (stopper.current = new AbortController())
    setNotice(null)
    setRunning({ question, progress: NOTHING_YET })
    void ask(
      question,
      (line) => {
        if (line.type === 'start' || line.type === 'done') {
          setRunning((now) => now && { ...now, progress: follow(now.progress, line) })
          return
        }
        setRunning(null)
        if (line.type === 'answer') {
          const id = crypto.randomUUID()
          setAnswers((old) => saveAnswers([{ id, answer: line.answer }, ...old]))
          tell.current.whenAnswered(id)
        } else {
          const kind = line.type === 'problem' ? line.kind : 'error'
          setNotice({ kind, message: line.message, question })
          tell.current.whenNotAnswered()
        }
      },
      mine.signal,
    )
  }, [])

  const stop = useCallback(() => {
    stopper.current?.abort()
    setRunning((now) => {
      if (now) setNotice({ kind: 'stopped', message: 'Stopped.', question: now.question })
      return null
    })
  }, [])

  const mark = useCallback((id: string, chosen: 'right' | 'wrong') => {
    const toggle = (old?: string) => (old === chosen ? undefined : chosen)
    setAnswers((old) =>
      saveAnswers(old.map((a) => (a.id === id ? { ...a, mark: toggle(a.mark) } : a))),
    )
  }, [])

  useEffect(() => () => stopper.current?.abort(), [])
  return { answers, running, notice, start, stop, mark }
}
