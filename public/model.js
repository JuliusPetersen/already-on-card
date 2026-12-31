/* The bonus model. No page code in here, so the tests can run it on its own.

   A customer makes card payments and cash payments. How many, and how often by card,
   differs from person to person. We draw a month for 20,000 such customers, apply the
   bonus rule, and compare the month without the bonus to the month with it. */
var Model = (function () {
  "use strict";
  var DAYS = 30;
  var INTERCHANGE = 0.002; // EU cap for consumer debit cards
  var WITHIN_REACH = 5; // assumption: nobody moves more than 5 payments in a month for a bonus
  var SWING = 0.3; // assumption: one person's months differ by about 30%, beyond pure chance
  var GROUPS = [[0, 0], [1, 2], [3, 10], [11, 20], [21, Infinity]]; // customers by payments a month, as in Visa's debit paper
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
  function customers(data, share, n, seed, alike, lasting) {
    var rnd = random(seed), pace = new Float64Array(n), odds = new Float64Array(n), i;
    var all = { places: data.card.map(function () { return true; }), minSize: 0 };
    var usual = volume(data, all), base = usual.card / (usual.card + usual.cash);
    var s = data.s / lasting, c = (1 + data.c) / lasting - 1; // the variance between people shrinks to `lasting`
    for (i = 0; i < n; i++) {
      pace[i] = alike ? 1 : gamma(s, rnd) / s;
      var a = gamma(base * c, rnd), b = gamma((1 - base) * c, rnd);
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

  /* Payments a customer has to move to earn all they can. 0 means there is no reason to change. */
  function needed(rule, mine, other, goal, most) {
    var gap = (rule.type === "each" ? rule.to : goal) - mine;
    if (gap <= 0) return 0;
    if (rule.type !== "each") return gap <= Math.min(other, most) ? gap : 0;
    var move = Math.min(gap, other, most);
    return mine + move >= rule.from ? move : 0;
  }

  /* rule: {type: "each"|"reach"|"own", amount, from, to, goal, plus: payments above the own usual month, minSize, places}
     guess: {react: share of customers who do what the bonus asks, among those who can still earn more,
             yours: share of card payments made with your card}
     options: {n, seed, swing, alike: everybody has the same habits, less: share of cash payments that became card payments,
               lasting: share of the measured differences between people that is habit and not just that one diary day,
               most: the most payments anybody moves in a month} */
  function run(data, rule, guess, options) {
    options = options || {};
    var n = options.n || 20000, v = volume(data, rule), all = v.card + v.cash;
    if (!(all > 0)) return null;
    var share = (v.card + v.cash * (options.less || 0)) / all;
    var who = customers(data, share, n, options.seed || 7, options.alike, options.lasting || 1);
    var swing = options.swing === undefined ? SWING : options.swing;
    var rnd = random((options.seed || 7) + 1), swings = random((options.seed || 7) + 2);
    var bins = [];
    for (var i = 0; i < n; i++) {
      var month = DAYS * all * who.pace[i];
      var onCard = poisson(month * who.habit[i], rnd()), other = poisson(month * (1 - who.habit[i]), rnd());
      var uMine = rnd(), uUsual = rnd(), uReact = rnd();
      var mine = binomial(onCard, guess.yours, uMine);
      other += onCard - mine;
      var goal = rule.goal;
      if (rule.type === "own") {
        // this month is as drawn, so the usual month is this one without its swing; average of three months
        var usual = month / (swing ? Math.max(0.2, gamma(1 / (swing * swing), swings) * swing * swing) : 1);
        usual = poisson(3 * usual * who.habit[i] * guess.yours, uUsual) / 3;
        goal = Math.ceil(usual + rule.plus - 1e-9);
      }
      var done = mine >= (rule.type === "each" ? rule.to : goal);
      var moved = uReact < guess.react ? needed(rule, mine, other, goal, options.most || WITHIN_REACH) : 0;
      var bin = bins[mine] || (bins[mine] = { full: 0, room: 0, paid: 0, after: 0, extra: 0, squares: 0 });
      if (done) bin.full++; else bin.room++;
      bin.paid += payout(rule, mine, goal);
      bin.after += payout(rule, mine + moved, goal);
      bin.extra += moved;
      bin.squares += (mine + moved) * (mine + moved);
    }
    return summary(bins, n, v);
  }

  /* bins[k] holds the customers with k payments in a month without the bonus */
  function summary(bins, n, v) {
    var full = 0, before = 0, after = 0, extra = 0, sum = 0, squares = 0;
    bins.forEach(function (b, k) {
      full += b.full; before += b.paid; after += b.after; extra += b.extra; squares += b.squares;
      sum += k * (b.full + b.room) + b.extra;
    });
    var mean = sum / n, variance = squares / n - mean * mean, x = extra / n, paid = after / n;
    var earned = INTERCHANGE * v.ticket;
    return {
      full: full / n, habits: before / n, paid: paid, anyway: paid > 0 ? before / after : NaN, extra: x,
      cardBefore: mean - x, lift: x / (mean - x), costPerExtra: paid / x, earned: earned,
      months: paid / x / earned, perGroup: x > 0 ? Math.ceil(2 * Z * Z * variance / (x * x)) : Infinity,
      bins: bins, n: n, volume: v
    };
  }

  function groupOf(k) { for (var g = 0; k > GROUPS[g][1]; g++); return g; }

  /* The same result for a bank that has counted its own customers. `counted` is how many customers fall into
     each of GROUPS, in any unit. Every simulated customer keeps the month they have, only their weight changes. */
  function counted(r, count) {
    var size = GROUPS.map(function () { return 0; });
    r.bins.forEach(function (b, k) { size[groupOf(k)] += b.full + b.room; });
    var known = count.reduce(function (t, c, g) { return t + (size[g] ? c : 0); }, 0);
    if (!(known > 0)) return null;
    var bins = [];
    r.bins.forEach(function (b, k) {
      var g = groupOf(k), w = count[g] / known * r.n / size[g], c = bins[k] = {};
      for (var key in b) c[key] = b[key] * w;
    });
    return summary(bins, r.n, r.volume);
  }

  /* A plan for a bank that sorts its customers into GROUPS by their average of the last three months, the number a
     personal goal starts from. One pass over the same customers as run(). It counts who is already there, who could still
     get there, and how many payments that would take, for four ways to set a goal: `step` payments above the own usual
     month, 30% above it, one goal per group and one goal for everybody. The last two are the goals with the most
     customers within reach. guess: {yours}, options: {n, seed, lasting, most, step, goals: fixed goals per group},
     count: a bank's own customers per group */
  function plan(data, guess, options, count) {
    options = options || {};
    var n = options.n || 20000, seed = options.seed || 7, most = options.most || WITHIN_REACH, step = options.step || 3, top = 40;
    var v = volume(data, { places: data.card.map(function () { return true; }), minSize: 0 }), all = v.card + v.cash;
    var who = customers(data, v.card / all, n, seed, false, options.lasting || 1);
    var rnd = random(seed + 1), swings = random(seed + 2), k;
    var tally = function () { return { there: 0, can: 0, moved: 0 }; }, list = function () { var x = []; for (var i = 0; i <= top; i++) x.push(tally()); return x; };
    var add = function (to, x, w) { to.there += w * x.there; to.can += w * x.can; to.moved += w * x.moved; return to; };
    var groups = GROUPS.map(function () { return { people: 0, sum: 0, squares: 0, kept: 0, goals: 0, jump: 0, own: tally(), percent: tally(), fixed: list() }; });
    for (var i = 0; i < n; i++) {
      var month = DAYS * all * who.pace[i];
      var onCard = poisson(month * who.habit[i], rnd()), other = poisson(month * (1 - who.habit[i]), rnd());
      var uMine = rnd(), uUsual = rnd(); rnd();
      var mine = binomial(onCard, guess.yours, uMine), reach = mine + Math.min(other + onCard - mine, most);
      var usual = month / Math.max(0.2, gamma(1 / (SWING * SWING), swings) * SWING * SWING);
      usual = poisson(3 * usual * who.habit[i] * guess.yours, uUsual) / 3;
      var g = groups[groupOf(Math.round(usual))];
      var see = function (to, goal) { if (mine >= goal) to.there++; else if (goal <= reach) { to.can++; to.moved += goal - mine; } };
      g.people++; g.sum += mine; g.squares += mine * mine;
      var aim = Math.ceil(usual + step - 1e-9);
      see(g.own, aim);
      if (mine >= aim) g.kept += mine; else if (aim <= reach) { g.goals += aim; g.jump += aim * aim - mine * mine; }
      see(g.percent, Math.max(4, Math.ceil(usual * 1.3 - 1e-9))); // at least four, as in the Mexican trial
      for (k = 1; k <= Math.min(reach, top); k++) see(g.fixed[k], k);
    }
    var known = count ? count.reduce(function (t, c, g) { return t + (groups[g].people ? c : 0); }, 0) : n;
    if (!(known > 0)) return null;
    var out = { own: tally(), percent: tally(), sorted: tally(), fixed: list(), average: 0, one: 1, year: 12 * INTERCHANGE * v.ticket };
    var best = function (x) { return x.reduce(function (b, y, k) { return k && y.can > x[b].can ? k : b; }, 1); };
    out.groups = groups.map(function (g, j) {
      var w = !g.people ? 0 : count ? count[j] / known / g.people : 1 / n, goal = options.goals ? options.goals[j] : best(g.fixed);
      add(out.own, g.own, w); add(out.percent, g.percent, w); add(out.sorted, g.fixed[goal], w);
      g.fixed.forEach(function (x, k) { add(out.fixed[k], x, w); });
      out.average += w * g.sum;
      return { people: g.people, share: w * g.people, sum: w * g.sum, squares: w * g.squares, kept: w * g.kept, goals: w * g.goals, jump: w * g.jump, goal: goal, own: add(tally(), g.own, w), fixed: add(tally(), g.fixed[goal], w) };
    });
    out.one = best(out.fixed);
    return out;
  }

  /* Customers a test needs in each group to show that a personal goal pays off, for these groups of a plan. It pays off if
     the new payments are worth more than the bonus, `worth` euros each. One-sided test at 5%, 80% power. */
  function testSize(groups, react, bonus, worth) {
    var t = { share: 0, sum: 0, squares: 0, kept: 0, goals: 0, jump: 0, there: 0, can: 0, moved: 0 };
    groups.forEach(function (g) { for (var k in t) t[k] += k in g ? g[k] : g.own[k]; });
    for (var k in t) if (k !== "share") t[k] /= t.share;
    var after = t.sum + react * t.moved, paid = t.there + react * t.can, gain = worth * react * t.moved - bonus * paid;
    var spread = worth * worth * (t.squares + react * t.jump - after * after + t.squares - t.sum * t.sum)
      + bonus * bonus * paid * (1 - paid) - 2 * worth * bonus * (t.kept + react * t.goals - after * paid);
    return gain > 0 ? Math.ceil(Math.pow(1.644854 + 0.841621, 2) * spread / (gain * gain)) : Infinity;
  }

  /* 90% range from the redrawn copies of the diaries. It holds survey chance only, not the assumptions. */
  function range(data, rule, guess, pick, options) {
    var values = data.copies.map(function (copy, i) {
      copy.cashEuro = data.cashEuro;
      var r = run(copy, rule, guess, { n: (options && options.n) || 4000, seed: 100 + i });
      return r ? pick(r) : NaN;
    }).filter(isFinite).sort(function (a, b) { return a - b; });
    if (!values.length) return null;
    return [values[Math.floor(0.05 * (values.length - 1))], values[Math.ceil(0.95 * (values.length - 1))]];
  }

  return { run: run, counted: counted, plan: plan, testSize: testSize, range: range, GROUPS: GROUPS, volume: volume, poisson: poisson, binomial: binomial, random: random, gamma: gamma, INTERCHANGE: INTERCHANGE, SWING: SWING };
})();
