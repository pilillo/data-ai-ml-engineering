// Drive the built pages: NODE_PATH=<dir>/node_modules node tools/test_site.js
const { JSDOM, VirtualConsole } = require("jsdom"), fs = require("fs"), path = require("path"), assert = require("assert");
const ROOT = path.join(__dirname, ".."), BASE = "https://x.test/site/";
const cfg = require("../sources.json"), cat = require("../catalog.json");
const script = fs.readFileSync(path.join(ROOT, "assets/site.js"), "utf8");

function open(rel, store = {}) {
  const [p, query = ""] = rel.split("?");
  const html = fs.readFileSync(path.join(ROOT, p, "index.html"), "utf8").replace(/<script src=[^>]*><\/script>/, "");
  const vc = new VirtualConsole();
  vc.on("jsdomError", e => { throw e; });
  const w = new JSDOM(html, { url: BASE + p + (query && "?" + query), runScripts: "outside-only", virtualConsole: vc }).window;
  for (const [k, v] of Object.entries(store)) w.localStorage.setItem(k, v);
  w.eval(script);
  return w;
}
const shown = w => [...w.document.querySelectorAll("#results .card h3")].map(e => e.textContent);
const set = (w, name, value) => {
  const el = w.document.querySelector(`[name=${name}]`);
  el.value = value;
  assert.equal(el.value, value);
  el.dispatchEvent(new w.Event("input", { bubbles: true }));
};

const all = cat.collections.flatMap(c => c.courses.map(k => ({ ...k, ref: `${c.id}/${k.id}`, col: c })));

// search, filters, URL state
let w = open("");
assert(w.document.querySelector("#results").hidden && w.document.querySelector("#continue").hidden);
set(w, "q", "kafka");
assert(shown(w).includes("Apache Kafka Developer"));
assert.equal(new Set(shown(w)).size, shown(w).length);
assert(w.document.querySelector("#browse").hidden);
for (const k of all) {
  set(w, "q", k.title);
  assert(shown(w).includes(k.title), k.title);
}
set(w, "q", "MLA-C02");
assert(shown(w).includes("Machine Learning Engineer – Associate"));
set(w, "q", "object lock");
assert(w.document.querySelector("#results .hit").textContent.includes("Object Lock"));
set(w, "q", "zzzz");
assert.equal(w.document.querySelector("#results h2").textContent, "No courses match");
set(w, "q", "<img src=x>");
assert(!w.document.querySelector("#results img"));
set(w, "q", "");
assert(!w.document.querySelector("#browse").hidden && w.location.search === "");
for (const [name, field] of [["topic", "topics"], ["role", "roles"], ["level", "level"], ["type", "type"], ["vendor", "vendor"]]) {
  for (const option of [...w.document.querySelectorAll(`[name=${name}] option`)].slice(1)) {
    set(w, name, option.value);
    const want = all.filter(k => [].concat(k[field] || []).includes(option.value)).map(k => k.title);
    assert.deepEqual(shown(w).sort(), want.sort(), `${name}=${option.value}`);
  }
  set(w, name, "");
}
set(w, "topic", "Streaming");
set(w, "level", "Advanced");
const both = all.filter(k => (k.topics || []).includes("Streaming") && k.level === "Advanced").map(k => k.title).sort();
assert.deepEqual(shown(w).sort(), both);
assert.deepEqual(shown(open("?" + w.location.search.slice(1))).sort(), both);
assert(open("?topic=Nothing").document.querySelector("#results").hidden);

// saved progress: valid, none, empty and corrupt
const k = all.find(x => x.ref === "kafka/ccdak");
const answered = n => JSON.stringify({ s: Object.fromEntries(Array.from({ length: n }, (_, i) => [i, [1, 0]])) });
for (const [value, want] of [[answered(181), "50%"], [answered(9999), "100%"], [answered(1), "1%"], [answered(0), null], ["{", null], ["null", null], ['{"s":5}', null]]) {
  const store = { [k.storage_key]: value };
  const home = open("", store).document, page = open(`courses/${k.ref}/`, store).document;
  assert.equal(!home.querySelector("#continue").hidden, !!want, value.slice(0, 20));
  assert.equal(!page.querySelector("[data-progress]").hidden, !!want);
  if (want) {
    assert(page.querySelector("[data-progress] .pct").textContent.startsWith(want));
    assert.equal(page.querySelector(".side .btn").textContent, "Continue");
    assert.equal(home.querySelectorAll("#continue [data-key]:not([hidden])").length, 1);
  }
}

// every page, its breadcrumb and its internal links
const pages = ["", ...cat.collections.map(c => `collections/${c.id}/`), ...all.map(x => `courses/${x.ref}/`)];
for (const p of pages) {
  const d = open(p).document;
  for (const a of d.querySelectorAll("a[href], link[rel=stylesheet]")) {
    const u = new URL(a.getAttribute("href"), BASE + p);
    if (!u.href.startsWith(BASE)) continue;
    let file = path.join(ROOT, decodeURIComponent(u.pathname.slice("/site/".length)));
    if (u.pathname.endsWith("/")) file = path.join(file, "index.html");
    assert(fs.existsSync(file), `${p}: broken link ${a.getAttribute("href")}`);
    if (u.hash) assert(fs.readFileSync(file, "utf8").includes(`id=${u.hash.slice(1)}`), `${p}: no section ${u.hash}`);
  }
}
for (const c of cat.collections) {
  const also = cfg.collections.find(x => x.id === c.id).also || [];
  const want = [...c.courses.map(k => `${c.id}/${k.id}`), ...also];
  assert.deepEqual([...open(`collections/${c.id}/`).document.querySelectorAll(".card")].map(e => e.dataset.ref), want, c.id);
  const row = open("").document.querySelector(`#collections a[href="collections/${c.id}/"]`).textContent;
  assert(row.endsWith(`${want.length} course${want.length === 1 ? "" : "s"}`), row);
}
for (const x of all) {
  const d = open(`courses/${x.ref}/`).document;
  assert.equal(d.querySelector("h1").textContent, x.title);
  assert.equal(d.querySelectorAll(".crumb a").length, 2);
  assert.equal(d.querySelectorAll("details li").length, x.syllabus.reduce((n, s) => n + s.lessons.length, 0));
}
assert.equal(cfg.paths.length, open("").document.querySelectorAll(".path").length);
console.log(`ok: ${pages.length} pages, ${all.length} courses`);
