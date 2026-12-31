(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  var SVG = "http://www.w3.org/2000/svg";
  var MAX_GOAL = 40;
  var EXAMPLES = {
    austria: { country: "AT", type: "each", amount: 0.1, from: 1, to: 10, size: 2, place: "all", react: 20, yours: 100,
      note: "A bank in Vienna and Lower Austria pays this in loyalty points, as of December 2026. The real rule counts only its own debit card, includes online payments and needs a sign-up. It may also serve other aims." },
    second: { country: "DE", type: "reach", amount: 1, goal: 10, size: 0, place: "all", react: 20, yours: 30,
      note: "A made-up rule for a card that sits next to a girocard. Every customer makes 30 of 100 card payments with it." },
    personal: { type: "own", amount: 1, plus: 3, size: 2, place: "all", react: 20, yours: 100,
      note: "The goal is three payments more than the average of the customer\u2019s own last three months. A bank in Mexico tested goals above the usual level on customers who used their debit card little." }
  };
  var FIT_GOALS = [3, 5, 10, 15, 20], USES = [0.1, 0.3, 1], STEP = 3, PERSONAL = "3 more than the own usual month", planInputs = [];
  var SEGMENTS = ["none", "1 to 2", "3 to 10", "11 to 20", "more than 20"];
  var COUNT = /^\d+(\.\d+)?(-\d+(\.\d+)?){4}$/;
  var index, evidence, data = {}, state = null, counting = false, offered = false, rangeTimer = 0, speechTimer = 0, request = 0, heldScale = 0, shown = null;

  var whole = function (x) { return Math.round(x).toLocaleString("en-GB"); };
  var hundred = function (x) { return x > 0 && x < 0.005 ? "fewer than 1" : x < 1 && x > 0.995 ? "more than 99" : whole(100 * x); };
  var euro = function (x) { return "\u20ac" + x.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); };
  var short = function (x) { x = Math.round(x * 100) / 100; return Number.isInteger(x) ? "\u20ac" + x : euro(x); };
  var limit = function (v, lo, hi, other) { var x = Number(v); return v === "" || v === null || v === undefined || !isFinite(x) ? other : Math.min(hi, Math.max(lo, x)); };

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
      goal: Math.round(limit($("goal").value, 1, MAX_GOAL, 10)), plus: Math.round(limit($("plus").value, 1, 20, STEP)),
      size: Number($("size").value), place: $("place").value,
      react: Number($("react").value), yours: Number($("yours").value),
      count: counting ? countInputs().map(function (i) { return limit(i.value, 0, 1e9, 0); }) : null
    };
  }

  function write(s) {
    if (s.country) $("country").value = s.country;
    if (s.type) document.querySelector("input[name=type][value=" + s.type + "]").checked = true;
    if (s.amount) $(s.type + "-amount").value = s.type === "each" ? Number(s.amount).toFixed(2) : s.amount;
    ["from", "to", "goal", "plus", "size", "place", "react", "yours"].forEach(function (k) { if (s[k] !== undefined) $(k).value = s[k]; });
  }

  /* the bank's own count, one input per customer group */
  function countInputs() { return SEGMENTS.map(function (_, g) { return $("count-" + g); }); }
  function setCount(values) {
    counting = !!values;
    if (values) countInputs().forEach(function (input, g) { input.value = values[g]; });
    document.querySelectorAll(".count").forEach(function (e) { e.hidden = !counting; });
    document.querySelectorAll(".diary").forEach(function (e) { e.hidden = counting; });
    $("count-toggle").textContent = counting ? "Go back to the diaries" : "Put in a bank\u2019s own count";
  }

  function toRule(s) {
    return { type: s.type, amount: s.amount, from: s.from, to: s.to, goal: s.goal, plus: s.plus, minSize: s.size,
      places: index.places.map(function (_, i) { return s.place === "all" || Number(s.place) === i; }) };
  }

  var KEYS = ["country", "type", "amount", "from", "to", "goal", "plus", "size", "place", "react", "yours"];
  function link(s) { return KEYS.map(function (k) { return k + "=" + s[k]; }).join("&") + (s.count ? "&count=" + s.count.join("-") : ""); }
  function fromLink() {
    var q = new URLSearchParams(location.hash.slice(1)), s = {};
    if (!index.countries[q.get("country")] || !/^(each|reach|own)$/.test(q.get("type"))) return null;
    KEYS.forEach(function (k) { if (q.has(k)) s[k] = q.get(k); });
    if (!/^(all|[0-4])$/.test(s.place)) s.place = "all";
    if (!/^[0-4]$/.test(s.size)) s.size = 0;
    s.amount = limit(s.amount, 0.01, 200, 1);
    s.react = limit(s.react, 1, 60, 20);
    s.yours = limit(s.yours, 20, 100, 100);
    if (COUNT.test(q.get("count"))) s.count = q.get("count").split("-").map(Number);
    return s;
  }

  function home(s) { return index.countries[s.country]; }
  function goalOf(s) { return s.type === "each" ? s.to : s.type === "reach" ? s.goal : null; }

  function describe(s) {
    if (s.type === "each") return (s.amount < 0.995 ? Number((s.amount * 100).toFixed(1)) + " cents" : short(s.amount)) + " each, payment " + s.from + " to " + s.to;
    if (s.type === "reach") return short(s.amount) + " for reaching " + s.goal + " payments";
    return short(s.amount) + " for " + s.plus + " more than the own usual month";
  }

  /* drawing */
  function drawField(r, s) {
    var box = $("chart"), goal = goalOf(s), width = Math.max(300, box.clientWidth);
    var last = heldScale || Math.max(width < 600 ? 30 : 40, goal ? goal + 5 : 0), step = width / (last + 1);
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
    el("text", { x: 0, y: floor + 37 }, svg, "Payments that count, in a month without the bonus");
    if (goal) drawGoal(svg, s, goal, step, floor, width, hadFocus, last);
    $("caption").textContent = people + " simulated customers, " + (s.count ? "weighted by the bank\u2019s own count" : home(s).estimate ? "made from the Bundesbank\u2019s results for " + home(s).name + " and the differences between people in Austria" : "drawn from the diaries of " + whole(home(s).people) + " cardholders in " + home(s).name) + "."
      + (goal ? " Drag the line to move the goal." : " Each customer has a personal goal, so there is no single line.");
  }

  function drawGoal(svg, s, goal, step, floor, width, focus, last) {
    var lowest = s.type === "each" ? s.from : 1;
    var x = goal * step, label = "payment " + goal, w = 92, left = Math.min(Math.max(0, x - w / 2), width - w);
    var g = el("g", { "class": "goal", tabindex: 0, role: "slider", "aria-label": "Payment that completes the bonus", "aria-valuemin": lowest, "aria-valuemax": MAX_GOAL, "aria-valuenow": goal, "aria-valuetext": label }, svg);
    el("line", { x1: x, x2: x, y1: 30, y2: floor }, g);
    el("rect", { x: left, y: 2, width: w, height: 30, rx: 5 }, g);
    el("text", { x: left + w / 2, y: 22, "text-anchor": "middle" }, g, label);
    var set = function (v) {
      v = Math.min(MAX_GOAL, Math.max(lowest, v));
      var input = $(s.type === "each" ? "to" : "goal");
      if (Number(input.value) !== v) { input.value = v; changed(); }
    };
    g.addEventListener("keydown", function (e) {
      var by = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, PageUp: 5, PageDown: -5, Home: -MAX_GOAL, End: MAX_GOAL }[e.key];
      if (by) { e.preventDefault(); set(goal + by); }
    });
    g.addEventListener("pointerdown", function (e) {
      e.preventDefault();
      var start = e.clientX, scale = width / svg.getBoundingClientRect().width;
      heldScale = last; // the axis stays put while the finger is down
      var move = function (m) { set(Math.min(last, Math.round(goal + (m.clientX - start) * scale / step))); };
      var stop = function () { heldScale = 0; if (shown) drawField(shown, state); window.removeEventListener("pointermove", move); window.removeEventListener("pointerup", stop); window.removeEventListener("pointercancel", stop); };
      window.addEventListener("pointermove", move); window.addEventListener("pointerup", stop); window.addEventListener("pointercancel", stop);
    });
    if (focus) g.focus({ preventScroll: true });
  }

  function drawSegments(r) {
    SEGMENTS.forEach(function (_, g) {
      var people = 0, paid = 0;
      r.bins.forEach(function (b, k) { if (k >= Model.GROUPS[g][0] && k <= Model.GROUPS[g][1]) { people += b.full + b.room; paid += b.paid; } });
      $("share-" + g).textContent = hundred(people / r.n);
      $("money-" + g).textContent = r.habits > 0 ? "\u20ac" + (paid ? hundred(paid / r.n / r.habits) : "0") : "nothing yet";
    });
  }

  /* The same bonus under other assumptions, as [what is different, result]. */
  function variants(s) {
    var fall = index.cashShare[s.country], list = [];
    if (!s.count && fall && fall[1] < fall[0]) list.push(["cash use has fallen since 2024 as in the ECB\u2019s 2026 survey", simulate(s, { less: 1 - fall[1] / fall[0] })]);
    if (!s.count && !offered && s.yours > 70) list.push(["only 70 of 100 card payments are made with your bank\u2019s card", simulate(Object.assign({}, s, { yours: 70 }))]);
    if (s.type === "own") list.push(["a customer\u2019s months hardly differ", simulate(s, { swing: 0 })]);
    list.push(["only half of the differences between customers are lasting habits", simulate(s, { lasting: 0.5 })]);
    if (!s.count) list.push(["all customers have the same habits", simulate(s, { alike: true })]);
    return list;
  }

  function span(list, pick) {
    var x = list.map(function (v) { return pick(v[1]); });
    return [Math.min.apply(null, x), Math.max.apply(null, x)];
  }

  function drawAssumptions(list) {
    $("assumptions").replaceChildren.apply($("assumptions"), list.map(function (x) { return row([x[0], x[1].full ? hundred(x[1].full) : "none"]); }));
  }

  function drawMoney(r, s) {
    var lift = 100 * r.lift, old = Math.round(100 * r.anyway), each = s.type === "each";
    $("habits").textContent = "Before anyone changes a habit, this bonus costs the bank " + euro(r.habits) + " per customer a month.";
    $("react-out").textContent = s.react + " of 100";
    $("yours-out").textContent = s.yours + " of 100";
    $("react-help").textContent = "Among those who can still earn more. This setting means " + (lift < 10 ? lift.toFixed(1) : whole(lift)) + "% more payments on your card. A field trial in Mexico with goals above each customer\u2019s own usual level measured 0 to 5% among people who used their debit card little, and about 3 of 100 customers completed the goal. A pilot at a US bank that asked for ten payments a month measured 19 to 20%.";
    $("says").textContent = "With this reaction, \u20ac" + old + " of every \u20ac100 paid out goes to " + (each ? "payments that were on the card anyway." : "customers who would have earned the bonus anyway.");
    var bar = $("bar"), labels = $("bar-labels");
    bar.textContent = labels.textContent = "";
    bar.setAttribute("aria-label", "\u20ac" + old + (each ? " for payments already on card, \u20ac" : " to customers who earn it anyway, \u20ac") + (100 - old) + (each ? " for new payments" : " to customers who changed"));
    [["old", old, each ? " already on card" : " earned anyway"], ["new", 100 - old, each ? " for new payments" : " to those who changed"]].forEach(function (p) {
      var part = document.createElement("div"), label = document.createElement("span"), key = document.createElement("i");
      part.className = key.className = p[0];
      part.style.flex = p[1] + " 1 0";
      label.append(key, "\u20ac" + p[1] + p[2]);
      bar.appendChild(part); labels.appendChild(label);
    });
    $("cost").textContent = r.extra > 0 ? euro(r.costPerExtra) : "no new payments";
    $("earned-label").textContent = "Interchange the bank earns on it, 0.2% of an average \u20ac" + whole(r.volume.ticket);
    $("earned").textContent = euro(r.earned);
    $("months").textContent = !(r.extra > 0) ? "never" : r.months < 1 ? "less than 1" : r.months > 120 ? "more than 120" : whole(r.months);
    $("group").textContent = number(r.perGroup);
  }

  function drawRules(r, s, assumed) {
    var most = s.type === "each" ? s.amount * (s.to - s.from + 1) : s.amount; // every rule can pay a customer the same at most
    var others = [
      { type: "reach", amount: most, goal: 10 },
      { type: "each", amount: most / 10, from: 11, to: 20 },
      { type: "own", amount: most, plus: STEP }
    ].map(function (o) { return Object.assign({}, s, o); }).filter(function (o) { return describe(o) !== describe(s); });
    var list = [{ s: s, r: r }].concat(others.map(function (o) { return { s: o, r: simulate(o) }; }));
    $("rules").replaceChildren.apply($("rules"), list.map(function (o, i) {
      return row([describe(o.s), hundred(o.r.full), euro(o.r.habits), whole(100 * o.r.extra), o.r.extra > 0 ? euro(o.r.costPerExtra) : "no new payments"], i ? "" : "current");
    }));
    $("austria-says").hidden = $("preset-note").textContent !== EXAMPLES.austria.note || s.react !== 20 || s.yours !== 100 || !!s.count; // its numbers hold only there
    var own = list.filter(function (o) { return o.s.type === "own"; }).pop(), cost = function (x) { return x.habits; }, says = "";
    if (s.type !== "own") {
      var here = span(assumed, cost), there = span([["", own.r]].concat(variants(own.s)), cost);
      says = "Before anyone changes, this bonus costs " + euro(r.habits) + " per customer and a personal goal " + euro(own.r.habits) + ". With the other assumptions above it is "
        + euro(here[0]) + " to " + euro(here[1]) + " against " + euro(there[0]) + " to " + euro(there[1]) + ". ";
    }
    $("compare-says").textContent = "All numbers are for one month, and every rule pays a customer " + short(most) + " at most. The first two columns need no guess about reactions. They always look better for a goal that is harder to reach, so read them together with the new payments. "
      + says
      + "The last two columns assume that the same share of those who can still earn more changes under every rule, and only a test can show whether they do.";
  }

  function simulate(s, options) {
    var r = Model.run(data[s.country], toRule(s), { react: s.react / 100, yours: s.yours / 100 }, options);
    return r && s.count ? Model.counted(r, s.count) || r : r;
  }

  function warnings(r, s) {
    var list = [], c = index.check.rows.find(function (x) { return x.code === s.country; }), ratio = c && c.diary / c.official;
    if (r.volume.payments < 100) list.push("Only " + r.volume.payments + " diary payments stand behind this choice. Treat the result as a rough guess.");
    if (!c) list.push(home(s).name + " is an estimate. How often people pay comes from the Bundesbank\u2019s report for 2025, how much they differ comes from Austria.");
    else if (!c.used) list.push("I could not check " + c.name + ", because its official count includes cards that are used in other countries.");
    else if (ratio < 0.7 || ratio > 1.2) list.push("In " + c.name + " the diaries show " + whole(c.diary) + " card payments per person and month, official statistics " + whole(c.official) + ". Trust these results less.");
    $("warn").hidden = !list.length;
    $("warn").textContent = list.join(" ");
  }

  function draw() {
    var s = state, r = simulate(s);
    shown = r;
    $("copied").textContent = "";
    document.querySelectorAll("[data-for]").forEach(function (e) { e.hidden = e.dataset.for !== s.type; });
    document.querySelectorAll(".paid-out").forEach(function (e) { e.hidden = offered; });
    $("legend-full").textContent = offered ? "Already makes that many" : s.type === "each" ? "Earns the full bonus already" : "Earns the bonus already";
    clearTimeout(rangeTimer);
    document.querySelectorAll(".field, .money, .compare").forEach(function (e) { e.hidden = !r; });
    if (!r) return say("The diaries have none of these payments.", "Choose another shop type or a smaller amount.");
    var unpaid = !(r.paid > 0); // nobody gets anything, with or without a reaction
    document.querySelector(".money").hidden = unpaid || offered;
    document.querySelector(".compare").hidden = offered; // a bank's offer has conditions the model does not know, so no costs
    var count = r.full ? hundred(r.full) : "none";
    var headline = count[0].toUpperCase() + count.slice(1) + " of 100 customers " + (s.count ? "of this bank" : "in " + home(s).name) + " would earn " + (s.type === "each" ? "the full" : "this") + " bonus without changing anything.";
    if (offered) headline = count[0].toUpperCase() + count.slice(1) + " of 100 cardholders in " + home(s).name + " already make " + s.goal + " card payment" + (s.goal > 1 ? "s" : "") + " a month.";
    var base = offered ? "This counts every card payment of a person, with any card." : s.count ? "This uses the bank\u2019s own count. Inside each group the payments are spread as in the diaries." : s.yours === 100 ? "This assumes that customers use only this bank\u2019s card." : "This assumes that " + s.yours + " of 100 card payments are made with this bank\u2019s card.";
    say(headline, unpaid ? "Nobody comes close enough to this goal, even with the bonus. Try a smaller goal." : base);
    drawField(r, s); drawSegments(r); warnings(r, s);
    if (!unpaid) drawMoney(r, s);
    rangeTimer = setTimeout(function () {
      var q = s.count ? null : Model.range(data[s.country], toRule(s), { react: s.react / 100, yours: s.yours / 100 }, function (x) { return x.full; });
      var list = [["everything stays as set above", r]].concat(variants(s)), other = span(list, function (x) { return x.full; });
      drawAssumptions(list);
      if (!unpaid) $("range").textContent = base + (q ? (home(s).estimate ? " If its people differed as in one of the other 17 countries, it would be " : " The size of the survey alone allows ") + hundred(Math.min(q[0], r.full)) + " to " + hundred(Math.max(q[1], r.full)) + "." : "") + " With other assumptions it is " + hundred(other[0]) + " to " + hundred(other[1]) + ".";
      drawRules(r, s, list);
    }, 120);
  }

  /* The result, and one calm announcement for screen readers once the input rests. */
  function say(headline, line) {
    $("headline").textContent = headline;
    $("range").textContent = line;
    clearTimeout(speechTimer);
    speechTimer = setTimeout(function () { if ($("spoken").textContent !== headline) $("spoken").textContent = headline; }, 600);
  }

  function load(code) {
    if (data[code]) return Promise.resolve();
    return get("data/" + code + ".json").then(function (j) { data[code] = j; });
  }

  function changed(keepNote) {
    var s = read();
    if (!keepNote) {
      $("preset-note").textContent = "";
      document.querySelectorAll("[data-preset]").forEach(function (b) { b.setAttribute("aria-pressed", "false"); });
    }
    if (!keepNote) offered = false;
    var mine = ++request; // a slow file must not overwrite a newer choice
    return load(s.country).then(function () { if (mine === request) { state = s; draw(); } }).catch(function () { if (mine === request) failed(); });
  }

  function failed() {
    clearTimeout(rangeTimer);
    state = null;
    document.querySelectorAll(".field, .money, .compare").forEach(function (e) { e.hidden = true; });
    $("warn").hidden = true;
    say("The diary data did not load.", "Check your connection and reload the page.");
  }

  function start() {
    var shared = fromLink();
    setCount(shared && shared.count);
    if (!shared) return preset("austria");
    offered = false;
    write(shared); write(read()); changed();
  }

  /* what real banks ask for, one row per goal */
  function drawOffers() {
    var rows = [];
    evidence.goals.forEach(function (o) {
      var last = rows[rows.length - 1];
      if (last && last[0].goal === o.goal) last.push(o); else rows.push([o]);
    });
    $("offers").replaceChildren.apply($("offers"), rows.map(function (same) {
      var tr = row([same[0].goal, "", "", spread(same, "main"), spread(same, "second")]);
      same.forEach(function (o) {
        var b = document.createElement("button");
        b.type = "button";
        b.textContent = o.bank + ", " + o.country;
        b.setAttribute("aria-label", o.bank + " in " + index.countries[o.country].name + ", load this rule");
        b.addEventListener("click", function () { tryOffer(o); });
        tr.children[1].appendChild(b);
      });
      tr.children[2].className = "track";
      drawTrack(tr.children[2], same);
      return tr;
    }));
  }

  /* which goal fits which card: the frame marks the goal that most customers could still reach */
  function drawFits() {
    var code = $("fits-country").value, most = Number($("fits-most").value);
    return load(code).then(function () {
      if (code !== $("fits-country").value) return;
      var uses = USES.map(function (yours) { return Model.plan(data[code], { yours: yours }, { most: most }); });
      var cell = function (p, i) { var x = i < FIT_GOALS.length ? p.fixed[FIT_GOALS[i]] : p.own; return [x.can, x.there]; };
      var names = FIT_GOALS.map(function (g) { return g + " payments"; }).concat(PERSONAL);
      var pick = uses.map(function (p) { return names.reduce(function (best, _, i) { return cell(p, i)[0] > cell(p, best)[0] ? i : best; }, 0); });
      $("fits").replaceChildren.apply($("fits"), names.map(function (name, i) {
        var tr = row([name].concat(uses.map(function (p) { return hundred(cell(p, i)[0]); })));
        uses.forEach(function (p, use) {
          var note = document.createElement("small");
          note.textContent = hundred(cell(p, i)[1]) + " there";
          tr.children[use + 1].appendChild(note);
          if (pick[use] === i) tr.children[use + 1].className = "pick";
        });
        return tr;
      }));
      uses.forEach(function (p, use) { $("fits-" + use).textContent = "about " + whole(p.average) + " a month"; });
    });
  }

  function redrawFits() { drawFits().catch(function () { $("fits").textContent = "The diary data did not load."; }); }

  function number(x) { return x > 5e6 ? "more than 5 million" : Number(x.toPrecision(2)).toLocaleString("en-GB"); }

  /* cost of one new payment with this bonus, if this many of 100 customers within reach do it */
  function planReact() { return Math.round(limit($("plan-react").value, 1, 100, 20)); }
  function planBonus() { return limit($("plan-bonus").value, 0.05, 100, 1); }
  function planCost(x) { var r = planReact() / 100; return planBonus() * (x.there + r * x.can) / (r * x.moved); }
  function price(x) { return x.moved > 0 ? euro(planCost(x)) : ""; }

  /* three payments more than usual, for each customer group, from the diaries or from a bank's own customers */
  function drawPlan() {
    var code = $("plan-country").value;
    $("plan-copied").textContent = "";
    return load(code).then(function () {
      if (code !== $("plan-country").value) return;
      var own = planCount(), use = { yours: Number($("plan-use").value) };
      var step = Math.round(limit($("plan-step").value, 1, 20, STEP)), options = { most: Number($("plan-most").value), step: step };
      var p = Model.plan(data[code], use, options, own), some = Boolean(p), body = $("plan-rows");
      p = p || Model.plan(data[code], use, options);
      var line = function (name, size, x, className) { return row([name, size].concat(some && x ? [hundred(x.can), hundred(x.there), whole(100 * x.moved), price(x)] : ["", "", "", ""]), className); };
      var rows = p.groups.map(function (g, i) { return line(SEGMENTS[i], own ? "" : hundred(g.share), g.people < 100 ? null : g.own); }).concat([
        line(step + " more than usual, all groups", "", p.own, "total"),
        line("30% more than usual", "", p.percent),
        line("One goal per group" + (some ? ", " + p.groups.map(function (g) { return g.people < 100 || !g.share ? "none" : g.goal; }).join(", ") : ""), "", p.sorted),
        line("One goal for everybody" + (some ? ", " + p.one : ""), "", p.fixed[p.one])]);
      if (own && body.contains(planInputs[0])) rows.forEach(function (r, i) { // somebody is typing, so the inputs stay where they are
        Array.prototype.forEach.call(r.children, function (c, j) { if (j !== 1 || i >= own.length) body.children[i].children[j].textContent = c.textContent; });
      });
      else {
        if (own) planInputs.forEach(function (input, i) { rows[i].children[1].appendChild(input); });
        body.replaceChildren.apply(body, rows);
      }
      var halves = !some ? [] : [["up to ten payments a month", 0, 3], ["more than ten payments a month", 3, 5]].map(function (h) {
        var groups = p.groups.slice(h[1], h[2]).filter(function (g) { return g.share; }), own = { there: 0, can: 0, moved: 0 }, people = 0;
        groups.forEach(function (g) { people += g.people; for (var k in own) own[k] += g.own[k]; });
        return { name: h[0], groups: groups, own: own, people: people };
      }).filter(function (h) { return h.people >= 100 && h.own.moved > 0; });
      $("plan-says").textContent = !some ? "Type how many customers are in each group." :
        "If " + planReact() + " of 100 customers within reach react to a bonus of " + short(planBonus()) + ", a new payment costs " + halves.map(function (h, i) {
          return price(h.own) + (i ? " above ten" : " from customers with " + h.name);
        }).join(" and ") + ".";
      $("plan-paid").textContent = short(planBonus());
      var first = halves[0], most = first && planBonus() * p.year / planCost(first.own);
      $("plan-size").textContent = !first ? "" : "One new payment a month earns about " + euro(p.year) + " of interchange in a year. For customers with " + first.name +
        (most > planBonus() ? ", a new payment would cost less than that. To show it, a test needs about " + number(Model.testSize(first.groups, planReact() / 100, planBonus(), p.year)) + " of them in each group."
          : ", this bonus is too high. It could be " + euro(Math.floor(100 * most) / 100) + " at most, if as many react.");
    });
  }

  function planCount() { return planInputs.length ? planInputs.map(function (i) { return limit(i.value, 0, 1e9, 0); }) : null; }

  function setPlanCount(values) {
    planInputs = (values || []).map(function (x, g) {
      var i = document.createElement("input");
      i.type = "number"; i.min = 0; i.step = "any"; i.value = x; i.inputMode = "decimal";
      i.setAttribute("aria-label", "Customers with " + SEGMENTS[g] + " card payments a month");
      i.addEventListener("input", redrawPlan);
      return i;
    });
    document.querySelectorAll(".plan .own").forEach(function (e) { e.hidden = !values; });
    document.querySelectorAll(".plan .paper").forEach(function (e) { e.hidden = Boolean(values); });
    $("plan-toggle").textContent = values ? "Go back to the diaries" : "Put in a bank\u2019s own customers";
    return drawPlan();
  }

  function togglePlan() {
    var on = !planInputs.length;
    setPlanCount(on ? Model.plan(data[$("plan-country").value], { yours: Number($("plan-use").value) }).groups.map(function (g) { return Math.round(100 * g.share); }) : null)
      .then(function () { if (on) planInputs[0].focus(); });
  }

  /* a link that opens this plan, for example #plan=DE_0.3_5_3_20_b0.5 with a bank's own five numbers after it */
  var PLAN = /^#plan=([A-Z]{2})_(1|0\.3|0\.1)_(3|5|7|10)_(\d{1,2})_(\d{1,3})(?:_b(\d{1,3}(?:\.\d{1,2})?))?(?:_(\d+(?:\.\d+)?(?:-\d+(?:\.\d+)?){4}))?$/;
  function planLink() {
    var own = planCount();
    return "#plan=" + [$("plan-country").value, $("plan-use").value, $("plan-most").value, Math.round(limit($("plan-step").value, 1, 20, STEP)), planReact(), "b" + planBonus()].concat(own ? own.join("-") : []).join("_");
  }
  function openPlan() {
    var q = PLAN.exec(location.hash);
    if (!q || !index.countries[q[1]]) return setPlanCount(null);
    ["country", "use", "most", "step", "react"].forEach(function (k, i) { $("plan-" + k).value = q[i + 1]; });
    $("plan-bonus").value = q[6] || 1;
    return setPlanCount(q[7] ? q[7].split("-").map(Number) : null).then(function () { $("plan").scrollIntoView(); });
  }

  function planFailed() { $("plan-says").textContent = "The diary data did not load. Check your connection and reload the page."; }
  function redrawPlan() { drawPlan().catch(planFailed); }

  function linkOffers() {
    evidence.goals.forEach(function (o, i) {
      var a = document.createElement("a");
      a.href = o.url;
      a.textContent = o.bank;
      if (i) $("offer-links").append(", ");
      $("offer-links").append(a);
    });
  }

  function spread(list, key) {
    var x = list.map(function (o) { return Math.round(100 * o[key]); }), lo = Math.min.apply(null, x), hi = Math.max.apply(null, x);
    return lo === hi ? String(lo) : lo + " to " + hi;
  }

  function drawTrack(cell, list) {
    var svg = el("svg", { viewBox: "0 0 300 20", "aria-hidden": "true" }, cell);
    el("line", { "class": "rail", x1: 8, x2: 292, y1: 10, y2: 10 }, svg);
    [["second", "room"], ["main", "full"]].forEach(function (k) {
      list.forEach(function (o) { el("circle", { "class": k[1], cx: 8 + 284 * o[k[0]], cy: 10, r: k[1] === "full" ? 6 : 5.4 }, svg); });
    });
  }

  function tryOffer(o) {
    setCount(null);
    write({ country: o.country, type: "reach", amount: o.amount || 1, goal: o.goal, size: o.size, place: "all", yours: 100 });
    offered = true;
    $("preset-note").textContent = o.note + (o.amount ? "" : " That is not a monthly amount, so the \u20ac1 above is only a placeholder.") + " The page counts only the payments and no other condition, so it leaves out what the offer costs.";
    changed(true).then(function () { $("bonus").scrollIntoView(); });
    document.querySelectorAll("[data-preset]").forEach(function (b) { b.setAttribute("aria-pressed", "false"); });
  }

  function preset(name) {
    offered = false;
    setCount(null);
    write(EXAMPLES[name]);
    $("preset-note").textContent = EXAMPLES[name].note;
    document.querySelectorAll("[data-preset]").forEach(function (b) { b.setAttribute("aria-pressed", String(b.dataset.preset === name)); });
    changed(true);
  }

  function fillChecks() {
    var c = index.check, at = index.austria;
    $("check-austria").textContent = "Austria fits well on average. The diaries give " + at.diary.toFixed(1) + " card payments in shops per adult and month. The central bank counted " + at.official.toFixed(1) + " for cards issued there in 2024, including business cards.";
    $("check-countries").textContent = "Other countries fit less well. Across " + c.countries + " countries the diaries reach " + whole(100 * c.medianRatio) + "% of the official number at the median. That makes sense because the official number also includes online payments. The differences between countries match only loosely, with a correlation of " + c.correlation.toFixed(2) + ". The page warns you when a country is far off.";
    $("check-germany").textContent = "My estimate for Germany comes to " + index.germany.diary.toFixed(1) + " card payments in shops per inhabitant and month. The official number for 2025 is " + index.germany.official.toFixed(1) + ", again with online payments.";
    $("check-spread").replaceChildren.apply($("check-spread"), evidence.spread.map(function (x) { return row([x[0]].concat(x.slice(1).map(whole))); }));
    $("check-rows").replaceChildren.apply($("check-rows"), c.rows.map(function (x) { return row([x.name + (x.used ? "" : ", not comparable"), x.diary.toFixed(1), x.official.toFixed(1)]); }));
  }

  function copy(hash, says) {
    var url = location.href.split("#")[0] + hash;
    history.replaceState(null, "", url);
    navigator.clipboard.writeText(url).then(function () { $(says).textContent = "Link copied."; }, function () { $(says).textContent = "The link is now in the address bar."; });
  }

  function get(path) { return fetch(path).then(function (x) { if (!x.ok) throw new Error(x.status); return x.json(); }); }

  Promise.all([get("data/index.json"), get("data/evidence.json")]).then(function (files) {
    var j = index = files[0];
    evidence = files[1];
    Object.keys(j.countries).forEach(function (code) {
      ["country", "fits-country", "plan-country"].forEach(function (id) { $(id).add(new Option(j.countries[code].name + (j.countries[code].estimate ? " (estimate)" : ""), code)); });
    });
    ["fits-country", "plan-country"].forEach(function (id) { $(id).value = "DE"; });
    ["fits-country", "fits-most"].forEach(function (id) { $(id).addEventListener("change", redrawFits); });
    ["plan-country", "plan-use", "plan-most"].forEach(function (id) { $(id).addEventListener("change", redrawPlan); });
    ["plan-step", "plan-react", "plan-bonus"].forEach(function (id) { $(id).addEventListener("input", redrawPlan); });
    $("plan-bonus").addEventListener("change", function () { $("plan-bonus").value = planBonus(); });
    $("plan-react").addEventListener("change", function () { $("plan-react").value = planReact(); });
    $("plan-step").addEventListener("change", function () { $("plan-step").value = Math.round(limit($("plan-step").value, 1, 20, STEP)); });
    $("plan-toggle").addEventListener("click", togglePlan);
    $("plan-copy").addEventListener("click", function () { copy(planLink(), "plan-copied"); });
    fillChecks();
    drawOffers();
    redrawFits();
    linkOffers();
    start();
    openPlan().catch(planFailed);
    window.addEventListener("hashchange", function () { if (PLAN.test(location.hash)) openPlan().catch(planFailed); else start(); });
    $("rule").addEventListener("input", function () { changed(); });
    $("rule").addEventListener("change", function () { write(read()); changed(); });
    $("rule").addEventListener("submit", function (e) { e.preventDefault(); });
    ["react", "yours"].forEach(function (id) { $(id).addEventListener("input", function () { changed(true); }); });
    document.querySelectorAll("[data-preset]").forEach(function (b) { b.addEventListener("click", function () { preset(b.dataset.preset); }); });
    $("count-toggle").addEventListener("click", function () {
      setCount(counting ? null : SEGMENTS.map(function (_, g) { return parseInt($("share-" + g).textContent, 10) || 0; }));
      changed(true);
      if (counting) $("count-0").focus();
    });
    countInputs().forEach(function (i) { i.addEventListener("input", function () { changed(true); }); });
    $("copy").addEventListener("click", function () { copy("#" + link(state), "copied"); });
    var width = 0;
    new ResizeObserver(function () { var w = $("chart").clientWidth; if (w && w !== width) { width = w; if (state && shown) drawField(shown, state); } }).observe($("chart"));
  }).catch(failed);
})();
