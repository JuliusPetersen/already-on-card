"""Checks for the page. Run with: python -m unittest discover tests

The browser model runs here in JavaScriptCore (macOS) or Node. A second simulation, written
separately in numpy, has to give the same results.
"""
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "public"
JSC = "/System/Library/Frameworks/JavaScriptCore.framework/Versions/A/Helpers/jsc"
INDEX = json.loads((PUBLIC / "data" / "index.json").read_text())
ALL = [True] * len(INDEX["places"])


def country(code):
    return json.loads((PUBLIC / "data" / f"{code}.json").read_text())


def js(expression, **values):
    engine = shutil.which("node") or JSC
    names = "".join(f"var {k} = {json.dumps(v)};\n" for k, v in values.items())
    code = (PUBLIC / "model.js").read_text() + names + (
        "var show = typeof print === 'undefined' ? console.log : print;\nshow(JSON.stringify(" + expression + "));")
    with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
        f.write(code)
    out = subprocess.run([engine, f.name], capture_output=True, text=True, timeout=100)
    Path(f.name).unlink()
    if out.returncode:
        raise AssertionError(out.stdout + out.stderr)
    return json.loads(out.stdout)


def rule(**k):
    return {"type": "each", "amount": 0.1, "from": 1, "to": 10, "goal": 10, "plus": 0.3, "minSize": 2, "places": ALL, **k}


def second_opinion(data, r, react, yours=1.0, swing=0.3, n=400_000, seed=5):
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
        move = np.minimum(np.minimum(gap, other), 10)
        move = np.where(mine + move >= r["from"], move, 0)
        pay = lambda c: r["amount"] * np.clip(np.minimum(c, r["to"]) - r["from"] + 1, 0, None)
    else:
        goal = np.full(n, r["goal"])
        if r["type"] == "own":
            before = rng.poisson(3 * month * habit * yours / np.maximum(0.2, rng.gamma(1 / swing**2, swing**2, n))) / 3
            goal = np.maximum(4, np.ceil(before * (1 + r["plus"]) - 1e-9))
        gap = np.maximum(goal - mine, 0)
        move = np.where(gap <= np.minimum(other, 10), gap, 0)
        pay = lambda c: r["amount"] * (c >= goal)
    move = np.where(rng.random(n) < react, move, 0)
    return {"full": (gap == 0).mean(), "habits": pay(mine).mean(), "paid": pay(mine + move).mean(), "extra": move.mean()}


class Model(unittest.TestCase):
    def test_agrees_with_second_simulation(self):
        cases = [("AT", rule(), 0.2, 1), ("AT", rule(**{"from": 11, "to": 20}), 0.2, 1), ("AT", rule(type="own", amount=1), 0.2, 1),
                 ("HR", rule(type="reach", amount=10, minSize=0), 0.2, 1), ("FI", rule(type="reach", goal=25, minSize=0), 0.4, 0.7),
                 ("SI", rule(type="own", amount=2, plus=0.6, minSize=1), 0.3, 0.8),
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
        sys.path.insert(0, str(ROOT / "pipeline"))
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

    def test_group_size_formula(self):
        o = js("Model.run(d, r, {react: 0.2, yours: 1})", d=country("AT"), r=rule())
        after = o["cardBefore"] + o["extra"]
        sd = math.sqrt(2 * o["perGroup"]) and o["extra"] * math.sqrt(o["perGroup"] / 2) / 2.8016
        self.assertTrue(0.6 * after < sd < 1.0 * after)  # card use varies about as much as its mean


class Page(unittest.TestCase):
    html = (PUBLIC / "index.html").read_text()

    def test_first_screen_matches_the_model(self):
        full = js("Model.run(d, r, {react: 0.2, yours: 1})", d=country("AT"), r=rule())["full"]
        self.assertIn(f"<h1 id=\"headline\">{round(100 * full)} of 100 customers in Austria", self.html)

    def test_sentences_match_the_tables(self):
        """Runs app.js on a small stand-in for the page and compares what it writes with the model."""
        files = {f"data/{n}.json": (PUBLIC / "data" / f"{n}.json").read_text() for n in ("index", "AT", "HR")}
        code = (f"var files = {json.dumps(files)};\n" + (ROOT / "tests" / "page_stub.js").read_text() + (PUBLIC / "model.js").read_text()
                + "".join(f"document.getElementById('{k}').value = '{v}';\n" for k, v in re.findall(r'<input id="(react|yours)"[^>]* value="(\d+)"', self.html))
                + (PUBLIC / "app.js").read_text() + """
var show = typeof console !== 'undefined' && console.log && typeof print === 'undefined' ? console.log : print, out = [];
function wait(n) { return n ? Promise.resolve().then(function () { return wait(n - 1); }) : Promise.resolve(); }
function take(name) { settle(); out.push({ name: name, headline: seen("headline"), rules: seen("rules"), says: seen("compare-says"), assumed: seen("assumptions") }); }
wait(50).then(function () { take("austria"); buttons[1].onclick(); return wait(50); })
  .then(function () { take("croatia"); buttons[2].onclick(); return wait(50); })
  .then(function () { take("personal"); location.hash = "#country=HR&type=reach&amount=5&goal=8&size=0&place=5"; listeners.hashchange(); return wait(50); })
  .then(function () { take("link"); out[3].place = document.getElementById("place").value; show(JSON.stringify(out)); });""")
        with tempfile.NamedTemporaryFile("w", suffix=".js", delete=False) as f:
            f.write(code)
        run = subprocess.run([shutil.which("node") or JSC, f.name], capture_output=True, text=True, timeout=100)
        Path(f.name).unlink()
        self.assertEqual(run.returncode, 0, run.stdout[-500:] + run.stderr[-500:])
        views = {v["name"]: v for v in json.loads(run.stdout)}
        self.assertEqual(views.pop("link")["place"], "all")  # the form does not offer the sixth group, "other"
        self.assertEqual(len(re.findall(r'<option value="[0-4]"', self.html.split('id="place"')[1].split("</select>")[0])), 5)
        self.assertEqual(set(views), {"austria", "croatia", "personal"})
        for name, v in views.items():
            current, personal = v["rules"][0], [r for r in v["rules"] if "above" in r[0]][-1]
            self.assertTrue(v["headline"].startswith(current[1]), v["headline"])
            self.assertEqual(v["assumed"][0][1], current[1])
            quoted = re.search(r"Habits alone cost €([\d.]+) .* and €([\d.]+) under a personal goal", v["says"])
            if name == "personal":
                self.assertIsNone(quoted, "a personal goal is not compared with itself")
            else:
                self.assertEqual(["€" + x for x in quoted.groups()], [current[2], personal[2]])
        self.assertEqual(views["austria"]["rules"][0][1:], ["58", "€0.76", "48", "€1.68"])

    def test_numbers_in_the_letter_and_readme(self):
        """Bonus before anyone changes, and which part of it goes to people with 1 to 2 and with more than 10 payments."""
        o = js("[Model.run(d, a, g), Model.run(d, b, g)].map(function (x) { var few = 0, many = 0; x.bins.forEach(function (c, i) {"
               "if (c && i > 10) many += c.paid; if (c && i > 0 && i < 3) few += c.paid; }); return [x.habits, few / x.n / x.habits, many / x.n / x.habits]; })",
               d=country("AT"), a=rule(), b=rule(type="own", amount=1), g={"react": 0.2, "yours": 1})
        self.assertEqual([round(o[0][0], 2), round(o[1][0], 2), round(100 * o[0][1])], [0.76, 0.21, 2])
        self.assertGreater(o[0][2], 0.70)
        readme = (ROOT / "README.md").read_text()
        for text in ("58 of 100", "€0.76", "€0.21"):
            self.assertIn(text, readme)

    def test_fixed_numbers_match_the_data(self):
        first = json.loads((ROOT / "data" / "first_idea.json").read_text())
        self.assertGreater(first["fallVsCashLevel"], first["fallVsTarget"])
        self.assertLess(abs(first["targetOnceLevelIsKnown"]), 0.25)
        self.assertEqual(len(INDEX["countries"]), 18)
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
                       and p.suffix in {".html", ".js", ".md", ".py", ".json", ".css", ".jsonc", ".txt"} and ".cache" not in p.parts)
        self.assertNotRegex(text, r"[\w.]+@(gmx|gmail)|\+49[ \d]{6,}")


if __name__ == "__main__":
    unittest.main()
