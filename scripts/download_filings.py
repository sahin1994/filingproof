"""Download SEC annual/quarterly reports, plus structured numbers for testing only.

Run from the top folder of the project:

    export SEC_USER_AGENT="Your Name your@email.com"   # the SEC asks who is downloading
    python scripts/download_filings.py                 # all 100 companies, about 9 GB
    TICKERS="AAPL WMT" python scripts/download_filings.py
"""

import html
import json
import os
import re
import shutil
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

USER_AGENT = os.environ.get("SEC_USER_AGENT", "")
if "@" not in USER_AGENT:
    sys.exit('First run: export SEC_USER_AGENT="Your Name your@email.com"')
# 100 large companies across sectors. Override with TICKERS="KO PEP".
DEFAULT = """
AAPL MSFT WMT KO PFE NVDA GOOGL AMZN META TSLA
JPM BAC WFC GS MS C AXP V MA BLK
JNJ MRK ABBV LLY UNH TMO ABT BMY AMGN CVS
PG PEP COST MCD NKE SBUX TGT HD LOW CL
XOM CVX COP SLB EOG NEE DUK SO D AEP
BA CAT GE HON LMT RTX DE MMM UPS FDX
INTC AMD QCOM TXN AVGO ORCL CRM ADBE CSCO IBM
DIS NFLX CMCSA T VZ TMUS EA MAR BKNG ABNB
F GM DAL UAL LUV UNP CSX NSC EMR ITW
LIN SHW FCX NEM DOW NUE PLD AMT SPG O
"""
TICKERS = os.environ.get("TICKERS", DEFAULT).split()
# /A = amended filing, T = short report after a company changes its year end
FORMS = {"10-K", "10-Q", "10-K/A", "10-Q/A", "10-KT", "10-QT", "10-KT/A", "10-QT/A"}
# SEC company numbers (CIKs) that the SEC's current ticker list doesn't lead to.
OLDER_CIKS = {
    "XOM": [34088],  # Exxon Mobil Corp, before the 2026 move to a new parent company
    "BLK": [1364742],  # BlackRock, before the October 2024 GIP deal
    "EA": [712515],  # Electronic Arts, no longer on the ticker list
}
SINCE = os.environ.get("SINCE", "2021-01-01")
OUT = Path("data")
MIN_FREE_GB = 10  # stop before the disk fills up


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(4):
        time.sleep(0.2)  # at most 5 requests/second; the SEC allows 10
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):  # blocked or too fast: stop, don't hammer
                sys.exit(f"SEC returned {e.code}. Wait 10 minutes, then re-run to continue.")
            if e.code < 500:
                print("  skipped", e.code, url)
                return None
        except OSError:  # dropped connection or timeout
            pass
        time.sleep(5 * (attempt + 1))
    sys.exit(f"No response for {url}. Re-run to continue.")


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")  # a stopped run never leaves half a file
    tmp.write_bytes(data)
    tmp.replace(path)


def filings(cik):
    """Yield every filing, including older ones the SEC keeps in extra files."""
    sub = json.loads(get(f"https://data.sec.gov/submissions/CIK{cik:010d}.json"))
    pages = [sub["filings"]["recent"]]
    for f in sub["filings"]["files"]:
        if f["filingTo"] >= SINCE:
            pages.append(json.loads(get(f"https://data.sec.gov/submissions/{f['name']}")))
    for p in pages:
        for row in zip(
            p["form"],
            p["filingDate"],
            p["reportDate"],
            p["accessionNumber"],
            p["primaryDocument"],
            strict=False,
        ):
            yield dict(zip(("form", "filed", "period", "accession", "doc"), row, strict=False))


def annual_report_exhibits(cik, accession):
    """Names of the EX-13 files: the annual report some companies attach to the 10-K."""
    page = get(
        f"https://www.sec.gov/Archives/edgar/data/{cik}/"
        f"{accession.replace('-', '')}/{accession}-index.htm"
    )
    names = []
    for row in re.findall(r"<tr.*?</tr>", (page or b"").decode("utf-8", "replace"), re.S | re.I):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S | re.I)
        link = re.search(r'href="[^"]*/([^"/]+\.html?)"', row, re.I)
        if len(cells) >= 4 and link and re.fullmatch(r"EX-13(\.\w+)?", cells[3].strip()):
            names.append(html.unescape(link[1]))
    return names


companies = json.loads(get("https://www.sec.gov/files/company_tickers.json")).values()
current = {c["ticker"]: c["cik_str"] for c in companies}

manifest_path = OUT / "manifest.json"
done = json.loads(manifest_path.read_text()) if manifest_path.exists() else []
manifest = {m["path"]: m for m in done}  # keeps companies from earlier runs

for n, ticker in enumerate(TICKERS, 1):
    ciks = [current[ticker]] if ticker in current else []
    ciks += [c for c in OLDER_CIKS.get(ticker, []) if c not in ciks]
    if not ciks:
        print(ticker, "not found, skipped")
        continue
    if shutil.disk_usage(".").free < MIN_FREE_GB * 1e9:
        sys.exit(f"Less than {MIN_FREE_GB} GB free. Stopped before {ticker}.")
    count = new = 0
    for cik in ciks:
        for f in filings(cik):
            if f["form"] not in FORMS or f["filed"] < SINCE or not f["doc"]:
                continue
            folder = (
                f"https://www.sec.gov/Archives/edgar/data/{cik}/{f['accession'].replace('-', '')}"
            )
            stem = f"{f['period']}_{f['form'].replace('/', '-')}_{f['accession']}"

            def fetch(doc, name, part):
                """Save one document and list it in the manifest. True if we have it."""
                global new
                path = OUT / "filings" / ticker / name
                if not path.exists():  # safe to re-run
                    page = get(f"{folder}/{doc}")
                    if page is None:
                        return False
                    save(path, page)
                    new += 1
                manifest[str(path)] = {
                    "ticker": ticker,
                    "cik": cik,
                    **f,
                    "doc": doc,
                    "part": part,
                    "url": f"{folder}/{doc}",
                    "path": str(path),
                }
                return True

            if not fetch(f["doc"], stem + ".htm", "main"):
                continue
            count += 1

            # No tagged total assets in an annual report: the statements are in an exhibit.
            main = OUT / "filings" / ticker / (stem + ".htm")
            if f["form"] in {"10-K", "10-KT"} and b'name="us-gaap:Assets"' not in main.read_bytes():
                exhibits = annual_report_exhibits(cik, f["accession"])
                for i, doc in enumerate(exhibits, 1):
                    fetch(doc, f"{stem}_ex13-{i}.htm", "EX-13")
                if not exhibits:
                    print(f"  {ticker} {f['period']}: no tagged balance sheet and no EX-13")

        # Correct answers for testing. Never index this folder or let the app read it.
        facts = get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json")
        if facts:
            name = f"{ticker}_facts.json" if cik == ciks[0] else f"{ticker}_{cik}_facts.json"
            save(OUT / "eval_only" / name, facts)
    save(manifest_path, json.dumps(list(manifest.values()), indent=2).encode())
    print(f"[{n}/{len(TICKERS)}] {ticker}: {count} filings, {new} new files", flush=True)
