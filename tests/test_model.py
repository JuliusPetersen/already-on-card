"""Checks for the page. Run with: python -m unittest discover tests

The browser model runs here in JavaScriptCore (macOS) or Node. A second simulation, written
separately in numpy, has to give the same results.
"""
import json
import math
import re
import shutil
import subprocess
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


def second_opinion(data, r, moves, yours=1.0, n=400_000, seed=5):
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
    goal = np.full(n, r["goal"])
    if r["type"] == "own":
        goal = np.maximum(4, np.ceil(rng.poisson(3 * month * habit * yours) / 3 * (1 + r["plus"])))
    done = mine >= (r["to"] if r["type"] == "each" else goal)
    near = (r["from"] if r["type"] == "each" else goal) - mine <= 10
    moved = np.where(~done & near, rng.binomial(other, moves), 0)
    if r["type"] == "each":
        pay = lambda c: r["amount"] * np.clip(np.minimum(c, r["to"]) - r["from"] + 1, 0, None)
    else:
        pay = lambda c: r["amount"] * (c >= goal)
    return {"full": done.mean(), "paid": pay(mine + moved).mean(), "anyway": pay(mine).mean() / pay(mine + moved).mean(),
            "extra": moved.mean()}


class Model(unittest.TestCase):
    def test_agrees_with_second_simulation(self):
        cases = [("AT", rule(), 0.05, 1), ("AT", rule(**{"from": 11, "to": 20}), 0.05, 1), ("AT", rule(type="own", amount=1), 0.05, 1),
                 ("HR", rule(type="reach", amount=10, minSize=0), 0.05, 1), ("FI", rule(type="reach", goal=25, minSize=0), 0.15, 0.7),
                 ("SI", rule(type="own", amount=2, plus=0.6, minSize=1), 0.1, 0.8),
                 ("ES", rule(places=[True] + [False] * 5, to=5), 0.2, 1)]
        for code, r, moves, yours in cases:
            with self.subTest(code=code, rule=r["type"], to=r["to"]):
                d = country(code)
                a = js("Model.run(d, r, g, {n: 200000})", d=d, r=r, g={"moves": moves, "yours": yours})
                b = second_opinion(d, r, moves, yours)
                self.assertAlmostEqual(a["full"], b["full"], delta=0.006)
                self.assertAlmostEqual(a["anyway"], b["anyway"], delta=0.012)
                self.assertAlmostEqual(a["extra"] / b["extra"], 1, delta=0.03)
                self.assertAlmostEqual(a["paid"] / b["paid"], 1, delta=0.03)

    def test_every_country_and_rule_gives_sane_numbers(self):
        for code in INDEX["countries"]:
            rules = [rule(minSize=m, type=t, places=[p is None or i == p for i in range(6)])
                     for m in (0, 2, 4) for t in ("each", "reach", "own") for p in (None, 0, 3)]
            out = js("rs.map(function (r) { return Model.run(d, r, {moves: 0.05, yours: 1}, {n: 2000}); })", d=country(code), rs=rules)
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
        out = js("[1,5,10,20,40].map(function (g) { r.goal = g; return Model.run(d, r, {moves: 0.05, yours: 1}).full; })",
                 d=country("AT"), r=rule(type="reach"))
        self.assertEqual(out, sorted(out, reverse=True))

    def test_same_input_same_answer(self):
        one = "Model.run(d, r, {moves: 0.05, yours: 1})"
        a, b = js(f"[{one}, {one}]", d=country("AT"), r=rule())
        self.assertEqual(a, b)

    def test_range_holds_the_estimate(self):
        for code in ("AT", "HR", "PT"):
            lo, hi = js("Model.range(d, r, g, function (x) { return x.full; })", d=country(code), r=rule(), g={"moves": 0.05, "yours": 1})
            mid = js("Model.run(d, r, g)", d=country(code), r=rule(), g={"moves": 0.05, "yours": 1})["full"]
            self.assertTrue(lo < mid < hi, (code, lo, mid, hi))

    def test_random_draws(self):
        means = js("(function () { var u = Model.random(3), p = 0, b = 0, g = 0, n = 60000; for (var i = 0; i < n; i++) {"
                   "p += Model.poisson(12.5, u()); b += Model.binomial(20, 0.3, u()); g += Model.gamma(0.7, u); } return [p / n, b / n, g / n]; })()")
        for got, want in zip(means, (12.5, 6, 0.7)):
            self.assertAlmostEqual(got, want, delta=0.06)

    def test_group_size_formula(self):
        o = js("Model.run(d, r, {moves: 0.05, yours: 1})", d=country("AT"), r=rule())
        after = o["cardBefore"] + o["extra"]
        sd = math.sqrt(2 * o["perGroup"]) and o["extra"] * math.sqrt(o["perGroup"] / 2) / 2.8016
        self.assertTrue(0.6 * after < sd < 1.0 * after)  # card use varies about as much as its mean


class Page(unittest.TestCase):
    html = (PUBLIC / "index.html").read_text()

    def test_first_screen_matches_the_model(self):
        full = js("Model.run(d, r, {moves: 0.05, yours: 1})", d=country("AT"), r=rule())["full"]
        self.assertIn(f"<h1 id=\"headline\" aria-live=\"polite\">{round(100 * full)} of 100 customers", self.html)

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
        for name in re.findall(r'(?:src|href)="([a-z][\w./-]*\.(?:css|js|svg|woff2))"', self.html):
            self.assertTrue((PUBLIC / name).exists(), name)

    def test_no_personal_contact_data(self):
        text = "".join(p.read_text(errors="ignore") for p in ROOT.rglob("*") if p.is_file()
                       and p.suffix in {".html", ".js", ".md", ".py", ".json", ".css", ".jsonc", ".txt"} and ".cache" not in p.parts)
        self.assertNotRegex(text, r"[\w.]+@(gmx|gmail)|\+49[ \d]{6,}")


if __name__ == "__main__":
    unittest.main()
