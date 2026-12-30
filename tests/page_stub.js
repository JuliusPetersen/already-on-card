/* A page without a browser: just enough DOM for app.js to write its sentences and tables. */
var nodes = {}, ready = [];
function node() {
  var own = { value: "", textContent: "", hidden: false, dataset: {}, children: [], className: "" };
  own.appendChild = function (c) { own.children.push(c); return c; };
  own.replaceChildren = function () { own.children = Array.prototype.slice.call(arguments); };
  own.addEventListener = function (type, f) { own["on" + type] = f; };
  own.classList = { add: function () {}, remove: function () {}, toggle: function () {} };
  return new Proxy(own, { get: function (o, k) { return k in o ? o[k] : k === Symbol.toPrimitive ? undefined : function () { return node(); }; } });
}
var types = ["each", "reach", "own"].map(function (t) { var n = node(); n.value = t; return n; });
var buttons = ["austria", "croatia", "personal"].map(function (p) { var n = node(); n.dataset.preset = p; return n; });
var document = {
  getElementById: function (id) { return nodes[id] || (nodes[id] = node()); },
  createElement: node, createElementNS: node, addEventListener: function () {},
  querySelector: function (q) {
    var t = /value=(\w+)/.exec(q);
    if (t) return { set checked(on) { types.forEach(function (n) { n.checked = n.value === t[1]; }); } };
    return /:checked/.test(q) ? types.find(function (n) { return n.checked; }) : node();
  },
  querySelectorAll: function (q) { return /data-preset/.test(q) ? buttons : []; }
};
var window = this, location = { hash: "", href: "" }, Option = function (t, v) { return { text: t, value: v }; };
var listeners = {};
window.addEventListener = function (type, f) { listeners[type] = f; };
var URLSearchParams = function (text) {
  var all = {};
  text.split("&").forEach(function (p) { p = p.split("="); if (p[0]) all[p[0]] = p[1]; });
  this.get = function (k) { return k in all ? all[k] : null; };
  this.has = function (k) { return k in all; };
};
var ResizeObserver = function () { this.observe = function () {}; };
var matchMedia = function () { return { matches: false, addEventListener: function () {} }; };
var setTimeout = function (f) { ready.push(f); return ready.length; }, clearTimeout = function (i) { ready[i - 1] = null; };
var fetch = function (path) { return Promise.resolve({ ok: true, json: function () { return JSON.parse(files[path]); } }); };
function settle() { var now = ready; ready = []; now.forEach(function (f) { if (f) f(); }); }
function seen(id) { var n = document.getElementById(id); return n.children.length ? n.children.map(function (r) { return r.children.map(function (c) { return c.textContent; }); }) : n.textContent; }
