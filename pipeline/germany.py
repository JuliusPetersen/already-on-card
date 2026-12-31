"""An estimate for Germany, which ran its own survey and is not in the ECB's public file.

How often people pay by card and in cash in each kind of shop comes from the Bundesbank's report for 2025.
It does not say how payments spread over amounts and people. That comes from Austria, and the other 17
countries stand in for Austria to show how much this matters. Run after build_data.py. Needs the files in
public/data and, for the check, the cached ECB table with the official card count.
"""
import csv
import json

from browser_model import PUBLIC

DATA = PUBLIC / "data"
# Deutsche Bundesbank, Payment behaviour in Germany in 2025, June 2026. 5,302 people kept a diary, 94% of them for
# three days and the others for one or two. They wrote down 15,072 purchases in shops.
DAYS = 5302 * (0.94 * 3 + 0.06 * 1.5)
PURCHASES = 15072 / DAYS  # per person and day
# Share of these purchases (figure 4.1.3), then percent paid by card or phone and in cash (4.3.1), and percent
# where the shop took cards (5.1.2). Our shop types on the left, in the order of index.json.
SHOPS = [
    (("supermarket", "everyday"), 57, 35 + 4 + 13, 48, 94),
    (("restaurant",), 15, 21 + 3 + 12, 55, 78),
    (("petrol",), 5, 46 + 8 + 13, 30, 98),
    (("durable",), 7, 48 + 4 + 13, 32, 97),
    (("other",), 5, 7 + 1 + 4, 88, 43),  # markets and street stalls
    (("other",), 12, 27 + 3 + 11, 54, 72),  # services, leisure, transport. Payments as for leisure, card acceptance as for services
]


def per_day():
    """Card payments, and cash payments a card could have made, per person and day, for each group of shop types."""
    everything, out = sum(s[1] for s in SHOPS), {}
    for places, share, card, cash, accepted in SHOPS:
        n = PURCHASES * share / everything
        a, b = out.get(places, (0, 0))
        out[places] = (a + n * card / 100, b + n * (cash - (100 - accepted)) / 100)
    return out


def fitted(country, austria, places):
    """The country's payments, moved to the German number for each group of shops. Amounts and differences stay as they are."""
    out = {"card": [None] * len(places), "cash": [None] * len(places), "s": country["s"], "c": country["c"]}
    grow = [0] * len(places)
    for names, totals in per_day().items():
        rows = [places.index(n) for n in names]
        for key, total in zip(("card", "cash"), totals):
            source = country[key] if sum(sum(country[key][i]) for i in rows) > 0 else austria[key]
            factor = total / sum(sum(source[i]) for i in rows)
            for i in rows:
                out[key][i] = [round(x * factor, 5) for x in source[i]]
                grow[i] = factor  # ends on cash
    return out, grow


def results(codes, places):
    read = lambda code: json.loads((DATA / f"{code}.json").read_text())
    austria = read("AT")
    out, grow = fitted(austria, austria, places)
    out["cashEuro"] = [[round(x * g, 5) for x in row] for row, g in zip(austria["cashEuro"], grow)]
    out["copies"] = [fitted(read(code), austria, places)[0] for code in codes if code != "AT"]
    return out


def official():
    """Card payments per inhabitant and month in 2025, ECB payments statistics."""
    with open(PUBLIC.parent / ".cache" / "ecb_card_payments_per_person.csv") as f:
        half = {r["TIME_PERIOD"]: float(r["OBS_VALUE"]) for r in csv.DictReader(f) if r["REF_AREA"] == "DE"}
    return (half["2025-S1"] + half["2025-S2"]) / 12


def adults():
    """Share of inhabitants aged 18 or older, 1 January 2024 (Eurostat)."""
    from build_data import adults as count
    grown_up, everybody = count("DE")
    return grown_up / everybody


if __name__ == "__main__":
    index = json.loads((DATA / "index.json").read_text())
    codes = [c for c in index["countries"] if c != "DE"]
    (DATA / "DE.json").write_text(json.dumps(results(codes, index["places"]), separators=(",", ":")))
    card, cash = (sum(v[i] for v in per_day().values()) * 365 / 12 for i in (0, 1))
    index["countries"]["DE"] = {"name": "Germany", "estimate": True}
    index["countries"] = dict(sorted(index["countries"].items(), key=lambda kv: kv[1]["name"]))
    index["germany"] = {"diary": round(card * adults(), 1), "official": round(official(), 1)}
    (DATA / "index.json").write_text(json.dumps(index, separators=(",", ":"), ensure_ascii=False))
    print(f"per person and month: {card:.1f} by card, {cash:.1f} in cash that a card could have made.", index["germany"])
