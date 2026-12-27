import { expect, test } from 'vitest'
import { TABLE_TEXT } from '../testing/recorded'
import { digitsOf, layOut } from './filingText'

const tableIn = (text: string) => {
  const table = layOut(text).find((block) => block.kind === 'table')
  if (table?.kind !== 'table') throw new Error('No table')
  return table
}
const cells = (text: string) => tableIn(text).rows.map((row) => row.cells)

test('lines with columns become a table and the rest are paragraphs', () => {
  const blocks = layOut(TABLE_TEXT)
  expect(blocks.map((block) => block.kind)).toEqual(['text', 'table'])
  expect(cells(TABLE_TEXT)[2]).toEqual(['Net sales', '$66,952', '$72,559', '$74,200'])
})

test('a heading row is lined up with the figures', () => {
  const [heading] = tableIn(TABLE_TEXT).rows
  expect(heading).toMatchObject({ heading: true, cells: ['', '2024', '2023', '2022'] })
})

test('a group name stays inside its table', () => {
  expect(cells(TABLE_TEXT)[1]).toEqual(['Greater China:', '', '', ''])
})

test('signs stay with their numbers', () => {
  const text = '2024  Change  2023\nEurope  $  94,294  (1)  %  95,118\nOther  1,200  (5  )  1,300'
  expect(cells(text)[1]).toEqual(['Europe', '$94,294', '(1)%', '95,118'])
  expect(cells(text)[2]).toEqual(['Other', '1,200', '(5)', '1,300'])
})

test('blocks know where they are in the text, for the highlight', () => {
  const row = tableIn(TABLE_TEXT).rows[2]!
  expect(TABLE_TEXT.slice(row.start, row.end)).toBe('Net sales  $  66,952  $  72,559  $  74,200')
  const [first] = layOut('One line.\n\nAnother line.')
  expect(first).toMatchObject({ kind: 'text', start: 0, end: 9 })
})

test('a list with bullets is text, not a table', () => {
  expect(layOut('•  Sales of phones grew in every region.  They set a record.')[0]!.kind).toBe(
    'text',
  )
})

test('numbers are compared by their digits', () => {
  expect(digitsOf('$66,952 million')).toBe('66952')
  expect(digitsOf('(4.5)%.')).toBe('4.5')
})

test('small numbers, brackets and percentages are figures, not headings', () => {
  const text = '2024  2023\nPurchase of investments  (176)  (84)\nStores  151  149\nShare  38%  4%'
  expect(tableIn(text).rows.map((row) => row.heading)).toEqual([true, false, false, false])
  expect(cells(text)[1]).toEqual(['Purchase of investments', '(176)', '(84)'])
})

test('a row can start with a year', () => {
  const text = 'Year  Amount\n2027  3,708\n2028  2,150'
  expect(cells(text)).toEqual([
    ['Year', 'Amount'],
    ['2027', '3,708'],
    ['2028', '2,150'],
  ])
})

test('a row of totals without a name is lined up with the figures', () => {
  const text = '2024  2023\nCash  $  1,200  $  300\n$  1,443  $  383'
  expect(tableIn(text).rows[2]).toMatchObject({ heading: false, cells: ['', '$1,443', '$383'] })
})
