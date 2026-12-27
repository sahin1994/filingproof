"""Short pieces of real tables, laid out the way edgartools returns them."""

from datetime import date

from filingproof.models import Report


def report(ticker="AAPL", company="Apple", year=2024, end=date(2024, 9, 28)):
    return Report(
        ticker=ticker,
        company=company,
        fiscal_year=year,
        period_end=end,
        filed=end,
        accession="0000",
        url="https://www.sec.gov/filing.htm",
        paths=(),
    )


APPLE_2024 = report()
APPLE_2026 = report(year=2026, end=date(2026, 9, 26))
TARGET_2025 = report("TGT", "Target", 2025, date(2026, 1, 31))
IBM_2025 = report("IBM", "IBM", 2025, date(2025, 12, 31))

APPLE_SEGMENTS = """\
2024  2023  2022
Americas:
Net sales  $  167,045  $  162,560  $  169,658
Operating income  $  67,656  $  60,508  $  62,683
Greater China:
Net sales  $  66,952  $  72,559  $  74,200
Operating income  $  27,082  $  30,328  $  31,153"""

APPLE_WITH_CHANGE = """\
2024  Change  2023  Change  2022
Americas  $  167,045  3%  $  162,560  (4)%  $  169,658
Europe  101,328  7%  94,294  (1)%  95,118
Greater China  66,952  (8)%  72,559  (2)%  74,200
Japan  25,052  3%  24,257  (7)%  25,977"""

APPLE_BALANCE = """\
September 26,  September 27,
2026  2025
ASSETS:
Current assets:
Cash and cash equivalents  $  36,305  $  35,934
Marketable securities  20,417  18,763
Accounts receivable, net  43,817  39,777"""

APPLE_ONE_YEAR = """\
2026
Americas  Europe  Greater  Total
China
Net sales  $  200,000  $  120,000  $  70,000  $  390,000
Cost of sales  110,000  70,000  40,000  220,000
Operating income  90,000  50,000  30,000  170,000"""

IBM_BALANCE = """\
At December 31:  Notes  2025  2024
($ in millions except per share amounts)
Assets
Cash and cash equivalents  $  13,587  $  13,947
Restricted cash  54  214
Marketable securities  I  830  644
Notes and accounts receivable (net of allowances of $99 in 2025)  C  8,112  6,804"""
