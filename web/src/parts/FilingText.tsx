import type { ReactNode } from 'react'
import type { Place } from '../logic/api'
import { type TableRow, digitsOf, layOut } from '../logic/filingText'

interface FilingTextProps {
  text: string
  highlight?: Place | null
  figures?: string[] // figures in the answer, outlined in the quoted row
  near?: string[] // figures that are in the passage but not in the quote
}

/** The words of the filing, with the quote in yellow. */
export function FilingText({ text, highlight, figures = [], near = [] }: FilingTextProps) {
  const [from, to] = highlight ?? [-1, -1]
  const digits = new Set(figures.map(digitsOf))
  return (
    <div className="filing-text">
      {layOut(text).map((block, i) =>
        block.kind === 'text' ? (
          <p key={i}>{mark(text, block.start, block.end, from, to, near)}</p>
        ) : (
          <div
            key={i}
            className="scroll"
            tabIndex={0}
            role="region"
            aria-label="Table in the filing"
          >
            <table>
              <tbody>
                {block.rows.map((row) => (
                  <Row key={row.start} row={row} from={from} to={to} digits={digits} />
                ))}
              </tbody>
            </table>
          </div>
        ),
      )}
    </div>
  )
}

function Row(props: { row: TableRow; from: number; to: number; digits: Set<string> }) {
  const { row, from, to, digits } = props
  const quoted = !row.heading && from < row.end && to > row.start
  const isFigure = (cell: string, i: number) => quoted && i > 0 && digits.has(digitsOf(cell))
  return (
    <tr className={quoted ? 'quoted' : row.heading ? 'heading' : undefined}>
      {row.cells.map((cell, i) => (
        <td key={i} className={isFigure(cell, i) ? 'figure' : undefined}>
          {cell}
        </td>
      ))}
    </tr>
  )
}

function mark(
  text: string,
  start: number,
  end: number,
  from: number,
  to: number,
  near: string[],
): ReactNode {
  const a = Math.min(Math.max(from, start), end)
  const b = Math.max(Math.min(to, end), a)
  if (b === a) return underline(text.slice(start, end), near)
  return (
    <>
      {underline(text.slice(start, a), near)}
      <mark>{text.slice(a, b)}</mark>
      {underline(text.slice(b, end), near)}
    </>
  )
}

function underline(text: string, near: string[]): ReactNode {
  if (!near.length) return text
  const escaped = near.map((figure) => figure.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  const pieces = text.split(new RegExp(`(?<![\\d,.])(${escaped.join('|')})(?!\\d)`))
  return pieces.map((piece, i) =>
    i % 2 ? (
      <span key={i} className="near">
        {piece}
      </span>
    ) : (
      piece
    ),
  )
}
