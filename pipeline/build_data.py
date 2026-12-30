"""Turn the diaries into the small files the page loads.

For each country: how many card payments, and how many cash payments a card could have
made, one cardholder makes per day, split by shop type and payment size. Plus two numbers
that say how much customers differ from each other, and bootstrap copies for the error range.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.special import betaln, gammaln

import diary
import first_idea

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "public" / "data"
COPIES = 40
NAMES = {
    "AT": "Austria", "BE": "Belgium", "CY": "Cyprus", "EE": "Estonia", "ES": "Spain", "FI": "Finland",
    "FR": "France", "GR": "Greece", "HR": "Croatia", "IE": "Ireland", "IT": "Italy", "LT": "Lithuania",
    "LU": "Luxembourg", "LV": "Latvia", "MT": "Malta", "PT": "Portugal", "SI": "Slovenia", "SK": "Slovakia",
}
# Cards issued there are mostly used elsewhere (cross-border issuers), so the per-person count says little.
CROSS_BORDER_ISSUERS = {"LT", "LU", "IE"}
# Payments with cards issued in Austria, 2024, thousands (OeNB table 5.4.2, updated 18 Nov 2026):
# at home, abroad, share paid at a distance.
OENB_2024 = {"debit": (1351529.51, 238449.37, 0.1114), "delayed debit": (90895.14, 114901.48, 0.5909),
             "credit": (38950.35, 50151.76, 0.5911), "prepaid": (802.94, 4053.80, 0.0832)}


def adults(code):
    """People aged 18 or older and everybody, 1 January 2024 (Eurostat demo_pjan)."""
    j = json.loads((ROOT / ".cache" / "eurostat_population_2024.json").read_text())
    age, geo = (j["dimension"][k]["category"]["index"] for k in ("age", "geo"))
    at = lambda a: j["value"][str(age[a] * len(geo) + geo["EL" if code == "GR" else code])]
    everybody = at("TOTAL")
    return everybody - sum(at(a) for a in age if a != "TOTAL"), everybody


def spread(n, k, w):
    """Fit how much people differ, from one day each.

    Payments per day: gamma-Poisson with shape s. Share paid by card: beta-binomial with
    strength c. Small s and small c mean large differences. Whatever makes two payments on
    the same day alike counts as a lasting habit here, so this is the upper end.
    """
    t = pd.DataFrame({"n": n, "k": k, "w": w}).groupby(["n", "k"], as_index=False).w.sum()
    n, k, w = t.n.to_numpy(float), t.k.to_numpy(float), t.w.to_numpy(float)
    w = w / w.sum()

    def rate(x):
        s, m = np.exp(x)
        return -(w * (gammaln(n + s) - gammaln(s) + s * np.log(s / (s + m)) + n * np.log(m / (s + m)))).sum()

    def habit(x):
        a, b = np.exp(x)
        return -(w * (betaln(k + a, n - k + b) - betaln(a, b))).sum()

    opt = dict(method="Nelder-Mead", options={"xatol": 1e-3, "fatol": 1e-7})
    s = np.exp(minimize(rate, [1.0, 0.0], **opt).x[0])
    a, b = np.exp(minimize(habit, [0.0, 0.0], **opt).x)
    return float(np.clip(s, 0.3, 60)), float(np.clip(a + b, 0.3, 60))


def cells(pay, weight, total):
    """Payments per cardholder and day as [place][size], for card and for cash."""
    shape = (len(diary.PLACE_ORDER), len(diary.SIZE_EDGES) - 1)
    out = {}
    for name, rows in (("card", pay.by_card.to_numpy()), ("cash", ~pay.by_card.to_numpy())):
        m = np.zeros(shape)
        np.add.at(m, (pay.pi.to_numpy()[rows], pay["size"].to_numpy()[rows]), weight[rows])
        out[name] = m / total
    return out


def country(people, pay, rng):
    people = people.reset_index()
    row_of = pd.Series(people.index, index=people["index"])
    pay = pay.assign(i=pay.person.map(row_of), pi=pay.place.map(diary.PLACE_ORDER.index))
    n = np.bincount(pay.i, minlength=len(people))
    k = np.bincount(pay.i, weights=pay.by_card, minlength=len(people))
    w = people.w.to_numpy()

    def one(times):
        ww = w * times
        r = cells(pay, ww[pay.i.to_numpy()], ww.sum())
        r["s"], r["c"] = spread(n, k, ww)
        return r

    base = one(np.ones(len(people)))
    amount = np.zeros_like(base["cash"])
    count = np.zeros_like(base["cash"], dtype=int)
    cash = pay[~pay.by_card]
    np.add.at(amount, (cash.pi.to_numpy(), cash["size"].to_numpy()), (cash.w * cash.amount).to_numpy())
    np.add.at(count, (pay.pi.to_numpy(), pay["size"].to_numpy()), 1)
    amount = amount / w.sum()  # euros of cash a card could have taken, per cardholder and day
    copies = [one(rng.multinomial(len(people), np.full(len(people), 1 / len(people)))) for _ in range(COPIES)]
    return base, amount, count, copies


def r4(x):
    return np.round(x, 5).tolist() if isinstance(x, np.ndarray) else round(x, 4)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    people, pay = diary.load()
    official = pd.read_csv(ROOT / ".cache" / "ecb_card_payments_per_person.csv")
    official = official.pivot_table(index="REF_AREA", columns="TIME_PERIOD", values="OBS_VALUE")
    everyone = diary._read()[["COUNTRY", "Gross_weight", "QQ1A_2"]]
    index = {"places": diary.PLACE_ORDER, "sizes": [0, 5, 10, 20, 50], "countries": {}}
    checks = []
    for code, name in sorted(NAMES.items(), key=lambda kv: kv[1]):
        rng = np.random.default_rng(20241230 + sum(map(ord, code)))
        pe, pa = people[people.country == code], pay[pay.country == code]
        base, amount, count, copies = country(pe, pa, rng)
        file = {
            "card": r4(base["card"]), "cash": r4(base["cash"]), "cashEuro": r4(amount), "count": count.tolist(),
            "s": r4(base["s"]), "c": r4(base["c"]),
            "copies": [{"card": r4(b["card"]), "cash": r4(b["cash"]), "s": r4(b["s"]), "c": r4(b["c"])} for b in copies],
        }
        (OUT / f"{code}.json").write_text(json.dumps(file, separators=(",", ":")))
        index["countries"][code] = {"name": name, "people": int(len(pe)), "payments": int(len(pa))}
        e = everyone[everyone.COUNTRY == code]
        holders = float((e.Gross_weight * (e.QQ1A_2 == 1)).sum() / e.Gross_weight.sum())
        grown_up, everybody = adults(code)
        adult_month = float(base["card"].sum() * 366 / 12 * holders)
        diary_month = adult_month * grown_up / everybody  # per inhabitant, like the official count
        if code == "AT":
            in_store = sum((home + away) * (1 - distance) for home, away, distance in OENB_2024.values()) * 1000
            index["austria"] = {"diary": round(adult_month, 1), "official": round(in_store / grown_up / 12, 1)}
        official_month = float((official.loc[code, "2024-S1"] + official.loc[code, "2024-S2"]) / 12)
        checks.append({"code": code, "name": name, "diary": round(diary_month, 1), "official": round(official_month, 1),
                       "used": code not in CROSS_BORDER_ISSUERS})
    used = pd.DataFrame([c for c in checks if c["used"]])
    index["check"] = {"rows": checks, "countries": len(used),
                      "correlation": round(float(used.diary.corr(used.official)), 2),
                      "medianRatio": round(float((used.diary / used.official).median()), 2)}
    # share of shop payments made in cash, 2024 and 2026, for the "since 2024" line on the page
    index["cashShare"] = {code: [round(float(r.y2024), 3), round(float(r.y2026), 3)]
                          for code, r in first_idea.cash_share().iterrows() if code in NAMES}
    (OUT / "index.json").write_text(json.dumps(index, separators=(",", ":"), ensure_ascii=False))
    print(json.dumps(index["check"], ensure_ascii=False)); print(index["austria"])


if __name__ == "__main__":
    main()
