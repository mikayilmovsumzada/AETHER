// The file panel: look into the allowed folders, move, rename, make folders and delete. Every change is shown first
// and happens only after the person's click. Names are shown as plain text, never as page markup.
{
const B = window.brain;
if (B) {
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const STORE = "aether-files";
const WORDS = { mkdir: ["Yeni qovluq", "yaradıldı", "Qovluğu yarat"], move: ["Köçürüləcək", "köçürüldü", "Köçür"], rename: ["Adı dəyişəcək", "adı dəyişdi", "Adını dəyiş"], delete: ["Silinəcək", "silindi", "Sil"], restore: ["Köhnə yerinə qaytarılacaq", "qaytarıldı", "Geri qaytar"], write: ["Mətn dəyişəcək", "dəyişdirildi", "Yadda saxla"], create: ["Yeni fayl", "yaradıldı", "Faylı yarat"] };
// Writing keeps the old text in the trash; where there was none, the file is new.
const verb = (o) => o.op === "write" && (o.new || o.new == null && !o.trash) ? "create" : o.op;
let saved = {}, data = null, picked = new Set(), moving = null, naming = null, plan = null, bins = null, edit = null, sure = false, asked = 0, keeper = ""; // keeper: the folder the trash is in; bins: the trash is shown instead of a folder
try { saved = JSON.parse(sessionStorage.getItem(STORE)) || {}; } catch { /* starts empty */ }
// Unsaved texts, one for each folder: a text must never end up in another one.
const drafts = saved.drafts ||= {};

const button = el("button", "panel ui", "Fayllar"); button.id = "filesbtn"; button.type = "button";
document.querySelector("#agentsbtn").before(button);
const panel = el("aside", "panel ui"); panel.id = "fs"; panel.hidden = true; panel.setAttribute("aria-label", "Fayllar");
panel.innerHTML = `
  <header><h2>Fayllar</h2><button type="button" class="x" aria-label="Bağla">✕</button></header>
  <div id="f-roots" role="group" aria-label="Qovluq" hidden></div>
  <nav id="f-path" aria-label="Yol"></nav>
  <div id="f-tools"></div>
  <form id="f-name" autocomplete="off" hidden><input type="text" maxlength="200" spellcheck="false"><button type="button" class="no">Ləğv et</button><button type="submit" class="yes">Davam</button></form>
  <p id="f-msg" role="status"></p>
  <div id="f-ext"></div>
  <ul id="f-list"></ul>
  <section id="f-edit" aria-label="Mətn redaktoru" hidden><h3></h3><p></p><textarea spellcheck="false" wrap="soft"></textarea><div class="ask"><button type="button" class="no">Bağla</button><span></span><button type="button" class="yes">Dəyişikliyə bax</button></div></section>
  <section id="f-plan" aria-label="Təsdiq" hidden></section>`;
document.body.append(panel);
const $ = (s) => panel.querySelector(s), list = $("#f-list"), tools = $("#f-tools"), form = $("#f-name"), input = $("#f-name input"), sheet = $("#f-plan"), editor = $("#f-edit"), area = $("#f-edit textarea");

const save = () => { saved.filters = [...filters].map(([k, on]) => [k, [...on]]); try { sessionStorage.setItem(STORE, JSON.stringify({ open: !panel.hidden, root: saved.root, path: saved.path, filters: saved.filters, said: saved.said, drafts: Object.fromEntries(Object.entries(drafts).filter(([, d]) => !d.private)) })); } catch { /* not kept */ } };
// The message is kept: the map reloads the page by itself a moment after files change.
const tell = (text, bad) => { saved.said = text ? [text, !!bad] : null; $("#f-msg").textContent = text || ""; $("#f-msg").classList.toggle("bad", !!bad); save(); };
const api = async (path, body) => {
  let r; try { r = await fetch("/api/" + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined); } catch { throw new Error("Server cavab vermədi. AETHER-i yenidən açın."); }
  const got = await r.json().catch(() => null); if (!r.ok) throw Object.assign(new Error(got?.message || "Sorğu alınmadı."), { code: got?.code }); return got;
};
const root = () => data?.roots.find((r) => r.id === data.root);
const leaf = (p) => p.split("/").pop();
const join = (dir, name) => (dir ? dir + "/" : "") + name;
const size = (n) => n < 1024 ? `${n} B` : n < 1048576 ? `${Math.round(n / 1024)} KB` : `${(n / 1048576).toFixed(1).replace(".", ",")} MB`;
const date = (t) => { const d = new Date(t * 1000), two = (n) => String(n).padStart(2, "0"); return `${two(d.getDate())}.${two(d.getMonth() + 1)}.${d.getFullYear()}`; };
// One operation in words; the journal uses the same ones.
const where = (op) => op.op === "move" ? `${op.path} → ${op.to.split("/").slice(0, -1).join("/") || root()?.name || "əsas qovluq"}` : op.op === "rename" ? `${op.path} → ${leaf(op.to)}` : op.path;
const summary = (ops) => { const n = {}; ops.forEach((o) => { n[verb(o)] = (n[verb(o)] || 0) + 1; }); return Object.entries(n).map(([k, c]) => c === 1 ? `«${leaf(ops.find((o) => verb(o) === k).path)}» ${WORDS[k][1]}` : `${c} element ${WORDS[k][1]}`).join(", "); };

/* ---------- the folder ---------- */
let wide = false;
// The filter belongs to one folder. What it hides must not stay selected: nobody should delete a file they cannot see.
const filters = new Map(saved.filters?.map(([k, on]) => [k, new Set(on)]) || []), spot = () => `${data.root}:${data.path}`;
const fits = (e) => { const on = filters.get(spot()); return e.dir || !on?.size || on.has(B.extOf(e.name)); };
const picker = B.extFilter((next) => { next.size ? filters.set(spot(), next) : filters.delete(spot()); data.entries.forEach((e) => { if (!fits(e)) picked.delete(e.path); }); save(); draw(); list.scrollTop = 0; });
$("#f-ext").append(picker.b, picker.pane);
const free = (e) => !e.closed && !e.fixed && root()?.writable;
const draw = () => {
  if (!data) return;
  const many = data.roots.length > 1; $("#f-roots").hidden = !many;
  if (many) $("#f-roots").replaceChildren(...data.roots.map((r) => { const b = el("button", "", r.name); b.type = "button"; b.setAttribute("aria-pressed", r.id === data.root); b.disabled = !!(moving || edit || plan || naming); b.onclick = () => go("", r.id).then(resume); return b; }));
  const parts = data.path ? data.path.split("/") : [], path = $("#f-path"); path.replaceChildren();
  [root().name, ...(bins ? [] : parts)].forEach((name, i) => { if (i) path.append(el("span", "", "›")); const b = el("button", "", name); b.type = "button"; b.disabled = i === parts.length && !bins; b.onclick = () => go(parts.slice(0, i).join("/")); path.append(b); });
  if (bins) { const b = el("button", "", "Zibil"); b.type = "button"; b.disabled = true; path.append(el("span", "", "›"), b); }
  path.scrollLeft = path.scrollWidth;
  const hidden = !!plan || !!naming || !!edit; list.hidden = path.hidden = !!plan || !!edit; tools.hidden = hidden; editor.hidden = !edit || !!plan;
  if (panel.classList.toggle("wide", !!edit) !== wide) { wide = !wide; B.reframe(); } form.hidden = !naming; sheet.hidden = !plan;
  const seen = bins ? [] : data.entries.filter(fits), box = $("#f-ext"); box.hidden = hidden || !!bins || !!moving;
  if (!box.hidden) picker.set(data.entries.filter((e) => !e.dir).map((e) => e.name), filters.get(spot()) || new Set());
  list.replaceChildren(...(bins ? bins.map(bin) : seen.map(row)));
  if (!bins && data.entries.length && !seen.length) list.append(el("li", "none", "Bu uzantıda fayl yoxdur."));
  if (!(bins || data.entries).length) list.append(el("li", "none", bins ? "Zibil boşdur." : "Bu qovluq boşdur."));
  bar();
};
const row = (e) => {
  const li = el("li", (e.dir ? "dir" : "file") + (e.closed ? " closed" : "")), can = free(e) && !moving;
  const box = el("input"); box.type = "checkbox"; box.checked = picked.has(e.path); box.disabled = !can; box.setAttribute("aria-label", `Seç: ${e.name}`);
  box.onchange = () => { box.checked ? picked.add(e.path) : picked.delete(e.path); li.classList.toggle("on", box.checked); bar(); };
  li.classList.toggle("on", box.checked);
  const name = el("button", "name"); name.type = "button"; name.append(el("b", "", e.name), el("small", "", e.closed ? "bağlı" : e.dir ? "qovluq" : `${size(e.size)} · ${date(e.modified)}`)); name.title = e.name;
  name.disabled = e.closed || (!e.dir && !can) || !!moving?.includes(e.path);
  name.onclick = () => { if (e.dir) go(e.path); else box.click(); };
  li.append(box, name);
  return li;
};
const bin = (b) => {
  const li = el("li", "file"), name = el("button", "name"), first = b.items[0]; name.type = "button";
  name.append(el("b", "", leaf(first.path) + (b.items.length > 1 ? ` və daha ${b.items.length - 1}` : "")), el("small", "", `${date(b.ts)} ${new Date(b.ts * 1000).toLocaleTimeString("az", { hour: "2-digit", minute: "2-digit" })}`));
  name.title = b.items.map((x) => x.path).join("\n"); name.onclick = () => bring(b); li.append(name);
  return li;
};
const openTrash = async (quiet) => {
  const mine = ++asked;
  try { const got = await api("trash?root=" + encodeURIComponent(data.root)); if (mine !== asked) return; bins = got.bins; keeper = got.keeper; plan = naming = null; picked.clear(); if (!quiet) tell(""); draw(); } catch (e) { tell(e.message, true); }
};
const act = (text, cls, run, off) => { const b = el("button", cls, text); b.type = "button"; b.onclick = run; b.disabled = !!off; return b; };
const bar = () => {
  tools.replaceChildren();
  const fixed = data.fixed;
  if (bins) { tools.append(el("p", "", bins.length ? "Paneldən silinənlər. Geri qaytarmaq üçün birini seçin." : "Paneldən hələ heç nə silinməyib və ya hamısı qaytarılıb.")); return; }
  if (moving) {
    const from = moving[0].split("/").slice(0, -1).join("/");
    tools.append(el("p", "", `${moving.length === 1 ? `«${leaf(moving[0])}»` : `${moving.length} element`} köçürülür. Hədəf qovluğu açın.`), act("Ləğv et", "", () => { moving = null; draw(); }), act("Bura köçür", "yes", () => propose(moving.map((p) => ({ op: "move", path: p, to: join(data.path, leaf(p)) }))), !!fixed || from === data.path));
    return;
  }
  if (fixed) { tools.append(el("p", "", fixed)); return; }
  const n = picked.size;
  if (!n) { tools.append(act("Yeni qovluq", "", () => ask("mkdir", "")), act("Yeni fayl", "", () => ask("create", "")), act("Zibil", "", () => openTrash())); return; }
  const one = [...picked][0], known = n === 1 && root().mapped && B.find(one) >= 0;
  if (known) { const a = el("a", "", "Aç"); a.href = "/o/" + one.split("/").map(encodeURIComponent).join("/"); a.target = "_blank"; a.rel = "noreferrer"; tools.append(a); }
  if (n === 1 && !data.entries.find((e) => e.path === one)?.dir) tools.append(act("Mətni dəyiş", "", () => read(one)));
  tools.append(act("Köçür", "", () => { moving = [...picked]; picked.clear(); tell(""); draw(); }));
  if (n === 1) tools.append(act("Adını dəyiş", "", () => ask("rename", leaf(one), one)));
  tools.append(act("Sil", "del", () => propose([...picked].map((p) => ({ op: "delete", path: p })))), el("p", "count", `${n} seçilib`));
};
const go = async (path, id = data?.root ?? saved.root, quiet) => {
  const mine = ++asked;
  try {
    const got = await api(`files?root=${encodeURIComponent(id || "")}&path=${encodeURIComponent(path)}`); if (mine !== asked) return;
    if (data && (data.path !== got.path || data.root !== got.root)) picker.shut();
    data = got; saved.root = got.root; saved.path = got.path; picked.clear(); naming = null; plan = null; bins = null;
    if (!quiet) tell(""); save(); draw(); list.scrollTop = 0;
  } catch (e) {
    if (mine !== asked) return;
    if (e.code === "unknown_root" && id !== "mapped") { moving = null; await go("", "mapped", true); } // the master folder was changed
    else if (path) { await go("", id, true); } // the folder may have been moved or deleted meanwhile
    if ((data || !path) && !(quiet && e.code === "unknown_root")) tell(e.message, true);
  }
};

/* ---------- a change: a name if needed, then the plan, then the person's yes ---------- */
const ask = (op, value, path) => {
  naming = { op, path }; tell(""); draw(); input.value = value; input.placeholder = op === "mkdir" ? "Yeni qovluğun adı" : op === "create" ? "Yeni faylın adı, məsələn qeyd.txt" : "Yeni ad"; input.setAttribute("aria-label", input.placeholder); input.focus();
  const dot = value.lastIndexOf("."); input.setSelectionRange(0, dot > 0 ? dot : value.length);
};
form.onsubmit = (e) => { e.preventDefault(); const name = input.value.trim(); if (!name || !naming) return; if (/[/\\]/.test(name)) { tell("Adda / və \\ işarəsi ola bilməz.", true); return; } if (naming.op === "create") { write({ path: join(data.path, name), old: "", text: "", seen: null, why: "" }); return; } propose([naming.op === "mkdir" ? { op: "mkdir", path: join(data.path, name) } : { op: "rename", path: naming.path, name }]); };
form.querySelector(".no").onclick = () => { naming = null; tell(""); draw(); };
/* ---------- the text editor: a draft stays until it is saved or thrown away ---------- */
const dirty = () => !!edit && !edit.why && (edit.seen === null || edit.text !== edit.old);
const keep = () => { if (dirty()) drafts[data.root] = edit; else delete drafts[data.root]; $("#f-edit .yes").disabled = !dirty(); save(); };
// A draft of a file that holds something like a key lives only in this page, never in the browser's storage.
const PRIVATE = "Faylda açara oxşayan sətir var. Səhifə yenilənsə, saxlanmamış yazı itər.";
const write = (what) => {
  edit = what; naming = plan = bins = null; sure = false; picked.clear();
  editor.querySelector("h3").textContent = edit.path; const note = edit.why || [edit.note, edit.private && PRIVATE].filter(Boolean).join(" "); editor.querySelector("p").textContent = note; editor.querySelector("p").hidden = !note;
  $("#f-edit .yes").hidden = !!edit.why; area.readOnly = !!edit.why; area.value = edit.text; area.setAttribute("aria-label", edit.path);
  draw(); keep(); area.focus(); area.setSelectionRange(0, 0); area.scrollTop = 0;
};
const load = (path, id = data.root) => api(`text?root=${encodeURIComponent(id)}&path=${encodeURIComponent(path)}`);
const read = async (path) => { tell(""); try { const got = await load(path); write({ ...got, old: got.text }); } catch (e) { tell(e.message, true); } };
// The text a change replaced comes back as one more change, so today's text is not lost either.
const older = async (x) => { tell(""); try { const [now, was] = [await load(x.path), await load(x.kept, keeper)]; write({ ...now, old: now.text, text: now.why ? now.text : was.text, note: "Köhnə mətn yazılıb. Saxlayana qədər fayl dəyişmir." }); } catch (e) { tell(e.message, true); } };
const leave = () => {
  if (dirty() && (edit.seen !== null || edit.text) && !sure) { sure = true; tell("Yazdıqlarınız saxlanmayıb. Atmaq üçün bir də «Bağla» basın.", true); return; }
  edit = null; delete drafts[data.root]; tell(""); go(data.path);
};
const check = () => { if (dirty()) propose([{ op: "write", path: edit.path, text: edit.text, seen: edit.seen }]); };
area.oninput = () => { edit.text = area.value; if (sure) { sure = false; tell(""); } keep(); };
area.onkeydown = (e) => { if ((e.ctrlKey || e.metaKey) && !e.altKey && e.code === "KeyS") { e.preventDefault(); check(); } };
$("#f-edit .no").onclick = leave; $("#f-edit .yes").onclick = check;

const propose = async (ops) => {
  tell("");
  try { plan = await api("propose", { root: data.root, ops }); } catch (e) { tell(e.message, true); return; }
  // The service also says of every deleted file that it goes to the trash folder; one sentence is enough for all.
  const kind = verb(plan.ops[0]), gone = kind === "delete";
  if (plan.ops[0].op === "write") {
    show(kind, [[plan.ops[0].path]], kind === "write" && "Köhnə mətn zibildə saxlanır.", plan.warnings);
    const diff = el("div", "diff"); diff.tabIndex = 0; diff.setAttribute("aria-label", "Dəyişikliklər");
    plan.ops[0].diff.forEach((t) => diff.append(el("div", t.startsWith("@@") ? "at" : t[0] === "+" ? "add" : t[0] === "-" ? "del" : "", t || " ")));
    sheet.querySelector("ul").replaceWith(el("p", "path", plan.ops[0].path), diff); return;
  }
  show(kind, plan.ops.map((op) => [where(op), op.inside != null && `qovluq, içində ${op.inside} fayl`]), gone && "Fayllar həmişəlik itmir: zibilə köçürülür, oradan geri qaytarmaq olar.", plan.warnings.filter((w) => !gone || !w.startsWith("Zibil qovluğuna köçürüləcək")));
};
const bring = (b) => {
  const text = b.items.length === 1 && b.items[0].taken && !b.items[0].dir && b.items[0];
  const free = b.items.filter((x) => x.known && !x.taken).length; plan = { restore: b.plan_id }; tell("");
  show("restore", b.items.map((x) => [x.path, !x.known ? "köhnə yeri qeyd olunmayıb, qaytarılmayacaq" : x.taken ? "yerində başqası var, qaytarılmayacaq" : x.dir && "qovluq"]), "Heç bir faylın üstünə yazılmır.", [], !free);
  if (!text) return;
  sheet.querySelector("h3").textContent = "Köhnə mətn"; sheet.querySelector("li").textContent = text.path;
  sheet.querySelector("p").textContent = "Fayl öz yerindədir. Köhnə mətni redaktorda açıb, istəsəniz, geri yaza bilərsiniz.";
  sheet.querySelector(".yes").replaceWith(act("Köhnə mətni aç", "yes", () => { plan = null; older(text); }));
};
const show = (kind, items, note, warnings, off) => {
  const all = el("ul"), row = el("div", "ask");
  items.forEach(([text, more]) => { const li = el("li", "", text); if (more) li.append(el("small", "", ` (${more})`)); all.append(li); });
  sheet.replaceChildren(el("h3", "", `${WORDS[kind][0]}${items.length > 1 ? `: ${items.length} element` : ""}`), all);
  if (note) sheet.append(el("p", "", note));
  warnings.forEach((w) => sheet.append(el("p", "warn", w)));
  const no = act("Geri", "", back), yes = act(WORDS[kind][2], kind === "delete" ? "yes del" : "yes", () => apply(yes, no), off);
  row.append(no, el("span"), yes); sheet.append(row); draw(); (kind === "delete" || off ? no : yes).focus();
};
const back = () => { plan = null; draw(); if (edit) area.focus(); };
const apply = async (yes, no) => {
  yes.disabled = no.disabled = true;
  const again = () => bins ? openTrash(true) : go(data.path, data.root, true);
  try {
    const r = plan.restore ? await api("restore", { root: data.root, plan_id: plan.restore }) : await api("apply", { plan_id: plan.plan_id }), bad = r.failed.find((f) => f.code !== "skipped"), trash = r.done.some((d) => d.trash);
    const one = !!plan.restore; moving = null;
    if (edit && bad) { plan = null; draw(); } else { if (edit) delete drafts[data.root]; edit = null; await again(); }
    const said = r.done.length ? summary(r.done) + "." : "";
    tell([said, trash && "Zibildən geri qaytarmaq olar.", bad && `Alınmadı${bad.code === "stale_plan" ? "" : `: ${bad.path}`}. ${bad.message}${r.failed.length > 1 ? (one ? ` Daha ${r.failed.length - 1} element də qaytarılmadı.` : ` Qalan ${r.failed.length - 1} əməliyyat dayandırıldı.`) : ""}`].filter(Boolean).join(" "), !!bad);
  } catch (e) { if (edit) { plan = null; draw(); } else await again(); tell(e.message, true); }
};

/* ---------- opening and closing ---------- */
const close = () => { if (panel.hidden) return; edit = null; wide = false; panel.classList.remove("wide"); plan = naming = moving = bins = null; picked.clear(); panel.hidden = true; document.body.classList.remove("side"); B.reframe(); save(); };
// The text that was left unsaved in this folder, if there is one.
const resume = () => { const d = data && drafts[data.root]; if (!d || edit) return false; write(d); tell("Saxlanmamış mətniniz yerindədir."); return true; };
const open = async () => {
  // The project or file that was being looked at is the natural place to start.
  const g = B.groups[B.state.grp], f = B.files[B.state.sel], near = f ? f.p.split("/").slice(0, -1).join("/") : g?.dir;
  if (B.busy) B.clear();
  window.aetherAgents?.close(); window.aetherNexus?.close(); window.aetherAudit?.close();
  panel.hidden = false; document.body.classList.add("side"); B.reframe();
  const said = saved.said, id = drafts[saved.root] ? saved.root : Object.keys(drafts)[0];
  if (id) await go(drafts[id].path.split("/").slice(0, -1).join("/"), id, true);
  else if (near != null) await go(near, "mapped", true); // the map's paths belong to the folder it shows
  else await go(saved.path ?? "", saved.root ?? "mapped", true);
  if (resume()) return;
  if (id && data?.root !== id) tell("Əvvəlki əsas qovluqda saxlanmamış mətniniz qalıb. Həmin qovluğu yenidən seçəndə açılacaq.");
  else if (said) tell(...said);
};
button.onclick = () => { saved.said = null; open(); };
$(".x").onclick = close;
new MutationObserver(() => { if (!document.querySelector("#info").hidden) close(); }).observe(document.querySelector("#info"), { attributes: true, attributeFilter: ["hidden"] });
addEventListener("keydown", (e) => {
  if (e.key !== "Escape" || panel.hidden) return;
  e.stopImmediatePropagation(); document.activeElement?.blur();
  if (plan) back(); else if (edit) leave(); else if (picker.close()) return; else if (naming || moving) { naming = moving = null; tell(""); draw(); } else if (picked.size) { picked.clear(); draw(); } else if (bins) go(data.path); else close();
}, true);

// The map reloads the page when files change, but not in the middle of a choice.
const hold = window.aetherHold;
window.aetherHold = () => hold?.() || !panel.hidden && !!(plan || naming || moving || edit || picked.size);
window.aetherFiles = { open, close, where, summary, unsaved: () => dirty() || Object.keys(drafts).length > 0 };
if (saved.open) open();
}
}
