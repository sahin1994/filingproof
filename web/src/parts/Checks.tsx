import type { Check } from '../logic/api'
import { CheckIcon } from './Icons'

export function Checks({ checks }: { checks: Check[] }) {
  return (
    <ul className="checks">
      {checks.map(inWords).map(({ name, status, title, detail }) => (
        <li key={name}>
          <CheckIcon status={status} />
          <span>
            {title}
            {detail && <small>{detail}</small>}
          </span>
        </li>
      ))}
    </ul>
  )
}

const CHECK_NAMES: Record<Check['name'], Record<Check['status'], string>> = {
  quote: {
    pass: 'The quote is word for word in the filing',
    fail: 'The quote is not in the filing',
    nearby: 'The quote is not in the filing',
    unknown: 'The quote is not confirmed',
  },
  numbers: {
    pass: 'Every number is in the quote',
    fail: 'A number is not in the quote',
    nearby: 'A number is near the quote, not in it',
    unknown: 'The numbers are not confirmed',
  },
  unit: {
    pass: 'The unit is right',
    fail: 'The unit is wrong',
    nearby: 'The unit is not confirmed',
    unknown: 'The unit is not confirmed',
  },
  year: {
    pass: 'The year is right',
    fail: 'The year is wrong',
    nearby: 'The year is not confirmed',
    unknown: 'The year is not confirmed',
  },
}

/** A check as the screen says it. A tick only stands beside something that was checked. */
export function inWords({ name, status, detail }: Check) {
  if (detail === 'No figures') {
    return name === 'unit'
      ? { name, status: 'unknown' as const, title: 'There is no unit to check', detail: '' }
      : {
          name,
          status: 'unknown' as const,
          title: 'There are no figures to check',
          detail: "Years and dates in the sentence aren't checked",
        }
  }
  // The filing names no year beside the figure, so all we know is which report it is from.
  if (detail.startsWith('From the fiscal')) return { name, status, title: detail, detail: '' }
  return { name, status, title: CHECK_NAMES[name][status], detail }
}
