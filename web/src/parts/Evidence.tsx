import { type KeyboardEvent, type ReactNode, useEffect, useRef } from 'react'

interface EvidenceProps<Tab extends string> {
  tabs: readonly Tab[] // one of them is "Source"
  tab: Tab
  onTab: (tab: Tab) => void
  shownAt: number // goes up each time a source is asked for
  children: ReactNode
}

/** The right side of an answer. It scrolls to the quoted line, and flashes it when asked for. */
export function Evidence<Tab extends string>(props: EvidenceProps<Tab>) {
  const { tabs, tab, onTab, shownAt, children } = props
  const pane = useRef<HTMLElement>(null)

  useEffect(() => {
    if (tab !== 'Source') return
    const line = pane.current?.querySelector('tr.quoted, mark')
    const box = pane.current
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

  const onKeyDown = (event: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!step) return
    const next = tabs[(tabs.indexOf(tab) + step + tabs.length) % tabs.length]!
    onTab(next)
    document.getElementById(`tab-${next}`)?.focus()
  }

  return (
    <aside className="right" aria-label="Evidence" ref={pane}>
      <div className="tabs" role="tablist" aria-label="Evidence" onKeyDown={onKeyDown}>
        {tabs.map((name) => (
          <button
            key={name}
            id={`tab-${name}`}
            role="tab"
            aria-controls="evidence"
            aria-selected={name === tab}
            tabIndex={name === tab ? 0 : -1}
            onClick={() => onTab(name)}
          >
            {name}
          </button>
        ))}
      </div>
      <div id="evidence" className="pane" role="tabpanel" aria-labelledby={`tab-${tab}`}>
        {children}
      </div>
    </aside>
  )
}
