interface MapProps {
  total: number
  candidates: number[]
  read: number[]
  source?: number | null
}

/** One square for each passage of the report, in order. */
export function PassageMap({ total, candidates, read, source }: MapProps) {
  const looked = new Set(candidates)
  const kept = new Set(read)
  const kind = (position: number) => {
    if (position === source) return 'source'
    if (kept.has(position)) return 'read'
    return looked.has(position) ? 'candidate' : undefined
  }
  const found = looked.size ? ` ${looked.size} looked relevant.` : ''
  const label = `${total} passages in this report.${found}${kept.size ? ` ${kept.size} were read.` : ''}`
  return (
    <>
      <div className="map" role="img" aria-label={label}>
        {Array.from({ length: total }, (_, i) => (
          <i key={i} className={kind(i + 1)} />
        ))}
      </div>
      <ul className="legend">
        <li>
          <i /> Not relevant
        </li>
        <li>
          <i className="candidate" /> Looked relevant
        </li>
        <li>
          <i className="read" /> Read by the model
        </li>
        {source !== null && (
          <li>
            <i className="source" /> Holds the quote
          </li>
        )}
      </ul>
    </>
  )
}
