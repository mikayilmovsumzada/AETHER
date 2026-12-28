// NEXUS: the user's own services around the head, how each one is, and what talks to what.
{
const B = window.brain;
if (B) {
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const STORE = "aether-nexus", NS = "http://www.w3.org/2000/svg";
const WORD = { ok: "işləyir", warn: "diqqət", bad: "problem", none: "məlum deyil" };
let data = null, picked = null, timer = 0;

const button = el("button", "panel ui", "NEXUS"); button.id = "nexusbtn"; button.type = "button";
const badge = el("span", "badge"); badge.hidden = true; button.append(badge);
document.querySelector("#corner").prepend(button);
const page = el("section", "ui"); page.id = "nexus"; page.hidden = true; page.setAttribute("aria-label", "NEXUS");
page.innerHTML = `
  <svg id="n-lines" aria-hidden="true"></svg>
  <header class="panel"><h2>NEXUS</h2><p id="n-sum" role="status"></p><button type="button" id="n-again">Yenidən yoxla</button><button type="button" id="n-close" aria-label="Bağla">✕</button></header>
  <div class="col" data-side="left"></div><div class="col" data-side="right"></div>`;
document.body.append(page);
const $ = (s) => page.querySelector(s), svg = $("#n-lines");
const wide = () => innerWidth >= 900;
const save = () => { try { sessionStorage.setItem(STORE, page.hidden ? "" : "1"); } catch { /* not kept */ } };
const clock = (ts) => new Date(ts * 1000).toLocaleTimeString("az", { hour: "2-digit", minute: "2-digit" });

/* ---------- the nodes ---------- */
const card = (n) => {
  const box = el("article", "node panel is-" + n.state), head = el("button", "head"); head.type = "button"; box.dataset.id = n.id;
  head.setAttribute("aria-expanded", n.id === picked);
  head.append(el("i"), el("b", "", n.name), el("small", "", n.text)); box.append(head);
  head.onclick = () => { picked = picked === n.id ? null : n.id; draw(); page.querySelector(`[data-id="${CSS.escape(n.id)}"] .head`)?.focus({ preventScroll: true }); };
  if (n.id !== picked) return box;
  const more = el("div", "more"), name = (id) => data.nodes.find((x) => x.id === id).name;
  if (n.about) more.append(el("p", "", n.about));
  n.rows.forEach(([k, v]) => { const p = el("p", "", v); p.prepend(el("span", "", k + ": ")); more.append(p); });
  if (n.since) more.append(el("p", "", `Bu vəziyyət saat ${clock(n.since)}-dən bəri belədir.`));
  data.links.filter((l) => l[0] === n.id || l[1] === n.id).forEach(([from, to, what]) => more.append(el("p", "tie", from === n.id ? `→ ${name(to)}: ${what}` : `← ${name(from)}: ${what}`)));
  if (n.open) { const a = el("a", "", "Aç"); a.href = n.open; a.target = "_blank"; a.rel = "noreferrer"; more.append(a); }
  if (n.view === "audit") { const b = el("button", "", "Aç"); b.type = "button"; b.onclick = () => window.aetherAudit?.open(); more.append(b); }
  box.append(more);
  return box;
};
const draw = () => {
  const count = (state) => data ? data.nodes.filter((n) => n.state === state).length : 0, bad = count("bad"), warn = count("warn");
  badge.hidden = !(bad + warn); badge.textContent = bad + warn; badge.classList.toggle("bad", bad > 0);
  button.title = bad + warn ? `${bad + warn} xidmətə baxmaq lazımdır` : "";
  if (page.hidden || !data) return;
  const none = count("none"), words = [];
  if (bad) words.push(`${bad} problem`); if (warn) words.push(`${warn} diqqət`); if (!bad && !warn && count("ok")) words.push("hər şey qaydasındadır");
  if (none) words.push(`${none} yoxlanmır`);
  $("#n-sum").textContent = data.error || (data.nodes.length ? `${words.join(", ")}${data.checked ? ` · ${clock(data.checked)}` : ""}` : "yoxlanır…");
  $("#n-again").disabled = data.checking; $("#n-again").textContent = data.checking ? "Yoxlanır…" : "Yenidən yoxla";
  page.querySelectorAll(".col").forEach((col) => {
    const top = col.scrollTop; col.replaceChildren();
    data.zones.filter((z) => z.side === col.dataset.side).forEach((z) => {
      const list = data.nodes.filter((n) => n.zone === z.id); if (!list.length) return;
      col.append(el("h3", "", z.name), ...list.map(card));
    });
    col.scrollTop = top;
  });
  lines();
};

/* ---------- the lines: real connections only ---------- */
const lines = () => {
  svg.replaceChildren(); if (!data || !wide() || page.hidden) return;
  const place = {};
  page.querySelectorAll(".node").forEach((box) => {
    const r = box.querySelector(".head").getBoundingClientRect(), col = box.closest(".col"), c = col.getBoundingClientRect(), left = col.dataset.side === "left";
    place[box.dataset.id] = { left, x: left ? r.right + 1 : r.left - 1, y: Math.min(c.bottom, Math.max(c.top, r.top + r.height / 2)) };
  });
  const state = Object.fromEntries(data.nodes.map((n) => [n.id, n.state])), mid = innerWidth / 2;
  data.links.forEach(([from, to]) => {
    const a = place[from], b = place[to]; if (!a || !b) return;
    const bend = a.left === b.left ? Math.min(150, 34 + Math.abs(a.y - b.y) * 0.42) : 0, out = (p) => p.x + (p.left ? 1 : -1) * (bend || Math.abs(mid - p.x) * 0.9);
    const d = `M${a.x} ${a.y}C${out(a)} ${a.y} ${out(b)} ${b.y} ${b.x} ${b.y}`;
    const worst = [state[from], state[to]], tone = worst.includes("bad") ? "bad" : worst.includes("warn") ? "warn" : worst.includes("none") ? "none" : "ok";
    const mine = !picked ? "" : from === picked || to === picked ? " on" : " off";
    for (const cls of ["wire", "flow"]) { const p = document.createElementNS(NS, "path"); p.setAttribute("d", d); p.setAttribute("class", `${cls} ${tone}${mine}`); p.setAttribute("pathLength", "100"); svg.append(p); }
  });
};
addEventListener("resize", () => { if (!page.hidden) draw(); });
page.querySelectorAll(".col").forEach((col) => col.addEventListener("scroll", lines));

/* ---------- asking the server ---------- */
const ask = async (again) => {
  clearTimeout(timer);
  let next = 60000;
  try {
    const r = await fetch("/api/nexus" + (again ? "?now=1" : "")); if (!r.ok) throw 0;
    data = await r.json(); if (data.checking) next = 700;
    draw();
  } catch { if (!page.hidden) $("#n-sum").textContent = "Server cavab vermədi. AETHER-i yenidən açın."; }
  clearTimeout(timer); timer = setTimeout(() => ask(), next);
};
$("#n-again").onclick = () => ask(true);

/* ---------- opening and closing ---------- */
const close = () => { if (page.hidden) return; page.hidden = true; picked = null; document.body.classList.remove("nexus"); B.reframe(); save(); };
const open = () => {
  window.aetherAgents?.close(); window.aetherFiles?.close(); window.aetherAudit?.close();
  if (B.busy) B.clear();
  B.setShape(1); B.wake(false); // the head stands in the middle, its brain asleep
  page.hidden = false; document.body.classList.add("nexus"); B.reframe(); save(); draw(); ask();
};
button.onclick = open; $("#n-close").onclick = close;
page.addEventListener("click", (e) => { if (picked && (e.target === page || e.target.classList.contains("col"))) { picked = null; draw(); } });
new MutationObserver(() => { if (!document.querySelector("#info").hidden) close(); }).observe(document.querySelector("#info"), { attributes: true, attributeFilter: ["hidden"] });
addEventListener("keydown", (e) => { if (e.key === "Escape" && !page.hidden) { e.stopImmediatePropagation(); document.activeElement?.blur(); if (picked) { picked = null; draw(); } else close(); } }, true);

window.aetherNexus = { open, close, get isOpen() { return !page.hidden; } };
let was = ""; try { was = sessionStorage.getItem(STORE); } catch { /* closed */ }
if (was) open(); else ask(); // the badge knows about trouble even when the map of services is closed
}
}
