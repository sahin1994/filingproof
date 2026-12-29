import { useState } from 'react'
import { NOTHING_CHOSEN, go, longDate, useApp } from '../logic/app'
import { Icon } from '../parts/Icons'

export function FilingsScreen({ ticker }: { ticker?: string }) {
  const { reports, reportsProblem, choose } = useApp()
  const [search, setSearch] = useState('')
  if (reportsProblem) return <p className="page message">{reportsProblem}</p>
  if (!reports) return <p className="page quiet">Loading the reports</p>
  if (!reports.length) {
    return (
      <p className="page message">
        No reports are downloaded yet. The README shows how to get them from the SEC.
      </p>
    )
  }

  const companies = [...new Map(reports.map((r) => [r.ticker, r.company]))]
  const firstReady = reports.find((report) => report.ready)?.ticker ?? companies[0]![0]
  const shown = companies.some(([known]) => known === ticker) ? ticker! : firstReady
  const own = reports.filter((report) => report.ticker === shown).reverse()
  const ready = own.some((report) => report.ready)
  const matching = companies.filter((company) =>
    company.join(' ').toLowerCase().includes(search.toLowerCase()),
  )
  const askAbout = (year: number) => {
    choose({ ...NOTHING_CHOSEN, company: shown, year })
    go('/ask')
  }

  return (
    <div className={ticker ? 'filings one' : 'filings'}>
      <div className="companies">
        <h1>Filings</h1>
        <input
          type="search"
          placeholder="Find a company"
          aria-label="Find a company"
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
        <ul>
          {matching.map(([key, company]) => (
            <li key={key}>
              <a href={`#/filings/${key}`} aria-current={key === shown ? 'true' : undefined}>
                {company} <small>{key}</small>
              </a>
            </li>
          ))}
        </ul>
        {!matching.length && <p className="quiet">No company matches.</p>}
      </div>
      <div className="company">
        <p className="on-phone">
          <a href="#/filings">All companies</a>
        </p>
        <h1>{own[0]!.company}</h1>
        {ready ? (
          <p className="quiet">{own.length} annual reports from the SEC.</p>
        ) : (
          <p className="message">
            These reports are downloaded, but not ready to search. Add them in the terminal with{' '}
            <code>uv run filingproof index {shown}</code>
          </p>
        )}
        <div className="scroll">
          <table className="table">
            <thead>
              <tr>
                <th>Fiscal year</th>
                <th>Year ended</th>
                <th className="not-on-phone">Filed</th>
                <th>
                  <span className="for-readers">Actions</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {own.map((report) => (
                <tr key={report.fiscal_year}>
                  <td>
                    <strong>{report.fiscal_year}</strong>
                    {!report.tables_readable && (
                      <small>
                        Tables couldn't be read, so units and years are often not confirmed
                      </small>
                    )}
                  </td>
                  <td>{longDate(report.period_end)}</td>
                  <td className="not-on-phone">{longDate(report.filed)}</td>
                  <td>
                    <div className="row">
                      {report.ready && (
                        <button
                          className="button"
                          aria-label={`Ask about fiscal ${report.fiscal_year}`}
                          onClick={() => askAbout(report.fiscal_year)}
                        >
                          Ask
                        </button>
                      )}
                      <a
                        className="button"
                        href={report.url}
                        target="_blank"
                        rel="noreferrer"
                        aria-label={`Open the fiscal ${report.fiscal_year} report on sec.gov`}
                      >
                        <Icon name="open" /> sec.gov
                      </a>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
