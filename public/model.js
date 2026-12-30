/* The bonus model. No page code in here, so the tests can run it on its own.

   A customer makes card payments and cash payments. How many, and how often by card,
   differs from person to person. We draw a month for 20,000 such customers, apply the
   bonus rule, and compare the month without the bonus to the month with it. */
var Model = (function () {
  "use strict";
  var DAYS = 30;
  var INTERCHANGE = 0.002; // EU cap for consumer debit cards
  var GOAL_FLOOR = 4; // smallest monthly goal for the own-month rule, as in the Mexican trial
  var WITHIN_REACH = 10; // our assumption: nobody chases a goal more than 10 payments away
  var Z = 1.959964 + 0.841621; // 5% two-sided, 80% power

  function random(seed) {
    var a = seed >>> 0;
    return function () {
      a = (a + 0x6d2b79f5) | 0;
      var t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function normal(rnd) {
    var u = 1 - rnd();
    return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * rnd());
  }

  function gamma(shape, rnd) {
    if (shape < 1) return gamma(shape + 1, rnd) * Math.pow(1 - rnd(), 1 / shape);
    var d = shape - 1 / 3, c = 1 / Math.sqrt(9 * d);
    for (;;) {
      var x = normal(rnd), v = Math.pow(1 + c * x, 3);
      if (v > 0 && Math.log(1 - rnd()) < 0.5 * x * x + d - d * v + d * Math.log(v)) return d * v;
    }
  }

  function poisson(mean, u) {
    if (mean <= 0) return 0;
    var k = 0, p = Math.exp(-mean), sum = p;
    while (u > sum && k < 1000) { k++; p *= mean / k; sum += p; }
    return k;
  }

  function binomial(n, q, u) {
    if (n <= 0 || q <= 0) return 0;
    if (q >= 1) return n;
    var k = 0, p = Math.pow(1 - q, n), sum = p, odds = q / (1 - q);
    while (u > sum && k < n) { p *= (n - k) / (k + 1) * odds; k++; sum += p; }
    return k;
  }

  function total(grid, rule) {
    var t = 0;
    for (var i = 0; i < grid.length; i++) {
      if (!rule.places[i]) continue;
      for (var j = rule.minSize; j < grid[i].length; j++) t += grid[i][j];
    }
    return t;
  }

  /* What counts under this rule, per cardholder and day. */
  function volume(data, rule) {
    var card = total(data.card, rule), cash = total(data.cash, rule);
    return {
      card: card, cash: cash,
      ticket: data.cashEuro && cash > 0 ? total(data.cashEuro, rule) / cash : NaN,
      payments: data.count ? total(data.count, rule) : NaN
    };
  }

  /* Draw customers whose average share of card payments is exactly `share`. */
  function customers(data, share, n, seed, alike) {
    var rnd = random(seed), pace = new Float64Array(n), odds = new Float64Array(n), i;
    var all = { places: data.card.map(function () { return true; }), minSize: 0 };
    var usual = volume(data, all), base = usual.card / (usual.card + usual.cash);
    for (i = 0; i < n; i++) {
      pace[i] = alike ? 1 : gamma(data.s, rnd) / data.s;
      var a = gamma(base * data.c, rnd), b = gamma((1 - base) * data.c, rnd);
      odds[i] = alike ? 0 : Math.log(Math.max(a, 1e-12)) - Math.log(Math.max(b, 1e-12));
    }
    var lo = -20, hi = 20, habit = new Float64Array(n);
    for (var step = 0; step < 30; step++) {
      var mid = (lo + hi) / 2, sum = 0;
      for (i = 0; i < n; i++) { habit[i] = 1 / (1 + Math.exp(-(odds[i] + mid))); sum += habit[i]; }
      if (sum / n < share) lo = mid; else hi = mid;
    }
    return { pace: pace, habit: habit };
  }

  function payout(rule, count, goal) {
    if (rule.type === "each") return rule.amount * Math.max(0, Math.min(count, rule.to) - rule.from + 1);
    return count >= goal ? rule.amount : 0;
  }

  /* rule: {type: "each"|"reach"|"own", amount, from, to, goal, plus, minSize, places}
     guess: {moves: share of the other payments that move, yours: share of card payments on your card} */
  function run(data, rule, guess, options) {
    options = options || {};
    var n = options.n || 20000, v = volume(data, rule), share = v.card / (v.card + v.cash);
    if (!(v.card + v.cash > 0)) return null;
    var who = customers(data, share, n, options.seed || 7, options.alike);
    var rnd = random((options.seed || 7) + 1);
    var full = 0, before = 0, after = 0, extra = 0, sum = 0, squares = 0, bins = [];
    for (var i = 0; i < n; i++) {
      var month = DAYS * (v.card + v.cash) * who.pace[i];
      var onCard = poisson(month * who.habit[i], rnd()), other = poisson(month * (1 - who.habit[i]), rnd());
      var uMine = rnd(), uUsual = rnd(), uMove = rnd();
      var mine = binomial(onCard, guess.yours, uMine);
      other += onCard - mine;
      var goal = rule.goal;
      if (rule.type === "own") {
        var usual = poisson(3 * month * who.habit[i] * guess.yours, uUsual) / 3; // average of the last three months
        goal = Math.max(GOAL_FLOOR, Math.ceil(usual * (1 + rule.plus)));
      }
      var done = rule.type === "each" ? mine >= rule.to : mine >= goal;
      var tries = !done && ((rule.type === "each" ? rule.from : goal) - mine <= WITHIN_REACH);
      var moved = tries ? binomial(other, guess.moves, uMove) : 0;
      before += payout(rule, mine, goal);
      after += payout(rule, mine + moved, goal);
      extra += moved;
      sum += mine + moved; squares += (mine + moved) * (mine + moved);
      if (done) full++;
      var bin = bins[mine] || (bins[mine] = { full: 0, room: 0 });
      if (done) bin.full++; else bin.room++;
    }
    var mean = sum / n, variance = squares / n - mean * mean, x = extra / n, paid = after / n;
    var earned = INTERCHANGE * v.ticket;
    return {
      full: full / n, paid: paid, anyway: paid > 0 ? before / after : NaN, extra: x,
      cardBefore: mean - x, lift: x / (mean - x), costPerExtra: paid / x, earned: earned,
      months: paid / x / earned, perGroup: x > 0 ? Math.ceil(2 * Z * Z * variance / (x * x)) : Infinity,
      bins: bins, n: n, volume: v
    };
  }

  /* 90% range from the bootstrap copies of the diaries. */
  function range(data, rule, guess, pick, options) {
    var values = data.copies.map(function (copy, i) {
      copy.cashEuro = data.cashEuro;
      var r = run(copy, rule, guess, { n: (options && options.n) || 4000, seed: 100 + i });
      return r ? pick(r) : NaN;
    }).filter(isFinite).sort(function (a, b) { return a - b; });
    if (!values.length) return null;
    return [values[Math.floor(0.05 * (values.length - 1))], values[Math.ceil(0.95 * (values.length - 1))]];
  }

  return { run: run, range: range, volume: volume, poisson: poisson, binomial: binomial, random: random, gamma: gamma, INTERCHANGE: INTERCHANGE, WITHIN_REACH: WITHIN_REACH };
})();
