import type { Figure } from '../logic/api'

interface FiguresTableProps {
  figures: Figure[]
  shown: string | undefined // the figure whose source is open
  onShow: (id: string) => void
}

/** The figures behind an answer, one table for each measure, with bars to compare them. */
export function FiguresTable({ figures, shown, onShow }: FiguresTableProps) {
  const measures = [...new Set(figures.map((figure) => figure.measure))]
  return measures.map((measure) => {
    const own = inOrder(figures.filter((figure) => figure.measure === measure))
    const most = Math.max(...own.map((figure) => Math.abs(figure.amount)))
    const title = measure[0]!.toUpperCase() + measure.slice(1)
    // What all the rows share goes above them.
    const company = shared(own.map((figure) => figure.company))
    const year = shared(own.map((figure) => `fiscal ${figure.year}`))
    const heading = [title, own.length > 1 && company, year].filter(Boolean).join(', ')
    return (
      <table key={measure} className="figures" aria-label={title}>
        <caption>{heading}</caption>
        <tbody>
          {own.map((figure) => (
            <tr key={figure.id} className={figure.id === shown ? 'on' : undefined}>
              <th scope="row">
                <button className="link" onClick={() => onShow(figure.id)}>
                  {nameOf(figure, year, own.length > 1 && company)}
                </button>
                {figure.called && !same(figure.called, measure) && (
                  <small>In the filing: {figure.called}</small>
                )}
                {figure.doubt && <small className="doubt">{figure.doubt}</small>}
              </th>
              <td className="bar" aria-hidden="true">
                <i
                  className={figure.amount < 0 ? 'below' : undefined}
                  style={{ width: `${most ? (Math.abs(figure.amount) / most) * 100 : 0}%` }}
                />
              </td>
              <td>{figure.shown}</td>
            </tr>
          ))}
        </tbody>
      </table>
    )
  })
}

function nameOf(figure: Figure, sameYear: unknown, sameCompany: unknown): string {
  if (sameCompany && !sameYear) return `Fiscal ${figure.year}`
  return sameYear ? figure.company : `${figure.company}, fiscal ${figure.year}`
}

function shared(names: string[]): string | null {
  return new Set(names).size === 1 ? names[0]! : null
}

/** One company goes by year. Several go from the largest down. */
function inOrder(figures: Figure[]): Figure[] {
  const one = new Set(figures.map((figure) => figure.ticker)).size === 1
  return [...figures].sort((a, b) => (one ? a.year - b.year : b.amount - a.amount))
}

function same(a: string, b: string): boolean {
  return a.toLowerCase() === b.toLowerCase()
}
