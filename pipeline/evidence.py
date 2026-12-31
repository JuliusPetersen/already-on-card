"""Two checks of the model against the outside world. Writes public/data/evidence.json for the page.

1. Real bank offers that ask for a number of card payments, and how many cardholders meet them already.
   I read every offer on the bank's own page on 31 December 2026 (the UniCredit and ZSE offer on the page of ZSE).
   Goals over several months are divided down to one month and rounded up.
2. How much customers differ, next to card data of three million Swiss debit cards.
"""
import json
from math import ceil

from browser_model import PUBLIC, js

SECOND = 0.3  # the card gets only 30 of 100 card payments
ANY, FIVE, TEN = 0, 1, 2  # smallest payment that counts, as in the size groups of the diaries

# bank, country, payments, months, smallest payment, euros a month (None if the reward is not monthly), note, page
GOALS = [
    ("Monabanq", "FR", 30, 2, ANY, None, "Monabanq in France pays new clients \u20ac60 once for 30 card payments in the first two months.",
     "https://www.monabanq.com/fr/pratiq-plus-visa-classic.html"),
    ("Raiffeisenbank", "HR", 10, 1, ANY, 10, "Raiffeisenbank in Croatia pays new clients \u20ac10 a month for 10 outgoing payments, for up to five months. Transfers and direct debits count too. The campaign ran until 31 December 2026.",
     "https://www.rba.hr/en/individuals/products-and-services/accounts-and-cards/accounts/uvjeti-promotivne-akcije-10-eura-za-10-transakcija.html"),
    ("UniCredit", "SK", 10, 1, ANY, 10, "UniCredit Bank in Slovakia pays new clients \u20ac10 a month for 10 debit card payments, for up to ten months. The campaign ran until 31 December 2026.",
     "https://www.unicreditbank.sk/content/dam/cee2020-pws-sk/sk-dokumenty/KAMPANE/Podminky_Ucet_s_odmenou_100eur_SK.pdf"),
    ("B100", "ES", 8, 1, ANY, None, "B100 in Spain pays 3.4% instead of 2.85% interest on a savings account for 8 card payments a month of \u20ac200 in total.",
     "https://b100.es/es/banco/cuentas/cuenta-online"),
    ("BforBank", "FR", 15, 3, ANY, None, "BforBank in France pays \u20ac80 once for 15 card payments in 90 days of \u20ac150 in total.",
     "https://www.bforbank.com/compte-bancaire"),
    ("\u010cSOB", "SK", 5, 1, ANY, 7, "\u010cSOB in Slovakia drops the \u20ac7 monthly account fee for 5 card payments. It also asks for 3 regular payments and \u20ac400 coming in.",
     "https://www.csob.sk/aktivny-ucet"),
    ("Beobank", "BE", 5, 1, ANY, 3.3, "Beobank in Belgium pays up to \u20ac40 a year for 5 debits a month and \u20ac1,250 coming in. Transfers count too. The bonus ends on 1 January 2027.",
     "http://www.beobank.be/fr/payer/comptes-courants/compte-plus.html"),
    ("Artea", "LT", 15, 4, ANY, None, "Artea in Lithuania gives new cardholders eight more months without a plan fee for 15 card payments in the first four months.",
     "https://www.artea.lt/en/private/offer"),
    ("Sparkasse", "IT", 10, 3, TEN, None, "Sparkasse in northern Italy gave new clients aged 18 to 30 a \u20ac50 voucher for 10 card payments of \u20ac10 or more in 90 days. A salary on the account counted as well. The offer ended on 28 November 2026.",
     "https://www.sparkasse.it/landing/apri-conto-spark-promo"),
    ("mBank", "SK", 3, 1, ANY, 20, "mBank in Slovakia pays new clients \u20ac20 a month for 3 card payments, for up to five months. It was open until 20 December 2026.",
     "https://www.mbank.sk/pdf-web/akcie/ucet-zdarma-s-odmenou-az-100-eur_pravidla-september2026.pdf"),
    ("UniCredit with ZSE", "SK", 3, 1, ANY, 7.5, "UniCredit Bank in Slovakia pays new clients \u20ac7.50 a month for 3 card payments if they also pay their energy bill at ZSE from the account. The campaign ran until 31 December 2026.",
     "https://www.zse.sk/unicredit"),
    ("Revolut", "PT", 3, 1, FIVE, None, "Revolut in Portugal pays new clients 4.5% interest for six months. After the first month this takes 3 card payments of \u20ac5 or more a month.",
     "https://www.revolut.com/pt-PT/instant-access-savings"),
    ("Fortuneo", "FR", 5, 3, ANY, None, "Fortuneo in France pays \u20ac80 once for 5 payments with a new Gold card in 90 days.",
     "https://www.fortuneo.fr/compte-bancaire"),
    ("CaixaBank", "ES", 3, 3, ANY, 20, "CaixaBank in Spain drops an account fee of \u20ac60 a quarter for clients with an income on the account and 3 card payments a quarter. Three direct debits count as well.",
     "https://www.caixabank.es/particular/cuentas-programa-dia-a-dia.html"),
    ("Ibercaja", "ES", 6, 6, ANY, 10, "Ibercaja in Spain drops an account fee of \u20ac10 a month and pays interest for 6 card payments in half a year. It also asks for a salary and 6 direct debits.",
     "https://www.ibercaja.es/particulares/cuentas-tarjetas/cuentas/cuenta-vamos"),
    ("Bankinter", "ES", 3, 3, ANY, None, "Bankinter in Spain pays interest on a salary account for 3 card payments a quarter. It also asks for a salary of \u20ac800 and 3 direct debits.",
     "https://www.bankinter.com/banca/cuentas-tarjetas/cuentas/cuenta-nomina"),
    ("Hello bank!", "FR", 1, 1, ANY, 6, "Hello bank! in France drops the \u20ac6 monthly fee for 1 card payment or withdrawal a month.",
     "https://www.hellobank.fr/fr/offre/compte-et-cartes/hello-one"),
    ("BforBank Basic", "FR", 1, 1, ANY, 2, "BforBank in France drops a \u20ac2 monthly card fee for 1 card payment or withdrawal a month.",
     "https://www.bforbank.com/compte-bancaire"),
    ("BoursoBank", "FR", 1, 1, ANY, 9, "BoursoBank in France drops a \u20ac9 monthly fee for its Ultim card for 1 card payment a month.",
     "https://www.boursobank.com/banque/compte-bancaire"),
]
FIT_GOALS = [3, 5, 10, 15, 20]
FIT_STEP = 5  # assumption: how many more payments a month are within reach
FIT_USES = [0.1, SECOND, 1]  # a quiet card, a second card, a main card
# SIX and University of St. Gallen, Understanding Swiss Payment Preferences, 2022, figure 11. Percent of cardholders by
# average card payments in shops per month, September 2020 to September 2021, only cards used in every month.
SWISS = [("1 to 5", 5, 10.8), ("6 to 10", 10, 18.9), ("11 to 20", 20, 33.0), ("21 to 50", 50, 34.0), ("more than 50", 10**6, 3.2)]


def spread():
    """Austria is the country in the diaries with a similar number of payments. Customers without any payment are left out, as in the study."""
    rule = {"type": "reach", "amount": 1, "goal": 1, "minSize": ANY, "places": [True] * 6}
    data = json.loads((PUBLIC / "data" / "AT.json").read_text())
    runs = js("[1, 0.5].map(function (x) { return Model.run(d, r, {react: 0, yours: 1}, {lasting: x}).bins.map(function (b) { return b ? b.full + b.room : 0; }); })",
              d=data, r=rule)
    rows, low = [], 1
    for name, high, swiss in SWISS:
        rows.append([name, swiss] + [round(100 * sum(b or 0 for b in bins[low:high + 1]) / sum(b or 0 for b in bins[1:]), 1) for bins in runs])
        low = high + 1
    return rows


def fits():
    """Which goal fits a card, by how many of a customer's card payments run on it. Per country and use: the average
    card payments a month on that card, and for each goal the share of customers who are already there and the share
    who could still reach it with a few more payments."""
    rules = [{"type": "reach", "amount": 1, "goal": g, "minSize": ANY, "places": [True] * 6} for g in FIT_GOALS]
    rules.append({"type": "own", "amount": 1, "plus": 0.3, "minSize": ANY, "places": [True] * 6})
    codes = json.loads((PUBLIC / "data" / "index.json").read_text())["countries"]
    run = ("uses.map(function (y) { return rules.map(function (r) { var x = Model.run(d, r, {react: 1, yours: y}, {most: most});"
           "return [x.full, x.paid - x.full, x.cardBefore]; }); })")
    out = {}
    for c in codes:
        by_use = js(run, d=json.loads((PUBLIC / "data" / f"{c}.json").read_text()), rules=rules, uses=FIT_USES, most=FIT_STEP)
        out[c] = {"average": [round(x[0][2], 1) for x in by_use],
                  **{k: [[round(x[i][n], 4) for x in by_use] for i in range(len(rules))] for n, k in enumerate(("there", "can"))}}
    return {"goals": FIT_GOALS, "step": FIT_STEP, "countries": out}


def results():
    countries = {c: json.loads((PUBLIC / "data" / f"{c}.json").read_text()) for c in {o[1] for o in GOALS}}
    places = [True] * 6
    goals = [{"country": c, "rule": {"type": "reach", "amount": 1, "goal": ceil(k / m), "minSize": size, "places": places}}
             for _, c, k, m, size, *_ in GOALS]
    share = "goals.map(function (o) { return [1, second].map(function (y) { return Model.run(d[o.country], o.rule, {react: 0.2, yours: y}).full; }); })"
    shares = js(share, d=countries, goals=goals, second=SECOND)
    return {
        "goals": [{"bank": b, "country": c, "goal": g["rule"]["goal"], "size": size, "amount": euros, "note": note, "url": url,
                   "main": round(main, 5), "second": round(second, 5)}
                  for (b, c, _, _, size, euros, note, url), g, (main, second) in zip(GOALS, goals, shares)],
        "spread": spread(),
        "fits": fits(),
    }


if __name__ == "__main__":
    out = results()
    (PUBLIC / "data" / "evidence.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n")
    middle = sorted(o["main"] for o in out["goals"])
    second = sorted(o["second"] for o in out["goals"])
    print(len(middle), "offers, lowest", middle[0], "middle", middle[len(middle) // 2], "| second card, middle", second[len(second) // 2])
    print(out["spread"])
