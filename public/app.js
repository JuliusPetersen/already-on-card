(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var SVG = "http://www.w3.org/2000/svg";
  var MAX_GOAL = 40;
  var EXAMPLES = {
    austria: { country: "AT", type: "each", amount: 0.1, from: 1, to: 10, size: 2, place: "all",
      note: "A bank in and around Vienna pays this in loyalty points today. It may also serve other aims, such as keeping people in the loyalty club." },
    croatia: { country: "HR", type: "reach", amount: 10, goal: 10, size: 0, place: "all",
      note: "A Croatian bank pays this to new clients for up to five months. It also counts other outgoing payments, which the diaries leave out." },
    personal: { type: "own", amount: 1, plus: 30, size: 2, place: "all",
      note: "The goal is 30% above the average of the customer\u2019s own last three months, and at least four payments. A bank in Mexico tested goals like this." }
  };
  var SEGMENTS = [["none", 0, 0], ["1 to 2", 1, 2], ["3 to 10", 3, 10], ["11 to 20", 11, 20], ["more than 20", 21, Infinity]];
  var index, data = {}, state = null, rangeTimer = 0;

  var whole = function (x) { return Math.round(x).toLocaleString("en-GB"); };
  var hundred = function (x) { return x > 0 && x < 0.005 ? "fewer than 1" : x < 1 && x > 0.995 ? "more than 99" : whole(100 * x); };
  var euro = function (x) { return "\u20ac" + x.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
  var short = function (x) { x = Math.round(x * 100) / 100; return Number.isInteger(x) ? "\u20ac" + x : euro(x); };
  var limit = function (v, lo, hi, other) { v = Number(v); return isFinite(v) && v !== 0 ? Math.min(hi, Math.max(lo, v)) : other; };

  function el(tag, attributes, parent, text) {
    var e = document.createElementNS(SVG, tag);
    for (var k in attributes) e.setAttribute(k, attributes[k]);
    if (text !== undefined) e.textContent = text;
    if (parent) parent.appendChild(e);
    return e;
  }

  function row(cells, className) {
    var tr = document.createElement("tr");
    if (className) tr.className = className;
    cells.forEach(function (c, i) {
      var e = document.createElement(i ? "td" : "th");
      if (!i) e.scope = "row";
      e.textContent = c;
      tr.appendChild(e);
    });
    return tr;
  }

  /* form <-> state */
  function read() {
    var type = document.querySelector("input[name=type]:checked").value;
    var from = Math.round(limit($("from").value, 1, MAX_GOAL, 1));
    return {
      country: $("country").value, type: type,
      amount: limit($(type + "-amount").value, 0.01, 200, 1),
      from: from, to: Math.max(from, Math.round(limit($("to").value, 1, MAX_GOAL, 10))),
      goal: Math.round(limit($("goal").value, 1, MAX_GOAL, 10)), plus: limit($("plus").value, 5, 200, 30),
      size: Number($("size").value), place: $("place").value,
      moves: Number($("moves").value), yours: Number($("yours").value)
    };
  }

  function write(s) {
    if (s.country) $("country").value = s.country;
    if (s.type) document.querySelector("input[name=type][value=" + s.type + "]").checked = true;
    if (s.amount) $(s.type + "-amount").value = s.type === "each" ? Number(s.amount).toFixed(2) : s.amount;
    ["from", "to", "goal", "plus", "size", "place", "moves", "yours"].forEach(function (k) { if (s[k] !== undefined) $(k).value = s[k]; });
  }

  function toRule(s) {
    return { type: s.type, amount: s.amount, from: s.from, to: s.to, goal: s.goal, plus: s.plus / 100, minSize: s.size,
      places: index.places.map(function (_, i) { return s.place === "all" || Number(s.place) === i; }) };
  }

  var KEYS = ["country", "type", "amount", "from", "to", "goal", "plus", "size", "place", "moves", "yours"];
  function link(s) { return KEYS.map(function (k) { return k + "=" + s[k]; }).join("&"); }
  function fromLink() {
    var q = new URLSearchParams(location.hash.slice(1)), s = {};
    if (!index.countries[q.get("country")] || !/^(each|reach|own)$/.test(q.get("type"))) return null;
    KEYS.forEach(function (k) { if (q.has(k)) s[k] = q.get(k); });
    if (!/^(all|[0-4])$/.test(s.place)) s.place = "all";
    if (!/^[0-4]$/.test(s.size)) s.size = 0;
    s.amount = limit(s.amount, 0.01, 200, 1);
    return s;
  }

  function goalOf(s) { return s.type === "each" ? s.to : s.type === "reach" ? s.goal : null; }

  function describe(s) {
    if (s.type === "each") return (s.amount < 0.995 ? Number((s.amount * 100).toFixed(1)) + " cents" : short(s.amount)) + " each, payment " + s.from + " to " + s.to;
    if (s.type === "reach") return short(s.amount) + " for reaching " + s.goal + " payments";
    return short(s.amount) + " for " + s.plus + "% above the own usual month";
  }

  /* drawing */
  function drawField(r, s) {
    var box = $("chart"), goal = goalOf(s), width = Math.max(300, box.clientWidth);
    var last = Math.max(width < 600 ? 30 : 40, goal ? goal + 5 : 0), step = width / (last + 1);
    var columns = [], i;
    for (i = 0; i <= last; i++) columns.push({ full: 0, room: 0 });
    r.bins.forEach(function (b, k) { var c = columns[Math.min(k, last)]; c.full += b.full; c.room += b.room; });
    var tallest = Math.max.apply(null, columns.map(function (c) { return c.full + c.room; })) / r.n;
    var across = step >= 20 ? 2 : 1, size = Math.min(step * 0.86 / across, 13), radius = size * 0.4;
    var people = [500, 250, 200, 100, 50, 25].find(function (d) { return tallest * d / across <= 26; }) || 25;

    /* round to whole circles so that they add up to `people` */
    var parts = [];
    columns.forEach(function (c, x) { ["full", "room"].forEach(function (k) { var v = c[k] / r.n * people; parts.push({ x: x, kind: k, n: Math.floor(v), rest: v - Math.floor(v) }); }); });
    var missing = people - parts.reduce(function (t, p) { return t + p.n; }, 0);
    parts.slice().sort(function (a, b) { return b.rest - a.rest; }).slice(0, missing).forEach(function (p) { p.n++; });

    var stack = columns.map(function (_, x) { return parts.filter(function (p) { return p.x === x; }); });
    var highest = Math.max.apply(null, stack.map(function (p) { return Math.ceil((p[0].n + p[1].n) / across); }));
    var top = 46, floor = top + highest * size + 4, height = floor + 42;
    var hadFocus = document.activeElement && document.activeElement.classList.contains("goal");
    box.textContent = "";
    var svg = el("svg", { viewBox: "0 0 " + width + " " + height, role: "group", "aria-label": "Simulated customers by card payments in a month" }, box);
    var dots = el("g", { "aria-hidden": "true" }, svg);
    stack.forEach(function (p, x) {
      var k = 0;
      p.forEach(function (part) {
        for (var j = 0; j < part.n; j++, k++) {
          el("circle", { "class": part.kind, cx: (x + 0.5) * step + (k % across - (across - 1) / 2) * size, cy: floor - 4 - size * (Math.floor(k / across) + 0.5),
            r: part.kind === "full" ? radius : radius - 0.6 }, dots);
        }
      });
      var c = columns[x], share = (c.full + c.room) / r.n;
      var hover = el("rect", { "class": "column", x: x * step, y: top, width: step, height: floor - top }, dots);
      el("title", {}, hover, (x === last ? x + " or more" : x) + " card payments: " + hundred(share) + " of 100 customers");
    });
    el("line", { "class": "base", x1: 0, x2: width, y1: floor, y2: floor }, svg);
    for (i = 0; i <= last; i += 5) el("text", { x: (i + 0.5) * step, y: floor + 17, "text-anchor": "middle" }, svg, i === last ? i + "+" : i);
    el("text", { x: 0, y: floor + 37 }, svg, "Card payments that count, in one month without the bonus");
    if (goal) drawGoal(svg, s, goal, step, floor, width, hadFocus);
    $("caption").textContent = people + " simulated customers, drawn from the diaries of " + whole(index.countries[s.country].people) + " cardholders in " + index.countries[s.country].name + "."
      + (goal ? " Drag the line to move the goal." : " Each customer has a personal goal, so there is no single line.");
  }

  function drawGoal(svg, s, goal, step, floor, width, focus) {
    var x = goal * step, label = "payment " + goal, w = 92, left = Math.min(Math.max(0, x - w / 2), width - w);
    var g = el("g", { "class": "goal", tabindex: 0, role: "slider", "aria-label": "Payment that completes the bonus", "aria-valuemin": 1, "aria-valuemax": MAX_GOAL, "aria-valuenow": goal, "aria-valuetext": label }, svg);
    el("line", { x1: x, x2: x, y1: 30, y2: floor }, g);
    el("rect", { x: left, y: 2, width: w, height: 30, rx: 5 }, g);
    el("text", { x: left + w / 2, y: 22, "text-anchor": "middle" }, g, label);
    var set = function (v) {
      v = Math.min(MAX_GOAL, Math.max(s.type === "each" ? state.from : 1, v));
      var input = $(s.type === "each" ? "to" : "goal");
      if (Number(input.value) !== v) { input.value = v; changed(); }
    };
    g.addEventListener("keydown", function (e) {
      var by = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 5, PageDown: -5 }[e.key];
      if (by) { e.preventDefault(); set(goal + by); }
    });
    g.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      var start = e.clientX, scale = width / svg.getBoundingClientRect().width;
      var move = function (m) { set(Math.round(goal + (m.clientX - start) * scale / step)); };
      var stop = function () { window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", stop); window.removeEventListener("pointercancel", stop); };
      window.addEventListener("pointermove", move); window.addEventListener("pointerup", stop); window.addEventListener("pointercancel", stop);
    });
    if (focus) g.focus({ preventScroll: true });
  }

  function drawSegments(r) {
    $("segments").replaceChildren.apply($("segments"), SEGMENTS.map(function (g) {
      var all = 0, full = 0;
      r.bins.forEach(function (b, k) { if (k >= g[1] && k <= g[2]) { all += b.full + b.room; full += b.full; } });
      return row([g[0], hundred(all / r.n), all && full ? hundred(full / all) + " of 100" : "nobody"]);
    }));
  }

  function drawMoney(r, s) {
    var lift = 100 * r.lift, old = Math.round(100 * r.anyway);
    $("moves-out").textContent = s.moves + " of 100";
    $("yours-out").textContent = s.yours + " of 100";
    $("moves-help").textContent = "That makes " + (lift < 10 ? lift.toFixed(1) : whole(lift)) + "% more card payments. A field trial in Mexico measured 0 to 5%, a pilot at a US bank 19 to 20%.";
    $("says").textContent = "Of every \u20ac100 paid out, \u20ac" + old + " goes to payments that were on the card anyway.";
    var bar = $("bar");
    bar.textContent = "";
    bar.setAttribute("aria-label", "\u20ac" + old + " for payments already on the card, \u20ac" + (100 - old) + " for new card payments");
    [["old", old], ["new", 100 - old]].forEach(function (p) { var d = document.createElement("div"); d.className = p[0]; d.style.flex = p[1] + " 1 0"; bar.appendChild(d); });
    var labels = bar.nextElementSibling;
    if (!labels.classList.contains("bar-labels")) { labels = document.createElement("p"); labels.className = "bar-labels"; bar.after(labels); }
    labels.textContent = "";
    [["old", "\u20ac" + old + " already on card"], ["new", "\u20ac" + (100 - old) + " new"]].forEach(function (p) {
      var t = document.createElement("span"), key = document.createElement("i"); key.className = p[0]; t.append(key, p[1]); labels.appendChild(t);
    });
    $("cost").textContent = euro(r.costPerExtra);
    $("earned-label").textContent = "What the bank earns on it, 0.2% of an average \u20ac" + whole(r.volume.ticket);
    $("earned").textContent = euro(r.earned);
    $("months").textContent = r.months < 1 ? "less than 1" : r.months > 120 ? "more than 120" : whole(r.months);
    $("group").textContent = Number(r.perGroup.toPrecision(2)).toLocaleString("en-GB");
  }

  function drawRules(r, s) {
    var most = s.type === "each" ? s.amount * (s.to - s.from + 1) : s.amount; // every rule can pay a customer the same at most
    var others = [
      { type: "reach", amount: most, goal: 10 },
      { type: "each", amount: most / 10, from: 11, to: 20 },
      { type: "own", amount: most, plus: 30 }
    ].map(function (o) { return Object.assign({}, s, o); }).filter(function (o) { return describe(o) !== describe(s); });
    var list = [{ s: s, r: r }].concat(others.map(function (o) { return { s: o, r: simulate(o) }; }));
    $("rules").replaceChildren.apply($("rules"), list.map(function (o, i) {
      return row([describe(o.s), hundred(o.r.full), "\u20ac" + Math.round(100 * o.r.anyway), euro(o.r.costPerExtra)], i ? "" : "current");
    }));
    var own = list[list.length - 1], text = "";
    if (s.type !== "own") {
      if (own.r.costPerExtra < r.costPerExtra) {
        var least = breakEven(own.s, r.costPerExtra);
        text = "A personal goal buys a new card payment for " + euro(own.r.costPerExtra) + ", this bonus for " + euro(r.costPerExtra) + ". "
          + (least < 1 ? "It would stay cheaper even if fewer than 1 of 100 cash payments moved under the personal goal."
            : "It would stay cheaper even if only " + Math.ceil(least) + " of 100 cash payments moved under the personal goal.");
      } else text = "For these payments a personal goal is not cheaper than this bonus.";
    } else text = "The table assumes that the same share of cash payments moves under every rule. That is the first thing a real test should check.";
    $("compare-says").textContent = text;
  }

  /* smallest share that has to move before the rule costs more than `cost` per new payment */
  function breakEven(s, cost) {
    var lo = 0.05, hi = s.moves;
    for (var i = 0; i < 9; i++) {
      var mid = (lo + hi) / 2;
      if (Model.run(data[s.country], toRule(s), { moves: mid / 100, yours: s.yours / 100 }, { n: 8000 }).costPerExtra > cost) lo = mid; else hi = mid;
    }
    return hi;
  }

  function simulate(s, options) { return Model.run(data[s.country], toRule(s), { moves: s.moves / 100, yours: s.yours / 100 }, options); }

  function warnings(r, s) {
    var list = [], c = index.check.rows.find(function (x) { return x.code === s.country; }), ratio = c.diary / c.official;
    if (r.volume.payments < 100) list.push("Only " + r.volume.payments + " diary payments stand behind this choice. Treat the result as a rough guess.");
    if (!c.used) list.push("I could not check " + c.name + ", because its official count includes cards that are used in other countries.");
    else if (ratio < 0.7 || ratio > 1.2) list.push("In " + c.name + " the diaries show " + whole(c.diary) + " card payments per person and month, official statistics " + whole(c.official) + ". Trust these results less.");
    $("warn").hidden = !list.length;
    $("warn").textContent = list.join(" ");
  }

  function draw() {
    var s = state, r = simulate(s);
    $("copied").textContent = "";
    document.querySelectorAll("[data-for]").forEach(function (e) { e.hidden = e.dataset.for !== s.type; });
    $("legend-full").textContent = s.type === "each" ? "Earns the full bonus already" : "Earns the bonus already";
    clearTimeout(rangeTimer);
    var empty = !r || !(r.extra > 0);
    document.querySelectorAll(".field, .money, .compare").forEach(function (e) { e.hidden = empty; });
    if (empty) {
      $("headline").textContent = "The diaries have too few of these payments to say.";
      $("range").textContent = "Choose another shop type or a smaller amount.";
      $("warn").hidden = true;
      return;
    }
    var count = r.full ? hundred(r.full) : "none";
    $("headline").textContent = count[0].toUpperCase() + count.slice(1) + " of 100 customers would earn " + (s.type === "each" ? "the full" : "this") + " bonus without changing anything.";
    drawField(r, s); drawSegments(r); drawMoney(r, s); warnings(r, s);
    rangeTimer = setTimeout(function () {
      var guess = { moves: s.moves / 100, yours: s.yours / 100 };
      var q = Model.range(data[s.country], toRule(s), guess, function (x) { return x.full; });
      var same = Model.run(data[s.country], toRule(s), guess, { alike: true });
      $("range").textContent = "Likely range " + hundred(Math.min(q[0], r.full)) + " to " + hundred(Math.max(q[1], r.full)) + ". If all customers behaved alike, it would be " + hundred(same.full) + ".";
      drawRules(r, s);
    }, 120);
  }

  function load(code) {
    if (data[code]) return Promise.resolve();
    return fetch("data/" + code + ".json").then(function (x) { if (!x.ok) throw new Error(x.status); return x.json(); }).then(function (j) { data[code] = j; });
  }

  function changed(keepNote) {
    var s = read();
    if (!keepNote) {
      $("preset-note").textContent = "";
      document.querySelectorAll("[data-preset]").forEach(function (b) { b.setAttribute("aria-pressed", "false"); });
    }
    return load(s.country).then(function () { state = s; draw(); }).catch(failed);
  }

  function failed() {
    $("headline").textContent = "The diary data did not load.";
    $("range").textContent = "Check your connection and reload the page.";
  }

  function preset(name) {
    write(EXAMPLES[name]);
    $("preset-note").textContent = EXAMPLES[name].note;
    document.querySelectorAll("[data-preset]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.preset === name)); });
    changed(true);
  }

  function fillChecks() {
    var c = index.check, at = index.austria;
    $("check-austria").textContent = "Austria fits well. The diaries give " + at.diary.toFixed(1) + " card payments in shops per adult and month. The central bank counted " + at.official.toFixed(1) + " for cards issued there in 2024, including business cards.";
    $("check-countries").textContent = "Other countries fit less well. Across " + c.countries + " countries the diaries reach " + whole(100 * c.medianRatio) + "% of the official number in the middle case, which makes sense because the official number also holds online payments. The order of the countries matches only loosely, with a correlation of " + c.correlation.toFixed(2) + ". The page warns you when a country is far off.";
    $("check-rows").replaceChildren.apply($("check-rows"), c.rows.map(function (x) { return row([x.name + (x.used ? "" : ", not comparable"), x.diary.toFixed(1), x.official.toFixed(1)]); }));
  }

  fetch("data/index.json").then(function (x) { if (!x.ok) throw new Error(x.status); return x.json(); }).then(function (j) {
    index = j;
    Object.keys(j.countries).forEach(function (code) { $("country").add(new Option(j.countries[code].name, code)); });
    fillChecks();
    var shared = fromLink();
    if (shared) { write(shared); changed(); } else preset("austria");
    $("rule").addEventListener("input", function () { changed(); });
    $("rule").addEventListener("change", function () { write(Object.assign(read(), {})); changed(); });
    $("rule").addEventListener("submit", function (e) { e.preventDefault(); });
    ["moves", "yours"].forEach(function (id) { $(id).addEventListener("input", function () { changed(true); }); });
    document.querySelectorAll("[data-preset]").forEach(function (b) { b.addEventListener("click", function () { preset(b.dataset.preset); }); });
    $("copy").addEventListener("click", function () {
      var url = location.href.split("#")[0] + "#" + link(state);
      history.replaceState(null, "", url);
      navigator.clipboard.writeText(url).then(function () { $("copied").textContent = "Link copied."; }, function () { $("copied").textContent = "The link is now in the address bar."; });
    });
    var width = 0;
    new ResizeObserver(function () { var w = $("chart").clientWidth; if (state && w && w !== width) { width = w; draw(); } }).observe($("chart"));
  }).catch(failed);
})();
