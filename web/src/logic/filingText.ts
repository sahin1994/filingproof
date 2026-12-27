/** Lays out the plain text of a passage. Lines with columns become tables again. */

export interface TextBlock {
  kind: 'text'
  start: number
  end: number
}

export interface TableRow {
  cells: string[]
  heading: boolean
  start: number
  end: number
}

export interface TableBlock {
  kind: 'table'
  rows: TableRow[]
}

interface Line {
  text: string
  start: number
  end: number
  cells: string[]
  inTable: boolean
}

const BULLET = /^[•●▪]/
const LONGEST_CELL = 40
const LONGEST_GROUP_NAME = 70

/** `start` and `end` are places in `text`, so a highlight can be drawn on the blocks. */
export function layOut(text: string): (TextBlock | TableBlock)[] {
  const lines = readLines(text)
  const blocks: (TextBlock | TableBlock)[] = []
  let table: Line[] = []
  const finishTable = () => {
    if (table.length) blocks.push({ kind: 'table', rows: lineUp(table) })
    table = []
  }
  for (const line of lines) {
    if (line.inTable) {
      table.push(line)
    } else if (line.text.trim()) {
      finishTable()
      blocks.push({ kind: 'text', start: line.start, end: line.end })
    }
  }
  finishTable()
  return blocks
}

/** Only the digits and the point, so "$66,952 million" and "66,952" are the same. */
export function digitsOf(text: string): string {
  return text.replace(/[^\d.]/g, '').replace(/\.$/, '')
}

function readLines(text: string): Line[] {
  let start = 0
  const lines = text.split('\n').map((line) => {
    const cells = line
      .trim()
      .split(/\s{2,}|\s*\|\s*/)
      .filter(Boolean)
    const short = cells.slice(1).every((cell) => cell.length <= LONGEST_CELL)
    const inTable = cells.length > 1 && short && !BULLET.test(cells[0]!)
    const read = { text: line, start, end: start + line.length, cells, inTable }
    start = read.end + 1
    return read
  })
  // A short line just above a table row, such as "Greater China:", names a group of rows.
  const startsTable = lines.map((line) => line.inTable)
  lines.forEach((line, i) => {
    const name = line.cells.length === 1 && line.text.length < LONGEST_GROUP_NAME
    const between = startsTable[i - 1] && (startsTable[i + 1] || startsTable[i + 2])
    if (name && between && !/[.;]$/.test(line.text.trim())) line.inTable = true
  })
  return lines
}

function lineUp(lines: Line[]): TableRow[] {
  const rows = lines.map(({ cells, start, end }) => {
    const joined = joinSigns(cells)
    return { cells: joined, heading: isHeading(joined), start, end }
  })
  const width = Math.max(...rows.map((row) => row.cells.length + (row.heading ? 1 : 0)))
  return rows.map((row) => {
    const gap = Array<string>(width - row.cells.length).fill('')
    const [name, ...values] = row.cells
    return { ...row, cells: row.heading ? [...gap, ...row.cells] : [name!, ...gap, ...values] }
  })
}

/** Filings keep "$", "%" and ")" in cells of their own. */
function joinSigns(cells: string[]): string[] {
  const joined: string[] = []
  for (const cell of cells) {
    const last = joined.length - 1
    if (joined[last] === '$') joined[last] = `$${cell}`
    else if (last >= 0 && /^[)%]+$/.test(cell)) joined[last] += cell
    else joined.push(cell)
  }
  return joined
}

/** A row without a name, such as "2024  2023", or one with several names and no figures. */
function isHeading(cells: string[]): boolean {
  const startsWithFigure = /^[$\d(—]/.test(cells[0]!) && cells[0]!.length < 12
  const hasFigures = cells.some((cell) => /\d[,.]\d|^\$|^—/.test(cell))
  return startsWithFigure || (cells.length > 1 && !hasFigures)
}
