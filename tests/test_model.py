"""Checks for the page. Run with: python -m unittest discover tests

The browser model runs here in JavaScriptCore (macOS) or Node. A second simulation, written
separately in numpy, has to give the same results.
"""
import json
import math
import re
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
sys.path.insert(0, str(ROOT / "pipeline"))
from browser_model import js, run_script  # noqa: E402
import evidence  # noqa: E402
import germany  # noqa: E402

INDEX = json.loads((PUBLIC / "data" / "index.json").read_text())
ALL = [True] * len(INDEX["places"])


def country(code):
    return json.loads((PUBLIC / "data" / f"{code}.json").read_text())


def rule(**k):
    return {"type": "each", "amount": 0.1, "from": 1, "to": 10, "goal": 10, "plus": 3, "minSize": 2, "places": ALL, **k}


def hundred(x):
    """The same rounding as in app.js."""
    return "fewer than 1" if 0 < x < 0.005 else str(int(100 * x + 0.5))


FIT_ROWS = [3, 5, 10, 15, 20, "own"]


def fits(most=5):
    """The table "What I would tell a bank" for every country, each cell with one number per kind of card."""
    out = {}
    for c in INDEX["countries"]:
        plans = js("[0.1, 0.3, 1].map(function (y) { return Model.plan(d, {yours: y}, {most: most}); })", d=country(c), most=most)
        cell = lambda p, k, g: (p["own"] if g == "own" else p["fixed"][g])[k]
        out[c] = {"average": [p["average"] for p in plans], **{k: [[cell(p, k, g) for p in plans] for g in FIT_ROWS] for k in ("there", "can")}}
    return out


def second_opinion(data, r, react, yours=1.0, swing=0.3, n=400_000, seed=5, most=5, groups=False):
    """The same month, simulated with numpy instead of model.js."""
    rng = np.random.default_rng(seed)
    keep = np.array(r["places"])
    card, cash = (np.array(data[k])[keep][:, r["minSize"]:].sum() for k in ("card", "cash"))
    share, usual = card / (card + cash), np.sum(data["card"]) / (np.sum(data["card"]) + np.sum(data["cash"]))
    pace = rng.gamma(data["s"], 1 / data["s"], n)
    habit = np.clip(rng.beta(usual * data["c"], (1 - usual) * data["c"], n), 1e-12, 1 - 1e-12)
    odds = np.log(habit / (1 - habit))
    lo, hi = -20.0, 20.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if (1 / (1 + np.exp(-odds - mid))).mean() < share else (lo, mid)
    habit = 1 / (1 + np.exp(-odds - lo))
    month = 30 * (card + cash) * pace
    on_card = rng.poisson(month * habit)
    mine = rng.binomial(on_card, yours)
    other = rng.poisson(month * (1 - habit)) + on_card - mine
    if r["type"] == "each":
        gap = np.maximum(r["to"] - mine, 0)
        move = np.minimum(np.minimum(gap, other), most)
        move = np.where(mine + move >= r["from"], move, 0)
        pay = lambda c: r["amount"] * np.clip(np.minimum(c, r["to"]) - r["from"] + 1, 0, None)
    else:
        goal = np.full(n, r["goal"])
        if r["type"] == "own":
            before = rng.poisson(3 * month * habit * yours / np.maximum(0.2, rng.gamma(1 / swing**2, swing**2, n))) / 3
            goal = np.ceil(before + r["plus"] - 1e-9)
        gap = np.maximum(goal - mine, 0)
        move = np.where(gap <= np.minimum(other, most), gap, 0)
        pay = lambda c: r["amount"] * (c >= goal)
    move = np.where(rng.random(n) < react, move, 0)
    if groups:
        return mine, other, before
    return {"full": (gap == 0).mean(), "habits": pay(mine).mean(), "paid": pay(mine + move).mean(), "extra": move.mean()}


class Model(unittest.TestCase):
    def test_agrees_with_second_simulation(self):
        cases = [("AT", rule(), 0.2, 1), ("AT", rule(**{"from": 11, "to": 20}), 0.2, 1), ("AT", rule(type="own", amount=1), 0.2, 1),
                 ("HR", rule(type="reach", amount=10, minSize=0), 0.2, 1), ("FI", rule(type="reach", goal=25, minSize=0), 0.4, 0.7),
                 ("SI", rule(type="own", amount=2, plus=2, minSize=1), 0.3, 0.8),
                 ("ES", rule(places=[True] + [False] * 5, to=5), 0.5, 1)]
        for code, r, react, yours in cases:
            with self.subTest(code=code, rule=r["type"], to=r["to"]):
                d = country(code)
                a = js("Model.run(d, r, g, {n: 200000})", d=d, r=r, g={"react": react, "yours": yours})
                b = second_opinion(d, r, react, yours)
                self.assertAlmostEqual(a["full"], b["full"], delta=0.006)
                self.assertAlmostEqual(a["habits"] / b["habits"], 1, delta=0.03)
                self.assertAlmostEqual(a["extra"] / b["extra"], 1, delta=0.03)
                self.assertAlmostEqual(a["paid"] / b["paid"], 1, delta=0.03)

    def test_every_country_and_rule_gives_sane_numbers(self):
        for code in INDEX["countries"]:
            rules = [rule(minSize=m, type=t, places=[p is None or i == p for i in range(6)])
                     for m in (0, 2, 4) for t in ("each", "reach", "own") for p in (None, 0, 3)]
            out = js("rs.map(function (r) { return Model.run(d, r, {react: 0.2, yours: 1}, {n: 2000}); })", d=country(code), rs=rules)
            for r, o in zip(rules, out):
                if o is None:
                    continue
                with self.subTest(code=code, r=r):
                    self.assertTrue(0 <= o["full"] <= 1)
                    self.assertGreaterEqual(o["extra"], 0)
                    if o["paid"]:
                        self.assertTrue(0 <= o["anyway"] <= 1)
                    self.assertAlmostEqual(sum(b["full"] + b["room"] for b in o["bins"] if b), o["n"])

    def test_harder_goals_are_reached_by_fewer(self):
        out = js("[1,5,10,20,40].map(function (g) { r.goal = g; return Model.run(d, r, {react: 0.2, yours: 1}).full; })",
                 d=country("AT"), r=rule(type="reach"))
        self.assertEqual(out, sorted(out, reverse=True))

    def test_nobody_moves_a_payment_that_earns_nothing(self):
        """Every reacting customer ends up with more bonus, so a rule nobody can reach moves nothing."""
        for r in (rule(type="reach", goal=10), rule(type="own", amount=1), rule(**{"from": 5, "to": 12})):
            o = js("Model.run(d, r, {react: 1, yours: 1})", d=country("AT"), r=r)
            self.assertGreater(o["paid"], o["habits"])
        none = js("Model.run(d, r, {react: 0, yours: 1})", d=country("AT"), r=rule())
        self.assertEqual((none["extra"], none["paid"]), (0, none["habits"]))

    def test_assumptions_move_the_headline_the_right_way(self):
        run = "Model.run(d, r, {react: 0.2, yours: %s}, {%s}).full"
        cases = (("1", ""), ("1", "alike: true"), ("1", "less: 0.2"), ("0.7", ""), ("1", "lasting: 0.5"))
        base, alike, less, other_card, half = js("[" + ",".join(run % x for x in cases) + "]", d=country("AT"), r=rule())
        self.assertTrue(other_card < base < less < alike)
        self.assertTrue(base < half < alike)

    def test_personal_goal_pays_less_for_habits_under_every_assumption(self):
        guesses = ["{}, 1", "{less: 0.2}, 1", "{lasting: 0.5}, 1", "{alike: true}, 1", "{}, 0.7"]
        for g in guesses:
            options, yours = g.rsplit(", ", 1)
            flat, own = js(f"[a, b].map(function (r) {{ return Model.run(d, r, {{react: 0.2, yours: {yours}}}, {options}).habits; }})",
                           d=country("AT"), a=rule(), b=rule(type="own", amount=1))
            self.assertLess(own * 2.5, flat, g)

    def test_goal_out_of_reach_and_missing_payments(self):
        far = js("Model.run(d, r, {react: 0.2, yours: 1})", d=country("AT"), r=rule(type="reach", goal=40, places=[False, False, False, True, False, False]))
        self.assertEqual((far["paid"], far["extra"], far["full"]), (0, 0, 0))
        self.assertGreater(far["volume"]["payments"], 100)
        self.assertIsNone(js("Model.run(d, r, {react: 0.2, yours: 1})", d=country("AT"), r=rule(places=[False] * 6)))

    def test_spread_finds_known_differences(self):
        """Make up people with known differences, one day each, and fit them again."""
        from build_data import spread
        rng = np.random.default_rng(11)
        for s, c in ((5.0, 2.5), (1.5, 8.0)):
            n = rng.poisson(1.3 * rng.gamma(s, 1 / s, 60000))
            k = rng.binomial(n, rng.beta(0.45 * c, 0.55 * c, len(n)))
            got_s, got_c = spread(n, k, np.ones(len(n)))
            self.assertAlmostEqual(got_s / s, 1, delta=0.2)
            self.assertAlmostEqual(got_c / c, 1, delta=0.2)

    def test_same_input_same_answer(self):
        one = "Model.run(d, r, {react: 0.2, yours: 1})"
        a, b = js(f"[{one}, {one}]", d=country("AT"), r=rule())
        self.assertEqual(a, b)

    def test_range_holds_the_estimate(self):
        for code in ("AT", "HR", "PT"):
            lo, hi = js("Model.range(d, r, g, function (x) { return x.full; })", d=country(code), r=rule(), g={"react": 0.2, "yours": 1})
            mid = js("Model.run(d, r, g)", d=country(code), r=rule(), g={"react": 0.2, "yours": 1})["full"]
            self.assertTrue(lo < mid < hi, (code, lo, mid, hi))

    def test_random_draws(self):
        means = js("(function () { var u = Model.random(3), p = 0, b = 0, g = 0, n = 60000; for (var i = 0; i < n; i++) {"
                   "p += Model.poisson(12.5, u()); b += Model.binomial(20, 0.3, u()); g += Model.gamma(0.7, u); } return [p / n, b / n, g / n]; })()")
        for got, want in zip(means, (12.5, 6, 0.7)):
            self.assertAlmostEqual(got, want, delta=0.06)

    def test_a_banks_own_count(self):
        """The simulated groups as the count change nothing, another count shifts only the weights."""
        groups = ("(function () { var r = Model.run(d, r0, {react: 0.2, yours: 1}), size = Model.GROUPS.map(function (g) { var t = 0;"
                  "r.bins.forEach(function (b, k) { if (k >= g[0] && k <= g[1]) t += b.full + b.room; }); return t; });"
                  "return [r, Model.counted(r, size), size, Model.counted(r, [0, 0, 0, 5, 5]), Model.counted(r, [700, 300, 0, 0, 0]), Model.counted(r, [0, 0, 0, 0, 0])]; })()")
        for r in (rule(), rule(type="own", amount=1)):
            plain, same, size, heavy, light, empty = js(groups, d=country("AT"), r0=r)
            for key in ("full", "habits", "paid", "extra", "cardBefore", "costPerExtra", "months"):
                self.assertAlmostEqual(plain[key], same[key], places=9)
            self.assertLessEqual(abs(plain["perGroup"] - same["perGroup"]), 1)
            self.assertGreater(heavy["cardBefore"], plain["cardBefore"])
            self.assertLess(light["cardBefore"], 2)
            self.assertIsNone(empty)
        flat = js(groups, d=country("AT"), r0=rule())
        self.assertAlmostEqual(flat[3]["habits"], 1.0, places=9)  # with more than 10 payments everyone has the full bonus of 1 euro
        self.assertEqual(flat[4]["full"], 0)
        self.assertAlmostEqual(flat[3]["full"], 1, places=9)

    def test_group_size_formula(self):
        o = js("Model.run(d, r, {react: 0.2, yours: 1})", d=country("AT"), r=rule())
        after = o["cardBefore"] + o["extra"]
        sd = math.sqrt(2 * o["perGroup"]) and o["extra"] * math.sqrt(o["perGroup"] / 2) / 2.8016
        self.assertTrue(0.6 * after < sd < 1.0 * after)  # card use varies about as much as its mean


class Page(unittest.TestCase):
    html = (PUBLIC / "index.html").read_text()

    def test_first_screen_matches_the_model(self):
        full = js("Model.run(d, r, {react: 0.2, yours: 1})", d=country("AT"), r=rule())["full"]
        self.assertIn(f"<h2 id=\"headline\">{round(100 * full)} of 100 customers in Austria", self.html)

    def test_offers_match_the_model_and_the_text(self):
        saved = json.loads((PUBLIC / "data" / "evidence.json").read_text())
        self.assertEqual(saved, json.loads(json.dumps(evidence.results())))
        goals = saved["goals"]
        names = {"UniCredit with ZSE": "UniCredit", "BforBank Basic": "BforBank"}
        middle = {k: round(100 * sorted(o[k] for o in goals)[len(goals) // 2]) for k in ("main", "second")}
        banks, countries = {names.get(o["bank"], o["bank"]) for o in goals}, {o["country"] for o in goals}
        self.assertEqual((len(goals), len(banks), len(countries)), (19, 17, 8))
        for text in ("19 bank offers in eight euro countries", "What 17 banks ask for", f"{middle['main']} of 100 cardholders already pay by card that often", f"the median is {middle['second']}.", "Ten of them ask for three a month or fewer"):
            self.assertIn(text, self.html)
        self.assertEqual([o["goal"] for o in goals], sorted((o["goal"] for o in goals), reverse=True))  # the table groups neighbours
        self.assertTrue(all(o["main"] > 0.5 for o in goals))
        self.assertEqual(sum(o["goal"] <= 3 for o in goals), 10)
        for o in goals:
            self.assertRegex(o["url"], r"^https?://")

    def test_spread_text_matches_the_table(self):
        rows = json.loads((PUBLIC / "data" / "evidence.json").read_text())["spread"]
        swiss, all_habit, half = (round(sum(r[i] for r in rows[2:])) for i in (1, 2, 3))
        for i in (1, 2, 3):
            self.assertAlmostEqual(sum(r[i] for r in rows), 100, delta=0.3)
        self.assertIn(f"In the study {swiss} of 100 made more than ten payments a month. My simulation says {all_habit}, and {half} if only half", self.html)
        self.assertTrue(all_habit < swiss < half)

    def test_sentences_match_the_tables(self):
        """Runs app.js on a small stand-in for the page and compares what it writes with the model."""
        files = {f"data/{n}.json": (PUBLIC / "data" / f"{n}.json").read_text() for n in ("index", "evidence", "AT", "HR", "ES", "DE")}
        code = (f"var files = {json.dumps(files)};\n" + (ROOT / "tests" / "page_stub.js").read_text() + (PUBLIC / "model.js").read_text()
                + "".join(f"document.getElementById('{k}').value = '{v}';\n" for k, v in re.findall(r'<input id="(react|yours)"[^>]* value="(\d+)"', self.html) + [("plan-use", "1"), ("plan-most", "5"), ("plan-step", "3"), ("plan-react", "20"), ("plan-bonus", "1"), ("fits-most", "5")])
                + (PUBLIC / "app.js").read_text() + """
var show = typeof console !== 'undefined' && console.log && typeof print === 'undefined' ? console.log : print, out = [];
function wait(n) { return n ? Promise.resolve().then(function () { return wait(n - 1); }) : Promise.resolve(); }
function take(name) { settle(); out.push({ name: name, headline: seen("headline"), rules: seen("rules"), says: seen("compare-says"), assumed: seen("assumptions"), range: seen("range"), note: seen("preset-note"), offers: seen("offers"), warn: seen("warn"), fits: seen("fits"), there: document.getElementById("fits").children.map(function (r) { return r.children.map(function (c) { return c.children.length ? c.children[0].textContent : ""; }); }), picks: document.getElementById("fits").children.map(function (r) { return r.children.map(function (c) { return c.className; }); }), austriaHidden: document.getElementById("austria-says").hidden }); }
wait(50).then(function () { take("austria"); buttons[1].onclick(); return wait(50); })
  .then(function () { take("second"); buttons[2].onclick(); return wait(50); })
  .then(function () { take("personal"); location.hash = "#country=HR&type=reach&amount=5&goal=8&size=0&place=5"; listeners.hashchange(); return wait(50); })
  .then(function () { take("link"); out[3].place = document.getElementById("place").value;
    document.getElementById("offers").children[2].children[1].children[0].onclick(); return wait(50); })
  .then(function () { take("offer"); location.hash = "#country=AT&type=reach&amount=1&goal=5&size=0&place=all&count=5-5-0-0-0"; listeners.hashchange(); return wait(50); })
  .then(function () { take("count"); location.hash = "#country=DE&type=reach&amount=1&goal=5&size=0&place=all"; listeners.hashchange(); return wait(50); })
  .then(function () { take("germany"); out.push({ name: "plan", says: seen("plan-says"), rows: seen("plan-rows"), size: seen("plan-size") }); location.hash = "#plan=DE_0.3_5_3_20_b0.5"; listeners.hashchange(); return wait(50); })
  .then(function () { settle(); out.push({ name: "start", says: seen("plan-says"), size: seen("plan-size") }); show(JSON.stringify(out)); });""")
        views = {v["name"]: v for v in run_script(code)}
        offer, count, german, plan, start = (views.pop(k) for k in ("offer", "count", "germany", "plan", "start"))
        already = german["headline"].split()[0]
        self.assertEqual([p.index("pick") for p in zip(*german["picks"]) if "pick" in p], [1, 5, 5])
        self.assertEqual(german["there"][1][3], already + " there")  # the table uses the same model
        model = js("Model.plan(d, {yours: 1}, {most: 5})", d=country("DE"))
        for shown, k in zip(plan["rows"][5:], ("own", "percent", "sorted")):
            self.assertEqual(shown[2:], [hundred(model[k]["can"]), hundred(model[k]["there"]), str(round(100 * model[k]["moved"])), f"€{(model[k]['there'] + 0.2 * model[k]['can']) / (0.2 * model[k]['moved']):.2f}"])
        self.assertEqual(plan["rows"][7][0], "One goal per group, " + ", ".join(str(g["goal"]) for g in model["groups"]))
        self.assertEqual(plan["rows"][8][0], f"One goal for everybody, {model['one']}")
        cost = [(sum(g["own"]["there"] + 0.2 * g["own"]["can"] for g in part) / (0.2 * sum(g["own"]["moved"] for g in part))) for part in (model["groups"][:3], model["groups"][3:])]
        self.assertEqual(plan["says"], f"If 20 of 100 customers within reach react to a bonus of €1, a new payment costs €{cost[0]:.2f} from customers with up to ten payments a month and €{cost[1]:.2f} above ten.")
        self.assertIn(f"a new payment on a German main card costs €{cost[0]:.2f} up to ten payments a month and €{cost[1]:.2f} above ten.", (ROOT / "README.md").read_text())
        run = js("Model.run(d, r, {react: 0.2, yours: 1})", d=country("DE"), r=rule(type="own", amount=1, minSize=0))
        interchange = run["costPerExtra"] / run["months"]
        self.assertAlmostEqual(interchange, 0.05, delta=0.005)
        self.assertAlmostEqual(cost[0] / interchange, 20, delta=1)
        self.assertIn(f"this bonus is too high. It could be €{int(100 * model['year'] / cost[0]) / 100:.2f} at most", plan["size"])
        self.assertIn("a bonus of €0.50, a new payment costs €0.28 from customers with up to ten", start["says"])
        self.assertIn("a test needs about 1,700 of them in each group.", start["size"])
        self.assertFalse(views["austria"]["austriaHidden"])
        self.assertTrue(german["austriaHidden"] and views["personal"]["austriaHidden"])
        self.assertEqual(german["headline"], f"{already} of 100 customers in Germany would earn this bonus without changing anything.")
        self.assertIn("is an estimate", german["warn"])
        self.assertIn("one of the other 17 countries", german["range"])
        self.assertEqual(offer["headline"], "85 of 100 cardholders in Spain already make 8 card payments a month.")
        self.assertIn("no other condition", offer["note"])
        table = {str(r[0]): r for r in offer["offers"]}
        self.assertEqual(table["8"][3:], ["85", "39"])
        self.assertIn("B100", offer["note"])
        self.assertTrue(count["headline"].startswith("None of 100 customers of this bank"), count["headline"])
        self.assertIn("bank\u2019s own count", count["range"])
        self.assertEqual(views.pop("link")["place"], "all")  # the form does not offer the sixth group, "other"
        self.assertEqual(len(re.findall(r'<option value="[0-4]"', self.html.split('id="place"')[1].split("</select>")[0])), 5)
        self.assertEqual(set(views), {"austria", "second", "personal"})
        for name, v in views.items():
            current, personal = v["rules"][0], [r for r in v["rules"] if "own usual month" in r[0]][-1]
            self.assertTrue(v["headline"].startswith(current[1]), v["headline"])
            self.assertEqual(v["assumed"][0][1], current[1])
            quoted = re.search(r"this bonus costs €([\d.]+) per customer and a personal goal €([\d.]+)\.", v["says"])
            if name == "personal":
                self.assertIsNone(quoted, "a personal goal is not compared with itself")
            else:
                self.assertEqual(["€" + x for x in quoted.groups()], [current[2], personal[2]])
        self.assertEqual(views["austria"]["rules"][0][1:], ["58", "€0.76", "35", "€2.27"])

    def test_estimate_for_germany(self):
        """Its payments add up to the Bundesbank's totals, and the saved file is the one the code makes."""
        codes = [c for c in INDEX["countries"] if c != "DE"]
        saved = country("DE")
        self.assertEqual(saved, json.loads(json.dumps(germany.results(codes, INDEX["places"]))))
        self.assertEqual(len(saved["copies"]), 17)
        card, cash = (sum(v[i] for v in germany.per_day().values()) for i in (0, 1))
        for x in [saved] + saved["copies"]:
            self.assertAlmostEqual(np.sum(x["card"]), card, places=3)
            self.assertAlmostEqual(np.sum(x["cash"]), cash, places=3)
        # Table 4.2.1 as a second way to the same number. It also holds cards used online and phones used between people.
        rough = 18497 * (0.262 - 0.005 + 0.047 + 0.102) / germany.DAYS
        self.assertTrue(0.92 < card / rough < 1)
        self.assertTrue(0.7 < INDEX["germany"]["diary"] / INDEX["germany"]["official"] < 1)

    def test_which_goal_fits_which_card(self):
        """The table agrees with a second simulation, and the frames are where the text says."""
        table = fits()
        self.assertEqual(len(table), 19)
        for code, c in table.items():
            best = [FIT_ROWS[max(range(6), key=lambda i: c["can"][i][use])] for use in range(3)]
            self.assertEqual(best[1:], ["own", "own"], code)
            self.assertGreater(c["can"][1][0], max(x[0] for x in c["can"]) - 0.03, code)  # quiet cards: one low goal is enough
        german = table["DE"]
        for use, share in enumerate((0.1, 0.3, 1)):
            for i, g in enumerate(FIT_ROWS):
                b = second_opinion(country("DE"), rule(type="own" if g == "own" else "reach", amount=1, goal=0 if g == "own" else g, minSize=0), 1, share)
                self.assertAlmostEqual(german["there"][i][use], b["full"], delta=0.01, msg=(g, share))
                self.assertAlmostEqual(german["can"][i][use], b["paid"] - b["full"], delta=0.012, msg=(g, share))
        readme = [[c.strip(" ").replace("*", "") for c in line.strip("|").split("|")] for line in (ROOT / "README.md").read_text().splitlines() if line.startswith("| ")][1:]
        self.assertEqual([x[1:] for x in readme], [[f"{hundred(a)} ({hundred(b)})" for a, b in zip(*x)] for x in zip(german["can"], german["there"])])
        self.assertTrue(1 <= german["average"][0] <= 2 and 3 <= german["average"][1] <= 10 and 11 <= german["average"][2] <= 20)  # Visa's groups
        self.assertIn(f"{round(30 * german['there'][2][2])} would already make ten payments a month and not {round(100 * german['there'][2][1])}", self.html)

    def test_three_more_than_usual(self):
        """The advice on the page, for second and main cards in every country. Single goals run from 1 to 40."""
        code = "[0.3, 1].map(function (y) { return [1, 0.5].map(function (l) { var p = Model.plan(d, {yours: y}, {lasting: l}); return [p.own, p.fixed[p.one], p.percent, p.sorted]; }); })"
        lost, german = [[], []], []
        for c in INDEX["countries"]:
            for use, (full, half) in enumerate(js(code, d=country(c))):
                own, one, percent, five = full
                self.assertGreater(own["can"], one["can"], c)
                self.assertGreater(own["can"], percent["can"], c)
                self.assertGreater(own["moved"], percent["moved"], c)
                self.assertLess(own["there"], five["there"], c)
                self.assertLess(five["can"] - own["can"], 0.04, c)  # "about as many"
                self.assertEqual(own["there"] > percent["there"], bool(use), c)  # more habits only on main cards
                if half[0]["can"] <= half[1]["can"]:
                    lost[use].append(c)
                if c == "DE":
                    german.append([hundred(x[k]) for x, k in ((own, "can"), (one, "can"), (five, "there"), (own, "there"))])
        second, main = german
        self.assertIn(f"In Germany it is {second[0]} against {second[1]} of 100 on second cards and {main[0]} against {main[1]} on main cards.", self.html)
        self.assertIn(f"in Germany {main[2]} instead of {main[3]} of 100 on main cards and {second[2]} instead of {second[3]} on second cards.", self.html)
        self.assertEqual((len(lost[0]), len(lost[1]), "DE" in lost[0], "DE" in lost[1]), (6, 1, True, False))
        for text in (self.html, (ROOT / "README.md").read_text()):
            self.assertIn("in 6 of 19 countries on second cards, Germany among them, and in one on main cards.", text)

    def test_ten_payments_a_month(self):
        """Who should get the goal. Groups 0 to 2 made up to ten payments a month, groups 3 and 4 more."""
        def halves(c, use, **options):
            groups = js("Model.plan(d, {yours: y}, o).groups", d=country(c), y=use, o=options)
            return [{k: sum(g["share"] if k == "share" else g["own"][k] for g in part) for k in ("share", "can", "there", "moved")} for part in (groups[:3], groups[3:])]
        cost = lambda x: (x["there"] + 0.2 * x["can"]) / (0.2 * x["moved"])
        for c in INDEX["countries"]:
            few, many = halves(c, 1)
            self.assertGreater(many["there"], many["can"], c)
            self.assertLess(cost(few), cost(many), c)
        few, many = [{k: hundred(v) for k, v in x.items()} for x in halves("DE", 1)]
        texts = self.html, (ROOT / "README.md").read_text()
        for text in texts:
            self.assertIn(f"{few['share']} of 100", text)
            self.assertIn(f"Of these {few['share']}, {few['can']} could still get there and {few['there']} would get the bonus without changing anything.", text)
            self.assertIn(f"{many['can']} of {many['share']} could get there and {many['there']} would get the bonus anyway.", text)
        self.assertIn(f"nearly everybody, {hundred(halves('DE', 0.3)[0]['share'])} of 100 customers", self.html)
        half = halves("DE", 1, lasting=0.5)[1]
        for text in texts:
            self.assertIn(f"Above it {hundred(half['can'])} of 100 German main card customers could still get there and {hundred(half['there'])} would get the bonus anyway.", text)

    def test_three_or_ten_payments_within_reach(self):
        """The caveat on German second cards, and why not two more."""
        for most, ahead in ((3, True), (5, False), (10, True)):
            p = js("Model.plan(d, {yours: 0.3}, {most: most})", d=country("DE"), most=most)
            self.assertEqual(p["fixed"][p["one"]]["can"] > p["own"]["can"], ahead, most)
        for use, text in ((1, "{} instead of {} per 100 customers on main cards"), (0.3, "{} instead of {} on second cards")):
            two, three, four = (js("Model.plan(d, {yours: y}, {step: k}).own", d=country("DE"), k=k, y=use) for k in (2, 3, 4))
            self.assertTrue(-0.005 < two["can"] - three["can"] < 0.03, use)
            self.assertLess(four["moved"], three["moved"], use)
            self.assertIn(text.format(round(100 * two["moved"]), round(100 * three["moved"])), self.html)

    def test_weaker_reaction_needs_larger_groups(self):
        """Half as many reactions, about four times as many customers per group."""
        rules = [rule(type="own", amount=1), rule(amount=0.1)]
        small, large = (js("rules.map(function (r) { return Model.run(d, r, {react: x, yours: 1}).perGroup; })", d=country("AT"), rules=rules, x=x) for x in (0.1, 0.2))
        for a, b in zip(small, large):
            self.assertTrue(3.5 < a / b < 4.5, (a, b))

    def test_which_step_brings_the_most_payments(self):
        code = "[0.3, 1].map(function (y) { var best = [0]; for (var k = 1; k <= 9; k++) { var x = Model.plan(d, {yours: y}, {most: most, step: k, n: 8000}).own.moved; if (x > best[0]) best = [x, k]; } return best[1]; })"
        for most, step in ((3, 2), (5, 3), (7, 5)):
            wins = [sum(x) for x in zip(*([b == step for b in js(code, d=country(c), most=most)] for c in INDEX["countries"]))]
            self.assertGreater(min(wins), 9, (most, wins))

    def test_plan_agrees_with_the_other_simulations(self):
        """One goal per customer group. The totals come from the same customers as run(), the groups from numpy as well."""
        for share in (0.3, 1):
            plan = js("Model.plan(d, {yours: y}, {most: 5})", d=country("DE"), y=share)
            a = js("Model.run(d, r, {react: 1, yours: y}, {most: 5})", d=country("DE"), r=rule(type="own", amount=1, minSize=0), y=share)
            self.assertAlmostEqual(plan["own"]["there"], a["full"], places=9)
            self.assertAlmostEqual(plan["own"]["can"], a["paid"] - a["full"], places=9)
            self.assertAlmostEqual(plan["own"]["moved"], a["extra"], places=9)
            mine, other, before = second_opinion(country("DE"), rule(type="own", amount=1, minSize=0), 1, share, groups=True)
            group = np.searchsorted([0, 2, 10, 20], np.floor(before + 0.5))
            for g, x in enumerate(plan["groups"]):
                mask, goal = group == g, x["goal"]
                self.assertAlmostEqual(x["share"], mask.mean(), delta=0.012, msg=(share, g))
                for kind, goal in (("fixed", np.full(len(mine), goal)), ("own", np.ceil(before + 3 - 1e-9))):
                    can = mask & (mine < goal) & (goal - mine <= np.minimum(other, 5))
                    self.assertAlmostEqual(x[kind]["there"], (mask & (mine >= goal)).mean(), delta=0.012, msg=(share, g))
                    self.assertAlmostEqual(x[kind]["can"], can.mean(), delta=0.012, msg=(share, g))
                    self.assertAlmostEqual(x[kind]["moved"], ((goal - mine) * can).mean(), delta=0.045, msg=(share, g))

    def test_plan_with_a_banks_own_customers(self):
        paper, same, busy = js("[null, [13, 59, 332, 330, 266], [0, 0, 0, 0, 7]].map(function (count) { return Model.plan(d, {yours: 1}, {most: 5}, count); })", d=country("DE"))
        self.assertAlmostEqual(paper["sorted"]["can"], same["sorted"]["can"], delta=0.002)
        self.assertAlmostEqual(paper["own"]["there"], same["own"]["there"], delta=0.002)
        self.assertEqual([g["goal"] for g in paper["groups"]], [g["goal"] for g in busy["groups"]])
        self.assertAlmostEqual(busy["sorted"]["can"], paper["groups"][4]["fixed"]["can"] / paper["groups"][4]["share"], places=9)
        self.assertIsNone(js("Model.plan(d, {yours: 1}, {most: 5}, [0, 0, 0, 0, 0])", d=country("DE")))

    def test_size_and_pass_mark_of_the_test(self):
        """The numbers in "How I would test it with a bank", with a second calculation in numpy."""
        readme, found = (ROOT / "README.md").read_text(), {}
        for card in (0.3, 1):
            mine, other, before = second_opinion(country("DE"), rule(type="own", amount=1, minSize=0), 1, card, groups=True)
            low = np.floor(before + 0.5) <= 10
            mine, other, goal = mine[low], other[low], np.ceil(before[low] + 3 - 1e-9)
            can = (mine < goal) & (goal - mine <= np.minimum(other, 5))
            for react in (0.2, 0.1, 0.05):
                cost, size, year = js("(function () { var p = Model.plan(d, {yours: y}), few = p.groups.slice(0, 3), t = {there: 0, can: 0, moved: 0}; few.forEach(function (x) { for (var k in t) t[k] += x.own[k]; });"
                                      "return [0.5 * (t.there + r * t.can) / (r * t.moved), Model.testSize(few, r, 0.5, p.year), p.year]; })()", d=country("DE"), y=card, r=react)
                found[card, react] = round(100 * cost), size
                self.assertEqual(round(100 * year), 64)
                moves = can & (np.random.default_rng(3).random(len(mine)) < react)
                after, paid = np.where(moves, goal, mine), (mine >= goal) | moves
                gain = year * react * ((goal - mine) * can).mean() - 0.5 * ((mine >= goal).mean() + react * can.mean())
                if gain <= 0:
                    self.assertIsNone(size)
                else:
                    again = 2.486465 ** 2 * ((year * after - 0.5 * paid).var() + (year * mine).var()) / gain ** 2
                    self.assertAlmostEqual(size / again, 1, delta=0.08)
        self.assertEqual([found[k][0] for k in ((0.3, 0.2), (0.3, 0.1), (0.3, 0.05), (1, 0.2), (1, 0.1))], [28, 40, 65, 52, 88])
        sizes = [round(found[k][1], d) for k, d in (((0.3, 0.2), -2), ((0.3, 0.1), -3))]
        self.assertEqual(sizes, [1700, 16000])
        self.assertGreater(found[1, 0.2][1], 60_000)
        for n in sizes:
            self.assertIn(f"about {n:,}", self.html)
        for text in ("28 cents per new payment", "64 cents at most", "40 cents", "about 1,700", "more than 60,000"):
            self.assertIn(text, self.html)
            self.assertIn(text, readme)
        for text in ("leads to 52 cents, or 88 if only 10 react", "only about 5 of 100 customers within reach react, because a new payment then costs 65 cents"):
            self.assertIn(text, self.html)

    def test_offers_that_have_ended(self):
        notes = [o["note"] for o in json.loads((PUBLIC / "data" / "evidence.json").read_text())["goals"]]
        ended = [n for n in notes if re.search(r"until \d+ December 2026|ended on 28 November 2026|ends on 1 January 2027", n)]
        self.assertEqual(len(ended), 6)
        self.assertIn("Six of them run only until 1 January 2027 or ended before.", self.html)

    def test_austrian_example_in_the_text(self):
        flat, own = js("[a, b].map(function (r) { return Model.run(d, r, {react: 0.2, yours: 1}); })", d=country("AT"), a=rule(), b=rule(type="own", amount=1))
        self.assertIn(f"{round(100 * own['extra'])} instead of {round(100 * flat['extra'])} per 100 customers", self.html)

    def test_numbers_in_the_letter_and_readme(self):
        """Bonus before anyone changes, and which part of it goes to people with 1 to 2 and with more than 10 payments."""
        o = js("[Model.run(d, a, g), Model.run(d, b, g)].map(function (x) { var few = 0, many = 0; x.bins.forEach(function (c, i) {"
               "if (c && i > 10) many += c.paid; if (c && i > 0 && i < 3) few += c.paid; }); return [x.habits, few / x.n / x.habits, many / x.n / x.habits]; })",
               d=country("AT"), a=rule(), b=rule(type="own", amount=1), g={"react": 0.2, "yours": 1})
        self.assertEqual([round(o[0][0], 2), round(o[1][0], 2), round(100 * o[0][1])], [0.76, 0.23, 2])
        self.assertGreater(o[0][2], 0.70)
        readme = (ROOT / "README.md").read_text()
        for text in ("58 of 100", "€0.76", "€0.23"):
            self.assertIn(text, readme)

    def test_fixed_numbers_match_the_data(self):
        first = json.loads((ROOT / "data" / "first_idea.json").read_text())
        self.assertGreater(first["fallVsCashLevel"], first["fallVsTarget"])
        self.assertLess(abs(first["targetOnceLevelIsKnown"]), 0.25)
        self.assertEqual(sum(1 for c in INDEX["countries"].values() if not c.get("estimate")), 18)
        self.assertIn("18 countries", self.html)
        self.assertEqual(round(100 * (1469.0 / 1351.5 - 1), 1), 8.7)
        self.assertIn("8.7%", self.html)
        self.assertLess(abs(INDEX["austria"]["diary"] - INDEX["austria"]["official"]), 1.5)

    def test_page_is_marked_private_and_self_contained(self):
        self.assertIn('name="robots" content="noindex"', self.html)
        self.assertEqual(re.findall(r'<(?:script|img)[^>]+src="https?:', self.html), [])
        self.assertNotRegex(self.html, r"<[a-z]+[^>]* style=")

    def test_every_linked_file_exists(self):
        for name in re.findall(r'(?:src|href)="([a-z][\w./-]*\.(?:css|js|svg|woff2))"', self.html) + ["og.png"]:
            self.assertTrue((PUBLIC / name).exists(), name)

    def test_no_personal_contact_data(self):
        text = "".join(p.read_text(errors="ignore") for p in ROOT.rglob("*") if p.is_file()
                       and p.suffix in {".html", ".js", ".md", ".py", ".json", ".css", ".jsonc", ".txt"} and not {".cache", ".venv", ".wrangler"} & set(p.parts))
        self.assertNotRegex(text, r"[\w.]+@(gmx|gmail)|\+49[ \d]{6,}")


if __name__ == "__main__":
    unittest.main()
