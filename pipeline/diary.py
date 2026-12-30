"""Read the ECB payment diaries (SPACE 2022 and 2024) into two tables.

people    one row per respondent who has a payment card
payments  one row per in-store payment that was made by card or phone, or made in
          cash at a place where the person says a card would have been accepted
"""
import io
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

CACHE = Path(__file__).resolve().parent.parent / ".cache"
FILES = {2024: "SPACE Public Use File.csv", 2022: "SPACE_wide_2022.csv"}

CASH = {1}
CARD = {2, 3, 8, 10}  # card, phone or watch, and the two later-coded card answers
NOT_A_PURCHASE = {13, 14}  # charity, private payment to another person
PLACES = {1: "supermarket", 2: "everyday", 6: "restaurant", 5: "petrol", 4: "durable"}
PLACE_ORDER = ["supermarket", "everyday", "restaurant", "petrol", "durable", "other"]
SIZE_EDGES = [0, 5, 10, 20, 50, np.inf]  # euros; a payment of exactly 10 counts as "from 10"
SLOTS = range(1, 9)


def _read(year):
    with zipfile.ZipFile(CACHE / f"space{year}.zip") as z:
        name = next(n for n in z.namelist() if n.endswith(FILES[year]) and "__MACOSX" not in n)
        raw = z.read(name)
    head = raw[:4000].decode("latin-1").splitlines()[0]
    sep = ";" if head.count(";") > head.count(",") else ","
    return pd.read_csv(io.BytesIO(raw), sep=sep, low_memory=False, encoding="latin-1")


def load(year):
    d = _read(year)
    num = lambda c: pd.to_numeric(d[c], errors="coerce")
    people = pd.DataFrame({"country": d["COUNTRY"], "w": num("Gross_weight"), "card": num("QQ1A_2") == 1})
    parts = []
    for n in SLOTS:
        parts.append(pd.DataFrame({
            "person": people.index, "amount": num(f"QA5A_{n}"), "place": num(f"QA6A_{n}"),
            "how": num(f"QA7A_{n}"), "card_ok": num(f"QA8A_{n}"),
        }))
    p = pd.concat(parts, ignore_index=True)
    p = p[(p.amount > 0) & (p.amount < 90000) & ~p.place.isin(NOT_A_PURCHASE)]
    p["by_card"] = p.how.isin(CARD)
    p = p[p.by_card | (p.how.isin(CASH) & (p.card_ok == 1))]
    p["place"] = p.place.map(PLACES).fillna("other")
    p["size"] = np.searchsorted(SIZE_EDGES, p.amount.to_numpy(), side="right") - 1
    people = people[people.card & people.w.gt(0)]
    p = p[p.person.isin(people.index)]
    return people, p.join(people[["country", "w"]], on="person").reset_index(drop=True)
