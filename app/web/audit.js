// AuditPulse inside AETHER: everything its own page shows (who changed which file, when, with which program), in this look.
// AuditPulse stays the program that watches; this page only asks it. Paths are shown as plain text, never as page markup.
{
const B = window.brain;
if (B) {
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const press = (cls, text, go) => { const b = el("button", cls, text); b.type = "button"; b.onclick = go; return b; };
const STORE = "aether-audit", PAGE = 100, KEPT = 1000;
const WORD = { create: "Yaradıldı", delete: "Silindi", modify: "Dəyişdirildi", rename: "Ad dəyişdi", chmod: "İcazə dəyişdi", chown: "Sahib dəyişdi", denied: "Rədd edildi", attr: "Atribut" };
const TILES = ["", "create", "delete", "modify", "rename", "chmod", "chown", "denied"], KIND = { dir: "Qovluq", file: "Fayl", link: "Link" };
const MONTHS = "yanvar fevral mart aprel may iyun iyul avqust sentyabr oktyabr noyabr dekabr".split(" ");
const num = (n) => String(n || 0).replace(/\B(?=(\d{3})+$)/g, " ");
const two = (n) => String(n).padStart(2, "0");
const clock = (ts, s) => { const d = new Date(ts * 1000); return `${two(d.getHours())}:${two(d.getMinutes())}${s ? ":" + two(d.getSeconds()) : ""}`; };
const full = (ts) => { const d = new Date(ts * 1000); return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}, ${clock(ts, true)}`; };
const ago = (ts) => { const s = Date.now() / 1000 - ts; return s < 60 ? `${Math.max(1, Math.floor(s))} san əvvəl` : s < 3600 ? `${Math.floor(s / 60)} dəq əvvəl` : s < 86400 ? `${Math.floor(s / 3600)} saat əvvəl` : `${Math.floor(s / 86400)} gün əvvəl`; };
const cut = (p) => { const i = Math.max(p.lastIndexOf("\\"), p.lastIndexOf("/")); return i < 0 ? ["", p] : [p.slice(0, i < 3 ? 3 : i), p.slice(i + 1) || p]; };
const what = (e) => e.success ? (WORD[e.action] ? e.action : "attr") : "denied";
const person = (e) => e.auser || "sistem";
const api = async (path, body) => {
  const r = await fetch("/api/" + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const data = await r.json().catch(() => null);
  if (!r.ok || !data) throw Object.assign(new Error(data?.message || "Server cavab vermədi. AETHER-i yenidən açın."), { code: data?.code });
  return data;
};

let hidden = false; try { hidden = localStorage.getItem(STORE + "-hidden") === "1"; } catch { /* starts without them */ }
const want = { action: "", q: "", user: "", watch: "" };
let rows = [], top = 0, total = null, meta = null, stats = null, asked = 0, polls = 0, looks = 0, ticks = 0, typing = 0, polling = false, box = "";

const button = el("button", "panel ui", "Audit"); button.id = "auditbtn"; button.type = "button"; button.title = "AuditPulse: fayllarda kim, nə vaxt, nə etdi";
document.querySelector("#nexusbtn").after(button);
const panel = el("aside", "panel ui"); panel.id = "pulse"; panel.hidden = true; panel.setAttribute("aria-label", "AuditPulse");
panel.innerHTML = `
  <header><h2>AuditPulse</h2><p id="u-live" role="status"></p><button type="button" id="u-dirs">İzlənən qovluqlar</button><button type="button" id="u-wipe">Loqu təmizlə</button><button type="button" id="u-close" aria-label="Bağla">✕</button></header>
  <p id="u-msg" role="alert" hidden></p>
  <div id="u-stats" role="group" aria-label="Hadisənin növü"></div>
  <div id="u-top">
    <section><h3>Son 24 saat</h3><div id="u-chart"></div><p id="u-axis"></p></section>
    <section><h3>İstifadəçilər</h3><div id="u-users"></div></section>
    <section><h3>Ən çox toxunulan, 24 saat</h3><div id="u-paths"></div></section>
  </div>
  <div id="u-tools"><input type="search" id="u-q" placeholder="Fayl yolu və ya proqram axtar" autocomplete="off" spellcheck="false" aria-label="Hadisələrdə axtar">
    <select id="u-user" aria-label="İstifadəçi"></select><select id="u-watch" aria-label="Qovluq"></select>
    <label><input type="checkbox" id="u-hidden"> Gizli fayllar</label><button type="button" id="u-reset">Sıfırla</button></div>
  <div id="u-list" tabindex="-1"></div>
  <section id="u-box" hidden></section>`;
document.body.append(panel);
const $ = (id) => panel.querySelector("#u-" + id), list = $("list");
$("hidden").checked = hidden;

/* ---------- one event ---------- */
const row = (e, fresh) => {
  const k = what(e), [dir, name] = cut(e.path || ""), d = el("details", `ev is-${k}${fresh ? " fresh" : ""}`), head = el("summary");
  const kind = el("span", "kind", WORD[k]), file = el("span", "file"), time = el("time", "", clock(e.ts, true)), when = el("small", "", ago(e.ts)); when.dataset.ts = e.ts; time.title = full(e.ts); time.append(when);
  file.append(el("b", "", name + (e.ftype === "dir" ? "\\" : "")), el("small", "", e.path2 ? "→ " + e.path2 : k === "chown" && e.new_owner ? `${e.old_owner || "?"} → ${e.new_owner}` : dir));
  const program = el("span", "prog", e.comm || cut(e.exe || "")[1] || "—"); program.title = e.exe || "";
  head.append(kind, file, el("span", "who", person(e)), program, time); d.append(head);
  d.addEventListener("toggle", () => { if (d.open && !d.lastChild.matches(".more")) d.append(more(e)); });
  return d;
};
const more = (e) => {
  const m = el("dl", "more"), put = (k, v, cls) => { if (v) m.append(el("dt", "", k), el("dd", cls || "", v)); };
  put("Tam yol", e.path); put("Yeni yol", e.path2); put("Növ", KIND[e.ftype] || "Fayl"); put("Vaxt", full(e.ts));
  put("Kim etdi", e.auser || "sistem (istifadəçi adı qeyd olunmayıb)"); put("Hansı hüquqla", e.euser); put("Proqram", e.exe || "qeyd olunmayıb");
  put("Nəticə", e.success ? "Uğurlu" : "İcazə verilmədi", e.success ? "" : "bad"); put("İzlənən qovluq", meta?.watched.find((w) => w.key === e.watch)?.dir || e.watch);
  if (e.new_mode) put("İcazə", `${e.old_mode || "?"} → ${e.new_mode}`);
  if (e.new_owner) put("Sahib", `${e.old_owner || "?"} → ${e.new_owner}`);
  if (e.sd_new) { put("İcazələr əvvəl", e.sd_old || "?", "code"); put("İcazələr indi", e.sd_new, "code"); }
  put("Əmr", e.cmd, "code");
  const near = el("dd"); near.append(press("", "Bu faylın bütün hadisələri", () => { want.q = $("q").value = e.path; refresh(); })); m.append(el("dt"), near);
  return m;
};
const foot = (full) => { list.querySelector(".foot")?.remove(); if (!rows.length) list.replaceChildren(el("p", "foot", "Bu seçimə uyğun hadisə yoxdur.")); else if (full) { const b = press("foot", "Daha çox göstər", older); list.append(b); } };

/* ---------- asking AuditPulse ---------- */
const query = (extra) => { const p = new URLSearchParams(); Object.entries({ ...want, ...extra }).forEach(([k, v]) => { if (v) p.set(k, v); }); if (hidden) p.set("hidden", "1"); return "pulse/events?" + p; };
const say = (text, code) => {
  $("msg").replaceChildren(text || ""); $("msg").hidden = !text;
  if (code === "locked") { const a = el("a", "", "Öz səhifəsini aç"); a.href = "http://localhost:8088/"; a.target = "_blank"; a.rel = "noreferrer"; $("msg").append(" ", a); }
};
const live = (ok) => { $("live").textContent = (meta ? meta.host + " · " : "") + (ok ? "canlı" : "bağlantı yoxdur"); $("live").classList.toggle("off", !ok); };
let held = 0; // a message that stays for a while
const failed = (e) => { live(false); say(e.message, e.code); };
const works = () => { live(true); if (performance.now() > held) say(meta?.security_log === "unavailable" ? "Windows-un təhlükəsizlik jurnalı oxunmur: kimin və hansı proqramın etdiyi görünməyəcək." : ""); };
const refresh = async () => {
  const mine = ++asked; tiles();
  try {
    const got = await api(query({ limit: PAGE })); if (mine !== asked) return;
    rows = got; top = got[0]?.id || 0; list.replaceChildren(...got.map((e) => row(e))); list.scrollTop = 0; foot(got.length === PAGE); works();
  } catch (e) { if (mine === asked) failed(e); }
};
const older = async () => {
  const mine = asked, last = list.querySelector(".foot"); if (last) last.disabled = true;
  try { const got = await api(query({ before_id: rows.at(-1).id, limit: PAGE })); if (mine !== asked) return; rows = rows.concat(got); list.append(...got.map((e) => row(e))); foot(got.length === PAGE); }
  catch (e) { if (last) last.disabled = false; failed(e); }
};
const poll = async () => {
  if (polling || document.hidden || box === "wiping") return;
  polling = true; const mine = asked;
  try {
    const got = await api(query({ after_id: top, limit: 200 }));
    if (mine === asked && !panel.hidden) {
      works();
      if (got.length) {
        // While someone reads further down, the list must not move under their eyes.
        const away = list.scrollTop > 4, tall = list.scrollHeight;
        if (!rows.length) list.replaceChildren();
        top = got[0].id; rows = got.concat(rows); list.prepend(...got.map((e) => row(e, true)));
        if (rows.length > KEPT) { const all = list.querySelectorAll(".ev"); rows.length = KEPT; for (let i = KEPT; i < all.length; i++) all[i].remove(); foot(true); }
        if (away) list.scrollTop += list.scrollHeight - tall;
        measure();
      }
    }
  } catch (e) { if (mine === asked) failed(e); }
  polling = false;
};
const about = async () => {
  try { meta = await api("pulse/meta"); } catch (e) { return failed(e); }
  const pick = $("watch"); pick.replaceChildren(new Option("Bütün qovluqlar", ""), ...meta.watched.map((w) => new Option(w.dir, w.key))); pick.value = want.watch; if (pick.selectedIndex < 0) pick.value = want.watch = "";
  if (box === "dirs") dirs();
};
const measure = async () => {
  try {
    stats = await api("pulse/stats" + (hidden ? "?hidden=1" : ""));
    const less = total !== null && stats.total < total - 200 && hidden === measure.hidden; total = stats.total; measure.hidden = hidden;
    draw(); if (less) refresh(); // the log was cleared or AuditPulse started anew: its numbering begins again
  } catch { /* the next look at the events says what is wrong */ }
};

/* ---------- the numbers ---------- */
const tiles = () => {
  const count = stats ? { "": stats.total, denied: stats.denied, ...stats.by_action } : {};
  $("stats").replaceChildren(...TILES.map((k) => { const b = press(k ? "is-" + k : "", "", () => { want.action = want.action === k ? "" : k; refresh(); }); b.setAttribute("aria-pressed", want.action === k); b.append(el("span", "", k ? WORD[k] : "Hamısı"), el("b", "", stats ? num(count[k]) : "…")); return b; }));
};
const rank = (into, items, go, on) => {
  const most = Math.max(1, ...items.map((x) => x.n));
  into.replaceChildren(...items.map((x) => { const b = press("rank", "", () => go(x)), bar = el("i"); bar.style.width = `${100 * x.n / most}%`; b.title = x.title; b.setAttribute("aria-pressed", on(x)); b.append(el("span", "", x.name), el("b", "", num(x.n)), bar); return b; }));
  if (!items.length) into.append(el("p", "", "Hələ məlumat yoxdur"));
};
const draw = () => {
  tiles();
  const now = Math.floor(stats.now / 3600), by = new Map(stats.hours.map((h) => [h.h, h.n])), hours = Array.from({ length: 24 }, (_, i) => now - 23 + i), most = Math.max(1, ...hours.map((h) => by.get(h) || 0));
  $("chart").replaceChildren(...hours.map((h) => { const n = by.get(h) || 0, slot = el("div"), bar = el("i"); slot.dataset.tip = `${clock(h * 3600)}–${clock(h * 3600 + 3600)}: ${num(n)} hadisə`; slot.tabIndex = 0; slot.setAttribute("role", "img"); slot.setAttribute("aria-label", slot.dataset.tip); bar.style.height = n ? Math.max(4, 100 * n / most) + "%" : "1px"; slot.append(bar); return slot; }));
  $("axis").replaceChildren(el("span", "", clock(hours[0] * 3600)), el("span", "", clock(hours[12] * 3600)), el("span", "", "indi"));
  rank($("users"), stats.users.slice(0, 5).map((u) => ({ n: u.n, name: u.user, title: u.user === "sistem" ? "Windows bu hadisələrdə istifadəçi adı verməyib" : u.user, id: u.user })), (x) => { want.user = $("user").value = want.user === x.id ? "" : x.id; draw(); refresh(); }, (x) => want.user === x.id);
  rank($("paths"), stats.top_paths.slice(0, 5).map((p) => ({ n: p.n, name: cut(p.path)[1], title: p.path, id: p.path })), (x) => { want.q = $("q").value = want.q === x.id ? "" : x.id; draw(); refresh(); }, (x) => want.q === x.id);
  const pick = $("user"), names = [...new Set([...stats.users.map((u) => u.user), ...(want.user ? [want.user] : [])])].sort();
  if (document.activeElement !== pick) { pick.replaceChildren(new Option("Bütün istifadəçilər", ""), ...names.map((n) => new Option(n, n))); pick.value = want.user; }
};

/* ---------- the watched folders, and clearing the log ---------- */
const show = (name, ...parts) => { box = name; $("box").replaceChildren(...parts); $("box").hidden = !name; panel.classList.toggle("boxed", !!name); };
const hide = () => show("");
const copy = (text) => { const line = el("div", "copy"), b = press("", "Kopyala", async () => { try { await navigator.clipboard.writeText(text); b.textContent = "Kopyalandı"; } catch { getSelection().selectAllChildren(line.firstChild); } }); line.append(el("code", "", text), b); return line; };
const dirs = () => {
  const ul = el("ul"); (meta?.watched || []).forEach((w) => { const li = el("li"); li.append(el("code", "", w.dir), press("", "Hadisələri göstər", () => { want.watch = $("watch").value = w.key; hide(); refresh(); })); ul.append(li); });
  if (!ul.children.length) ul.append(el("li", "", "Heç bir qovluq izlənmir."));
  const add = el("div"); const fill = (dir) => add.replaceChildren(copy(`.\\windows\\Install-AuditPulse.ps1 -Watch "${dir}"`), el("p", "", "İzləməni dayandırmaq üçün:"), copy(`.\\windows\\Install-AuditPulse.ps1 -Unwatch "${dir}"`)); fill("C:\\qovluq\\yolu");
  const more = el("div", "chips"); (meta?.suggestions || []).forEach((s) => more.append(press("", "+ " + s, () => fill(s))));
  show("dirs", el("h3", "", "İzlənən qovluqlar"), el("p", "", "Yalnız bu qovluqlarda və onların alt qovluqlarında baş verən dəyişikliklər görünür."), ul,
    el("h3", "", "Qovluq əlavə et və ya çıxar"), el("p", "", `Siyahını yalnız administrator dəyişir ki, başqa proqram izləməni söndürə bilməsin. PowerShell-i administrator kimi açıb AuditPulse qovluğunda (fayl-audit) bu əmri işlədin. Ən çoxu ${meta?.max_watches || 16} qovluq.`),
    add, ...(more.children.length ? [el("p", "", "Kompüterinizdə olan tövsiyələr:"), more] : []), press("back", "Geri", hide));
};
const wipe = (wrong) => {
  const yes = press("yes", "Birdəfəlik sil", async () => {
    show("wiping", el("h3", "", "Loq təmizlənir…"), el("p", "", "Windows administrator icazəsi soruşacaq. Pəncərə arxada qala bilər, tapşırıqlar panelinə baxın."));
    try { await api("pulse", { clear: true }); hide(); total = null; stats = null; rows = []; top = 0; about(); await refresh(); measure(); say("Loq təmizləndi, AuditPulse yenidən izləyir."); held = performance.now() + 8000; }
    catch (e) { wipe(e.message); }
  });
  const ask = el("div", "ask"); ask.append(press("", "Ləğv et", hide), yes);
  const p = el("p", "", "AuditPulse-un topladığı bütün hadisələr (gizli fayllarınkı da) və onun texniki jurnalı silinəcək. Bunu geri qaytarmaq olmur.");
  show("wipe", el("h3", "", "Loqu təmizlə"), p, el("p", "", "Fayllarınıza, izlənən qovluqların siyahısına və Windows-un öz təhlükəsizlik jurnalına toxunulmur. Təmizləmə vaxtı izləmə bir neçə saniyə dayanır, sonra özü davam edir."), ...(wrong ? [Object.assign(el("p", "bad", wrong), { role: "alert" })] : []), ask);
};
$("dirs").onclick = () => box === "dirs" ? hide() : dirs(); $("wipe").onclick = () => { if (box !== "wiping") box === "wipe" ? hide() : wipe(); };

/* ---------- the filters ---------- */
$("q").addEventListener("input", () => { clearTimeout(typing); typing = setTimeout(() => { want.q = $("q").value.trim(); refresh(); }, 300); });
$("user").onchange = (e) => { want.user = e.target.value; refresh(); }; $("watch").onchange = (e) => { want.watch = e.target.value; refresh(); };
$("hidden").onchange = (e) => { hidden = e.target.checked; try { localStorage.setItem(STORE + "-hidden", hidden ? "1" : "0"); } catch { /* not kept */ } refresh(); measure(); };
$("reset").onclick = () => { Object.assign(want, { action: "", q: "", user: "", watch: "" }); $("q").value = $("user").value = $("watch").value = ""; if (stats) draw(); refresh(); };

/* ---------- opening and closing ---------- */
const save = () => { try { sessionStorage.setItem(STORE, panel.hidden ? "" : "1"); } catch { /* not kept */ } };
const close = () => { if (panel.hidden) return; panel.hidden = true; if (box !== "wiping") hide(); [polls, looks, ticks].forEach(clearInterval); document.body.classList.remove("pulse"); B.reframe(); save(); };
const open = () => {
  if (!panel.hidden) return;
  window.aetherAgents?.close(); window.aetherFiles?.close(); window.aetherNexus?.close();
  if (B.busy) B.clear();
  B.setShape(1); B.wake(false); // the head stands beside the page, its brain asleep
  panel.hidden = false; document.body.classList.add("pulse"); B.reframe(); save();
  about(); refresh(); measure();
  polls = setInterval(poll, 2500); looks = setInterval(() => { if (!document.hidden && box !== "wiping") measure(); }, 15000);
  ticks = setInterval(() => list.querySelectorAll("small[data-ts]").forEach((s) => { s.textContent = ago(+s.dataset.ts); }), 30000);
};
button.onclick = open; $("close").onclick = close;
new MutationObserver(() => { if (!document.querySelector("#info").hidden) close(); }).observe(document.querySelector("#info"), { attributes: true, attributeFilter: ["hidden"] });
addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) { e.stopImmediatePropagation(); document.activeElement?.blur(); if (box && box !== "wiping") hide(); else close(); } }, true);
window.aetherAudit = { open, close, get isOpen() { return !panel.hidden; } };
let was = ""; try { was = sessionStorage.getItem(STORE); } catch { /* closed */ }
if (was) open();
}
}
