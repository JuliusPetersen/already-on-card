"""The idea this project started with, and why it was dropped.

Idea: aim the bonus at people who prefer cards, or have no clear preference, and still use
cash. If that worked, countries with many such payments in 2024 should have lost the most
cash by 2026. They did, but the plain cash share of 2024 predicted the fall better, and once
it is known the preference adds almost nothing. With only the people who clearly prefer
cards ("strict") the signal is weaker still. Seventeen countries.
"""
import json
from pathlib import Path

import openpyxl
import pandas as pd

import diary

ROOT = Path(__file__).resolve().parent.parent


def cash_share():
    book = openpyxl.load_workbook(ROOT / ".cache" / "space2026_charts.xlsx", read_only=True)
    rows = {}
    for r in book["Chart 8"].iter_rows(values_only=True):
        v = [c for c in r if c is not None]
        if len(v) == 4 and isinstance(v[0], str) and len(v[0]) == 2:
            rows[v[0]] = v[2:]
    return pd.DataFrame(rows, index=["y2024", "y2026"]).T.astype(float)


def main():
    prefers = pd.to_numeric(diary._read()["QQ3"], errors="coerce")  # 2 card, 3 no clear preference
    people, pay = diary.load()
    pay["target"] = ~pay.by_card & pay.person.map(prefers.isin([2, 3]))
    pay["strict"] = ~pay.by_card & pay.person.map(prefers == 2)
    t = cash_share()
    for name in ("target", "strict"):
        t[name] = pay.groupby("country").apply(lambda g: (g.w * g[name]).sum() / g.w.sum(), include_groups=False)
    t = t.dropna()
    t["fall"] = t.y2024 - t.y2026
    rest = lambda y, x: y - y.cov(x) / x.var() * x  # what is left of y once x is known
    out = {"countries": len(t), "fallVsTarget": round(t.fall.corr(t.target), 2),
           "fallVsCashLevel": round(t.fall.corr(t.y2024), 2),
           "targetOnceLevelIsKnown": round(rest(t.fall, t.y2024).corr(rest(t.target, t.y2024)), 2),
           "strict": [round(t.fall.corr(t.strict), 2), round(rest(t.fall, t.y2024).corr(rest(t.strict, t.y2024)), 2)],
           "austria": [round(float(x), 3) for x in t.loc["AT", ["y2024", "y2026"]]]}
    (ROOT / "data" / "first_idea.json").write_text(json.dumps(out, indent=1))
    print(out)
    print(t.round(3).to_string())


if __name__ == "__main__":
    main()
