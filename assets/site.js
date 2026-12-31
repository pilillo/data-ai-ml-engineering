// Search, filters and saved progress. The pages are complete without this file.
(() => {
  const $ = s => document.querySelector(s), $$ = s => [...document.querySelectorAll(s)];

  // The trainers live on the same origin and keep answered questions in state.s. Read only.
  const seen = el => {
    const total = +el.dataset.total;
    if (!el.dataset.key || !total) return 0;
    try {
      const s = JSON.parse(localStorage.getItem(el.dataset.key)).s;
      const n = s && typeof s === "object" ? Object.keys(s).length : 0;
      return n ? Math.max(1, Math.min(100, Math.round(n * 100 / total))) : 0;
    } catch (e) { return 0; }
  };
  const fill = (box, p) => {
    box.querySelector(".meter div").style.width = p + "%";
    box.querySelector(".meter").setAttribute("aria-label", p + "% of questions seen");
    box.querySelector(".pct").textContent = p + "% of questions seen";
    box.hidden = false;
  };

  const progress = $("[data-progress]");
  if (progress) {
    const p = seen(progress);
    if (p) { fill(progress, p); $(".side .btn").textContent = "Continue"; }
  }
  let any = false;
  $$("#continue [data-key]").forEach(el => { const p = seen(el); if (p) { fill(el, p); any = true; } });
  if (any) $("#continue").hidden = false;

  const form = $("form.find");
  if (!form) return;
  const index = JSON.parse($("#search-index").textContent);
  const fields = [...form.querySelectorAll("input, select")];
  const results = $("#results"), browse = $("#browse"), grid = results.querySelector(".grid");
  const cards = new Map();
  $$("#browse .card").forEach(c => { if (!cards.has(c.dataset.ref)) cards.set(c.dataset.ref, c); });

  const apply = () => {
    const f = Object.fromEntries(fields.map(e => [e.name, e.value.trim()]));
    fields.forEach(e => e.tagName === "SELECT" && e.classList.toggle("on", !!e.value));
    const active = Object.entries(f).filter(e => e[1]);
    const query = new URLSearchParams(active).toString();
    history.replaceState(null, "", location.pathname + (query ? "?" + query : "") + (active.length ? "" : location.hash));
    browse.hidden = !!active.length;
    results.hidden = !active.length;
    if (!active.length) return;

    const words = (f.q || "").toLowerCase().split(/\s+/).filter(Boolean);
    const has = text => words.every(w => text.toLowerCase().includes(w));
    const found = [];
    for (const k of index) {
      if (fields.some(e => e.tagName === "SELECT" && e.value && !k[e.name].includes(e.value))) continue;
      const everything = k.text + "\n" + k.items.join("\n");
      if (!words.every(w => everything.toLowerCase().includes(w))) continue;
      const direct = has(k.text);
      found.push({ ref: k.ref, rank: direct ? 0 : 1, hit: direct ? "" : k.items.find(has) || "" });
    }
    found.sort((a, b) => a.rank - b.rank);
    grid.replaceChildren(...found.map(r => {
      const card = cards.get(r.ref).cloneNode(true);
      if (r.hit) {
        const p = document.createElement("p");
        p.className = "hit";
        p.textContent = "Includes: " + r.hit;
        card.querySelector(".nums").before(p);
      }
      return card;
    }));
    results.querySelector("h2").textContent = found.length ? found.length + (found.length === 1 ? " course" : " courses") : "No courses match";
    results.querySelector(".none").hidden = !!found.length;
  };

  const params = new URLSearchParams(location.search);
  fields.forEach(e => {
    e.value = params.get(e.name) || "";
    if (e.tagName === "SELECT" && e.selectedIndex < 0) e.value = "";
  });
  form.addEventListener("submit", e => e.preventDefault());
  form.addEventListener("input", apply);
  if (fields.some(e => e.value)) apply();
})();
