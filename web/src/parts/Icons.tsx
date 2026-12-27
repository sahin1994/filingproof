const PATHS = {
  ask: <path d="M3 4h14v10H9l-4 3v-3H3z" />,
  filings: <path d="M5 2h7l4 4v12H5zM12 2v4h4M8 10h5M8 13.5h5" />,
  results: <path d="M3 17h14M5.5 14V9M10 14V4M14.5 14V7" />,
  settings: (
    <>
      <path d="M3 6h7M14 6h3M3 14h3M10 14h7" />
      <circle cx="12" cy="6" r="2" />
      <circle cx="8" cy="14" r="2" />
    </>
  ),
  search: (
    <>
      <circle cx="9" cy="9" r="5.5" />
      <path d="M13.2 13.2L17 17" />
    </>
  ),
  fold: <path d="M12 5l-5 5 5 5" />,
  down: <path d="M5 8l5 5 5-5" />,
  copy: (
    <>
      <rect x="7" y="7" width="10" height="10" rx="2" />
      <path d="M13 7V3H3v10h4" />
    </>
  ),
  open: <path d="M11 3h6v6M17 3l-8 8M14 12v5H3V6h5" />,
}

export type IconName = keyof typeof PATHS

export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 20 20" aria-hidden="true">
      {PATHS[name]}
    </svg>
  )
}

/** The square beside a check. The words next to it say the same, so it is hidden from readers. */
export function CheckIcon({ status }: { status: 'pass' | 'fail' | 'nearby' | 'unknown' }) {
  return (
    <svg className={`check-icon ${status}`} viewBox="0 0 22 22" aria-hidden="true">
      <rect x="1.2" y="1.2" width="19.6" height="19.6" rx="4" />
      {status === 'pass' && <path d="M6 11.5l3.3 3.3L16 7.8" />}
      {status === 'fail' && <path d="M7 7l8 8M15 7l-8 8" />}
      {(status === 'nearby' || status === 'unknown') && <path d="M6.5 11h9" />}
    </svg>
  )
}
