"""Offline check of the download: coverage, missing tables, and restated values.

Run from the top folder of the project: python scripts/check_data.py
"""

import collections
import json
from pathlib import Path

OUT = Path("data")
manifest = json.loads((OUT / "manifest.json").read_text())
files = [Path(m["path"]) for m in manifest]
missing = [p for p in files if not p.exists()]
size = sum(p.stat().st_size for p in files if p.exists())
main = [m for m in manifest if m.get("part", "main") == "main"]
exhibits = {m["accession"] for m in manifest if m.get("part") == "EX-13"}
forms = collections.Counter(m["form"] for m in main)
print(
    f"{len(main)} filings, {len(files) - len(main)} annual report exhibits,",
    f"{len({m['ticker'] for m in manifest})} companies, {size / 1e9:.1f} GB",
)
print("forms:", dict(forms), "| missing files:", len(missing))

# An annual report with no tagged total assets keeps its figures in an exhibit (EX-13).
no_tables = [
    m["path"]
    for m in main
    if m["form"] in {"10-K", "10-KT"}
    and Path(m["path"]).exists()
    and m["accession"] not in exhibits
    and b'name="us-gaap:Assets"' not in Path(m["path"]).read_bytes()
]
print(
    "10-Ks with no tagged balance sheet and no exhibit:",
    len(no_tables),
    *no_tables[:10],
    sep="\n  ",
)

# Five full years should give at least 5 annual and 15 quarterly reports.
per = collections.defaultdict(collections.Counter)
for m in main:
    per[m["ticker"]][m["form"]] += 1
print(
    "companies with few reports:",
    {t: dict(c) for t, c in per.items() if c["10-K"] < 5 or c["10-Q"] < 15} or "none",
)

# Same metric and period, different value in a later filing.
restated = []
for path in sorted((OUT / "eval_only").glob("*_facts.json")):
    ticker = path.name.split("_")[0]
    for metric, info in json.loads(path.read_text())["facts"].get("us-gaap", {}).items():
        for unit, rows in info["units"].items():
            periods = collections.defaultdict(dict)
            for r in rows:
                periods[(r.get("start"), r["end"])][r["filed"]] = r["val"]
            for (start, end), values in periods.items():
                if len(set(values.values())) > 1:
                    restated.append((ticker, metric, unit, start, end, sorted(values.items())))
print("metric-periods whose value changed:", len(restated))
key = {"Revenues", "NetIncomeLoss", "OperatingIncomeLoss", "Assets", "CostOfRevenue"}
for row in [r for r in restated if r[1] in key][:10]:
    print(" ", *row)
