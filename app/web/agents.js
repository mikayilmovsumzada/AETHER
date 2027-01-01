// The agent panel: pick an agent, a model, an effort and a folder, give a task, watch the answer, stop it.
// Everything an agent says is shown as plain text, never as page markup.
{
const B = window.brain;
if (B) {
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const STORE = "aether-agents";
const STATUS = { queued: "növbədədir", asking: "təsdiq gözləyir", running: "işləyir", ok: "bitdi", failed: "alınmadı", stopped: "dayandırıldı", unknown: "yarımçıq" };
let info = null, runs = [], shown = null, log = [], known = "", timer = 0, saved = {};
try { saved = JSON.parse(sessionStorage.getItem(STORE)) || {}; } catch { /* starts empty */ }

const button = el("button", "panel ui", "Agentlər"); button.id = "agentsbtn"; button.type = "button";
const badge = el("span", "badge"); badge.hidden = true; button.append(badge);
const panel = el("aside", "panel ui"); panel.id = "agents"; panel.hidden = true; panel.setAttribute("aria-label", "Agentlər");
panel.innerHTML = `
  <header><h2 id="a-tabs"><button type="button" data-tab="task">Agentlər</button><button type="button" data-tab="journal">Jurnal</button></h2><button type="button" id="a-close" aria-label="Bağla">✕</button></header>
  <form id="a-form" class="task" autocomplete="off">
    <div id="a-cards" role="group" aria-label="Agentlərim"></div>
    <div id="a-card"><p></p><button type="button" id="a-change">Dəyiş</button></div>
    <label class="edit">Ad<input id="a-name" maxlength="40" placeholder="Məsələn: Video"></label>
    <div id="a-who" role="group" aria-label="Agent"></div>
    <div class="pick setup"><label>Model<select id="a-model"></select></label><label>Effort<select id="a-effort"></select></label></div>
    <label class="setup">Qovluq<select id="a-folder"></select></label>
    <div id="a-mode" role="group" aria-label="Rejim"><button type="button" data-mode="read">Yalnız oxuma</button><button type="button" data-mode="write">Nüsxədə yazma</button><button type="button" data-mode="work">Sərbəst iş</button></div>
    <label class="edit">Daimi təlimat<textarea id="a-rules" rows="7" maxlength="4000" placeholder="Bu agent hər tapşırıqda nəyə əməl etsin?"></textarea></label>
    <textarea id="a-prompt" rows="4" placeholder="Tapşırığı yazın. Ctrl+Enter göndərir." aria-label="Tapşırıq"></textarea>
    <p id="a-note"></p>
    <div class="go"><p id="a-error" role="alert"></p><button type="button" id="a-drop" class="edit">Sil</button><button type="button" id="a-cancel" class="edit">Ləğv et</button><button type="submit" id="a-send">Göndər</button></div>
  </form>
  <div id="a-runs" class="task" aria-label="Tapşırıqlar"></div>
  <div id="a-head" class="task" hidden><span id="a-title"></span><button type="button" id="a-stop">Dayandır</button></div>
  <div id="a-out" class="task" aria-live="polite"></div>
  <div id="a-review"><p id="r-files"></p><pre id="r-diff" tabindex="0" aria-label="Dəyişikliklər"></pre>
    <p id="r-error" role="alert"></p>
    <div class="ask"><button type="button" id="r-back">Geri</button><span></span><button type="button" id="r-no">Rədd et</button><button type="button" id="r-yes" class="yes">Faylları dəyiş</button></div></div>
  <div id="a-src" class="journal" role="group" aria-label="Mənbə"><button type="button" data-src="aether">AETHER</button><button type="button" data-src="computer">Kompüter</button></div>
  <div id="a-days" class="journal" role="group" aria-label="Müddət"><button type="button" data-days="1">Bu gün</button><button type="button" data-days="7">7 gün</button><button type="button" data-days="30">30 gün</button><button type="button" data-days="0">Hamısı</button></div>
  <div id="a-sum" class="journal"></div>
  <div id="a-past" class="journal"></div>`;
// The buttons of the app's other parts share the top right corner.
const corner = el("div"); corner.id = "corner"; corner.append(button);
document.body.append(corner, panel);
const $ = (id) => panel.querySelector("#" + id);
const who = $("a-who"), model = $("a-model"), effort = $("a-effort"), folder = $("a-folder"), prompt = $("a-prompt"), out = $("a-out");

const save = () => { try { sessionStorage.setItem(STORE, JSON.stringify({ open: !panel.hidden, tab: panel.dataset.tab, days: saved.days, src: saved.src, shown, provider: saved.provider, model: saved.model, effort: saved.effort, mode: saved.mode, card: saved.card, folder: folder.value, prompt: prompt.value })); } catch { /* not kept */ } };
const error = (text) => { $("a-error").textContent = text || ""; };
const api = async (path, body) => {
  const r = await fetch("/api/" + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const data = await r.json().catch(() => null);
  if (!r.ok || !data) throw new Error(data?.message || "Server cavab vermədi. AETHER-i yenidən açın.");
  return data;
};

/* ---------- the form ---------- */
const provider = () => info?.providers.find((p) => p.id === saved.provider);
const option = (select, value, text) => { const o = el("option", "", text); o.value = value; select.append(o); };
const fillEfforts = () => {
  const m = provider()?.models.find((x) => x.id === model.value), list = m?.efforts || [];
  effort.replaceChildren(); list.forEach((e) => option(effort, e, e)); if (!list.length) option(effort, "", "yoxdur"); effort.disabled = !list.length;
  effort.value = list.includes(saved.effort) ? saved.effort : list.length ? m.default_effort : "";
  fillMode();
};
// Writing is offered only where the agent can ask first. The choice falls back to reading by itself.
const place = () => info?.folders.find((f) => f.path === folder.value);
const can = (what) => { const m = provider()?.models.find((x) => x.id === model.value); return what === "write" ? !!m?.write && place()?.uncommitted != null : what === "work" ? !!m?.work : what === "read"; };
const mode = () => can(saved.mode) ? saved.mode : "read";
const shut = () => !!place()?.closed && !provider()?.closes?.includes(mode());
const fillMode = () => {
  const edits = form.dataset.view === "edit";
  // A card may already ask for a way of working that the agent does not have yet; until then it only reads.
  panel.querySelectorAll("#a-mode button").forEach((b) => { b.hidden = !can(b.dataset.mode) && !(edits && b.dataset.mode === "work"); });
  $("a-mode").hidden = panel.querySelectorAll("#a-mode button:not([hidden])").length < 2;
  panel.querySelectorAll("#a-mode button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.mode === (edits && saved.mode === "work" ? "work" : mode())));
  // Reading is closed to the chosen folder (checked with a real run, K7). A writing run can still read around its copy.
  const outside = saved.provider === "codex" ? " Codex bu rejimdə nüsxədən kənardakı faylları da oxuya bilər." : "";
  const web = saved.provider === "antigravity" ? " Gemini internetdə axtarış da edə bilər." : "";
  $("a-send").disabled = !edits && (!provider()?.available || shut());
  const left = place()?.uncommitted;
  $("a-note").textContent = shut() ? "Bu qovluqda açar və ya .env faylı var. Burada yalnız Claude, «Sərbəst iş» rejimində işləyir: o, həmin faylları açmır, əmrlər isə sizin təsdiqinizi gözləyir."
    : saved.mode === "work" && !can("work") ? "Sərbəst iş rejimi hələ hazır deyil: agent indi yalnız oxuyur və cavab yazır."
    : mode() === "work" ? (place()?.closed ? "Agent bu qovluqda özü işləyir. Açar və .env faylları ondan bağlıdır, ona görə əmrləri sizdən soruşur." : "Agent bu qovluqda özü işləyir. Push, deploy, paylaşım, silmə və quraşdırma üçün sizdən soruşur.") + (place()?.uncommitted == null ? " Bu qovluqda Git yoxdur, ona görə işi geri qaytarmaq olmayacaq." : " Sonra işi geri qaytara bilərsiniz.")
    : mode() === "write"
    ? "Agent ayrıca nüsxədə işləyir. Siz qəbul etməyincə fayllarınız dəyişmir." + (left ? ` Nüsxə son commit-dən götürülür: ${left} commit edilməmiş dəyişiklik orada olmayacaq.` : "") + outside
    : "Yalnız oxuma: heç nəyi dəyişə bilməz. Oxuduğu mətn modelə göndərilir." + web;
};
// The first choice is a middle model, not the dearest one: every run spends the plan's limit.
const usual = (p) => p.models.find((m) => m.id.includes({ claude: "sonnet", antigravity: "neon" }[p.id] || "sol"))?.id || p.models[0]?.id;
const choose = (id) => {
  saved.provider = id;
  who.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.id === id));
  const p = provider(); model.replaceChildren();
  (p?.models || []).forEach((m) => option(model, m.id, m.id));
  if (p?.models.length) model.value = p.models.some((m) => m.id === saved.model) ? saved.model : usual(p);
  fillEfforts();
  error(p && !p.available ? p.reason : info?.error);
  save();
};
model.onchange = () => { saved.model = model.value; fillEfforts(); save(); };
effort.onchange = () => { saved.effort = effort.value; save(); };
folder.onchange = () => { fillMode(); save(); }; prompt.oninput = save;
panel.querySelectorAll("#a-mode button").forEach((b) => { b.onclick = () => { saved.mode = b.dataset.mode; fillMode(); save(); }; });

/* ---------- the person's own agents: a name, a folder, a model and standing instructions ---------- */
const form = $("a-form"), card = () => info?.cards.find((c) => c.id === saved.card);
let dropping = false;
const view = (name) => {
  form.dataset.view = name; dropping = false; $("a-drop").textContent = "Sil"; $("a-drop").hidden = !saved.card;
  $("a-send").textContent = name === "edit" ? "Saxla" : "Göndər";
  $("a-cards").querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.id === (name === "edit" && !saved.card ? "+" : saved.card || "")));
  const c = card(); if (c) $("a-card").querySelector("p").textContent = [model.value, effort.value].filter(Boolean).join(", ") + ` · ${place()?.name || c.folder}`;
  fillMode();
};
const pick = (id) => {
  saved.card = id; const c = card(); if (!c) { saved.card = ""; if (!can(saved.mode)) saved.mode = "read"; }
  if (c) { Object.assign(saved, { model: c.model, effort: c.effort, mode: c.mode }); folder.value = c.folder; choose(c.provider); }
  view(c ? "card" : "once");
  if (c && !place()) { error(`«${c.folder}» qovluğu yoxdur. Agentin qovluğunu dəyişin.`); $("a-send").disabled = true; }
  save();
};
const drawCards = () => {
  const box = $("a-cards"), add = (id, text, act) => { const b = el("button", "", text); b.type = "button"; b.dataset.id = id; b.onclick = act; box.append(b); };
  box.replaceChildren(); info.cards.forEach((c) => add(c.id, c.name, () => { error(""); pick(c.id); prompt.focus(); }));
  if (info.cards.length) add("", "Birdəfəlik", () => { error(""); pick(""); });
  add("+", "+ Yeni agent", () => { saved.card = ""; edit(); });
};
const edit = () => { const c = card(); error(""); $("a-name").value = c?.name || ""; $("a-rules").value = c?.note || ""; if (!c) saved.mode = "work"; view("edit"); $("a-name").focus(); };
const keepCard = async () => {
  const c = { name: $("a-name").value, note: $("a-rules").value, provider: saved.provider || "", model: model.value, effort: effort.value, folder: folder.value, mode: saved.mode === "work" ? "work" : mode() };
  if (saved.card) c.id = saved.card;
  const got = await api("card", c); info.cards = got.cards; drawCards(); pick(got.id);
};
$("a-change").onclick = edit;
$("a-cancel").onclick = () => { error(""); pick(saved.card || info?.cards[0]?.id || ""); };
$("a-drop").onclick = async () => {
  if (!dropping) { dropping = true; $("a-drop").textContent = "Silinsin?"; return; }
  try { info.cards = (await api("card", { id: saved.card, remove: true })).cards; drawCards(); pick(info.cards[0]?.id || ""); } catch (e) { error(e.message); }
};

const load = async () => {
  try { info = await api("agents"); } catch (e) { error(e.message); return; }
  who.replaceChildren();
  info.providers.filter((p) => p.id !== "antigravity" || p.available).forEach((p) => { const b = el("button", "", p.name || p.id); b.type = "button"; b.dataset.id = p.id; b.onclick = () => { saved.model = saved.effort = ""; choose(p.id); }; who.append(b); });
  const wanted = folder.value || saved.folder;
  folder.replaceChildren(); info.folders.forEach((f) => option(folder, f.path, f.name));
  folder.value = info.folders.some((f) => f.path === wanted) ? wanted : "";
  choose(info.providers.some((p) => p.id === saved.provider) ? saved.provider : info.providers.find((p) => p.available)?.id);
  if (form.dataset.view === "edit") { drawCards(); view("edit"); return; } // the panel was opened again over an unsaved card
  drawCards(); pick(saved.card ?? info.cards[0]?.id ?? "");
};

$("a-form").onsubmit = async (e) => {
  e.preventDefault();
  if (form.dataset.view === "edit") { try { await keepCard(); } catch (err) { error(err.message); } return; }
  if ($("a-send").disabled) return;
  if (!prompt.value.trim()) return error("Tapşırıq boşdur.");
  error(""); $("a-send").disabled = true; const label = $("a-send").textContent; if (mode() === "work") $("a-send").textContent = "Başlayır…"; // the folder is kept first, a few seconds
  try {
    const { run_id } = await api("start", { provider: saved.provider, model: model.value, effort: effort.value, prompt: prompt.value, folder: folder.value, mode: mode(), ...(card() && { card: saved.card }) });
    prompt.value = ""; show(run_id); await tick();
  } catch (err) { error(err.message); }
  $("a-send").disabled = false; $("a-send").textContent = label; save();
};
prompt.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $("a-form").requestSubmit(); } });

/* ---------- runs and their answers ---------- */
const num = (n) => String(n).replace(/\B(?=(\d{3})+$)/g, "\u00a0");
const when = (ts) => new Date(ts * 1000).toLocaleTimeString("az", { hour: "2-digit", minute: "2-digit" });
const state = (r) => r.status === "running" && r.waiting ? "asking" : r.status;
const drawRuns = () => {
  const box = $("a-runs"), top = box.scrollTop; box.replaceChildren();
  runs.forEach((r) => {
    const b = el("button", "run " + state(r)); b.type = "button"; b.setAttribute("aria-pressed", r.run_id === shown);
    b.append(el("i"), el("b", "", r.title || r.model || "tapşırıq"), el("small", "", `${r.card || (r.provider === "antigravity" ? "gemini" : r.provider) || ""}, ${when(r.started)}, ${STATUS[state(r)] || r.status}`));
    b.onclick = () => show(r.run_id); box.append(b);
  });
  box.scrollTop = top;
  const r = runs.find((x) => x.run_id === shown), head = $("a-head");
  head.hidden = !r; if (!r) return;
  $("a-title").textContent = `${r.model}${r.effort ? ", " + r.effort : ""} · ${r.folder || ""}`; $("a-stop").hidden = r.status !== "running" && r.status !== "queued"; $("a-stop").textContent = r.status === "queued" ? "Növbədən çıxar" : "Dayandır";
};
/* ---------- the agent asks, the person decides ---------- */
const CHANGE = { created: "yeni fayl", edited: "dəyişib", deleted: "silinib" };
const ASKS = { command: "Agent əmr işlətmək istəyir", file: "Agent fayl dəyişmək istəyir", apply: "Dəyişikliklər hazırdır" };
let review = null; // the final change that is open on the whole panel
const answered = (box, text) => { box.classList.add("done"); box.querySelector(".ask")?.remove(); box.append(el("p", "step", text)); };
const decide = async (e, allow) => {
  await api("approve", { run_id: e.run_id, approval_id: e.approval_id, allow });
  e.allowed = allow;
  const box = out.querySelector(`[data-ask="${e.approval_id}"]`); if (box) answered(box, allow ? "Siz icazə verdiniz." : "Siz rədd etdiniz.");
  wake();
};
const request = (e) => {
  const box = el("div", "request"); box.dataset.ask = e.approval_id;
  box.append(el("b", "", ASKS[e.action] || "Agent icazə istəyir"));
  const row = el("div", "ask"), no = el("button", "", "Rədd et"), yes = el("button", "yes", "İcazə ver"); no.type = yes.type = "button";
  if (e.action === "apply") {
    box.append(el("p", "step", log.filter((x) => x.type === "file").map((x) => x.path).join(", ")));
    yes.textContent = "Bax və qərar ver"; yes.onclick = () => openReview(e); row.append(yes);
  } else {
    box.append(el("pre", "", e.detail));
    yes.className = ""; // leaving the agent's safe copy is not the suggested answer
    const say = (allow) => async () => { no.disabled = yes.disabled = true; try { await decide(e, allow); } catch (err) { answered(box, err.message); } };
    no.onclick = say(false); yes.onclick = say(true); row.append(no, yes);
  }
  box.append(row);
  if (typeof e.allowed === "boolean") answered(box, e.allowed ? "Siz icazə verdiniz." : "Siz rədd etdiniz.");
  return box;
};
const closeReview = () => { if (!review) return; review = null; panel.classList.remove("review"); B.reframe(); };
const openReview = (e) => {
  review = e; panel.classList.add("review"); $("r-error").textContent = ""; $("r-no").disabled = $("r-yes").disabled = false;
  $("r-files").textContent = log.filter((x) => x.type === "file").map((x) => `${x.path} (${CHANGE[x.change] || x.change})`).join(", ");
  const diff = $("r-diff"); diff.replaceChildren(); let head = true;
  e.detail.replace(/\n$/, "").split("\n").forEach((t) => {
    if (t.startsWith("diff --git ")) head = true;
    if (head && t.startsWith("index ")) return;
    // Lines of the file itself start only after "@@", so a deleted line that looks like a header stays a deleted line.
    const kind = t.startsWith("@@") ? "at" : head || t[0] === "\\" ? "meta" : t[0] === "+" ? "add" : t[0] === "-" ? "del" : "";
    if (t.startsWith("@@")) head = false;
    diff.append(el("div", kind, t || " "));
  });
  diff.scrollTop = 0; B.reframe(); $("r-back").focus();
};
$("r-back").onclick = closeReview;
for (const allow of [false, true]) $(allow ? "r-yes" : "r-no").onclick = async () => {
  const e = review; $("r-no").disabled = $("r-yes").disabled = true;
  try { await decide(e, allow); if (review === e) closeReview(); } catch (err) { $("r-error").textContent = err.message; }
};
// After the end nothing can be answered any more; an unaccepted change is still in the agent's copy.
const ended = () => {
  if (review) closeReview();
  out.querySelectorAll(".request:not(.done)").forEach((box) => answered(box, "Cavab verilmədi, sorğu bağlandı."));
  const r = runs.find((x) => x.run_id === shown), last = log.filter((x) => x.action === "apply").pop();
  if (r?.point) out.append(undoBox(shown));
  if (r?.cwd && r.mode !== "work" && log.some((x) => x.type === "file") && !(last?.allowed && log[log.length - 1].status === "ok")) out.append(el("div", "step", `Agentin dəyişiklikləri ayrıca nüsxədə qalıb: ${r.cwd}`));
};
const LOOKS = { Read: "Oxuyur", Grep: "Mətn axtarır", Glob: "Fayl axtarır" };
/* ---------- taking one run back: first what would change, then the person decides ---------- */
const BACK = { restore: "əvvəlki halına qayıdır", return: "silinmişdi, qayıdır", remove: "agent yaratmışdı, silinir" };
const undoBox = (id) => {
  const box = el("div", "undo"), first = el("button", "see", "Geri qaytar"); first.type = "button"; box.append(first);
  const say = (text, bad) => box.replaceChildren(el("p", "step" + (bad ? " bad" : ""), text), first);
  const names = (title, list) => { if (!list.length) return; box.append(el("p", "step", title)); list.slice(0, 40).forEach((t) => box.append(el("p", "name", t))); if (list.length > 40) box.append(el("p", "step", `və daha ${list.length - 40} fayl`)); };
  const LEFT = "Sonradan dəyişdiyi üçün toxunulmur:";
  first.onclick = async () => {
    first.disabled = true;
    try {
      const plan = await api("undo?run=" + encodeURIComponent(id));
      box.replaceChildren();
      if (!plan.steps.length) say(plan.left.length ? "Bu işin faylları sonradan dəyişib, qaytarılacaq heç nə yoxdur." : "Qaytarılacaq heç nə yoxdur.");
      if (plan.loose) box.append(el("p", "step bad", "AETHER bu iş bitməmiş bağlanıb. Siyahıda o vaxtdan bəri sizin dəyişdikləriniz də ola bilər."));
      names(plan.steps.length ? "Geri qayıdacaq:" : "", plan.steps.map((s) => `${s.path}: ${BACK[s.what]}`)); names(LEFT, plan.left);
      if (plan.steps.length) {
        const row = el("div", "ask"), no = el("button", "", "Ləğv et"), yes = el("button", "yes", `${plan.steps.length} faylı qaytar`); no.type = yes.type = "button";
        no.onclick = () => box.replaceChildren(first);
        yes.onclick = async () => {
          no.disabled = yes.disabled = true;
          try { const r = await api("undo", { run_id: id }); say(`${r.done.length} fayl geri qayıtdı.`); first.remove(); names("Toxunulmadı:", r.left); } catch (e) { say(e.message, true); }
        };
        row.append(no, yes); box.append(row);
      }
    } catch (e) { say(e.message, true); }
    first.disabled = false;
  };
  return box;
};
const line = (e) => {
  if (e.type === "text") return el("div", "answer", e.text);
  if (e.type === "tool") return el("div", "step", e.path ? `${LOOKS[e.name] || "Baxır"}: ${e.path === "." ? "bütün qovluq" : e.path}` : e.summary || e.name);
  if (e.type === "file") return el("div", "step", `${CHANGE[e.change] || e.change}: ${e.path}`);
  if (e.type === "error") return el("div", "step bad", e.message);
  if (e.type === "approval") return request(e);
  if (e.type === "finished") { const u = e.usage || {}, n = (u.input_tokens || 0) + (u.output_tokens || 0) + (u.cache_read_input_tokens || 0) + (u.cache_creation_input_tokens || 0); return el("div", "step end", (STATUS[e.status] || e.status) + (n ? ` · ${num(n)} token` : "")); }
  return null;
};
const show = (id) => {
  if (id !== shown) { closeReview(); shown = id; log = []; out.replaceChildren(); }
  const r = runs.find((x) => x.run_id === id);
  if (r?.old) out.replaceChildren(el("div", "step", "Bu, əvvəlki açılışdakı tapşırıqdır: jurnalda cavabın mətni saxlanmır."));
  drawRuns(); save(); wake();
};
$("a-stop").onclick = async () => { try { await api("stop", { run_id: shown }); } catch (e) { error(e.message); } wake(); };

const tick = async () => {
  clearTimeout(timer);
  try {
    runs = (await api("runs")).runs;
    const begun = runs.find((x) => x.was && x.was === shown); if (begun) { shown = begun.run_id; log = []; out.replaceChildren(); save(); } // its turn has come
    const r = runs.find((x) => x.run_id === shown);
    if (r && !r.old && !panel.hidden) {
      const after = log.length ? log[log.length - 1].seq : 0, fresh = (await api(`events?run=${encodeURIComponent(shown)}&after=${after}`)).events;
      if (fresh.length && r.run_id === shown && fresh[0].seq > (log.length ? log[log.length - 1].seq : 0)) {
        const bottom = out.scrollHeight - out.scrollTop - out.clientHeight < 40;
        fresh.forEach((e) => { log.push(e); const node = line(e); if (node) out.append(node); if (e.type === "finished") ended(); });
        if (bottom) out.scrollTop = out.scrollHeight;
      }
    }
    drawRuns();
    const now = runs.map((x) => x.run_id + x.status + x.waiting).join();
    if (now !== known && !panel.hidden && panel.dataset.tab === "journal") setTimeout(journal, 600); // the server writes the end of a run a moment later
    known = now;
  } catch (e) { if (!panel.hidden) error(e.message); }
  const busy = runs.filter((r) => r.status === "running").length, asking = runs.filter((r) => state(r) === "asking").length;
  badge.hidden = !busy; badge.textContent = asking || busy; badge.classList.toggle("asking", asking > 0); button.title = asking ? "Agent təsdiq gözləyir" : "";
  document.title = asking ? "Təsdiq gözləyir · AETHER" : "AETHER"; // seen on the taskbar
  window.aetherWorking?.(asking ? "asking" : busy ? "thinking" : "");
  clearTimeout(timer); // two calls can overlap; only one of them keeps the loop going
  if (busy || runs.some((r) => r.status === "queued")) timer = setTimeout(tick, 700);
};
const wake = () => { clearTimeout(timer); timer = setTimeout(tick, 0); };

/* ---------- the journal: what agents did, when, and what it cost ---------- */
const MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avqust", "sentyabr", "oktyabr", "noyabr", "dekabr"];
const TOOLS = { Read: "fayl oxuma", Grep: "mətn axtarışı", Glob: "fayl axtarışı", command_execution: "əmr" };
const day = (ts) => { const d = new Date(ts * 1000), now = new Date(); return `${d.getDate()} ${MONTHS[d.getMonth()]}${d.getFullYear() === now.getFullYear() ? "" : " " + d.getFullYear()}${d.toDateString() === now.toDateString() ? ", bu gün" : ""}`; };
const lasted = (s) => s < 60 ? `${Math.max(1, Math.round(s))} san` : `${Math.floor(s / 60)} dəq ${Math.round(s % 60)} san`;
const total = (t) => t.new + t.cached + t.out;
const parts = (t) => `${num(t.new)} yeni mətn, ${num(t.cached)} keşdən, ${num(t.out)} cavab`;
const entry = (r) => {
  const box = el("details", "past"), head = el("summary", "run " + r.status), more = el("div", "more");
  box.dataset.id = r.run_id;
  head.append(el("i"), el("b", "", r.title || r.model || "tapşırıq"), el("small", "", [when(r.started), r.model, r.tokens ? num(total(r.tokens)) + " token" : STATUS[r.status] || r.status].join(" · ")));
  const row = (name, text) => { if (text) more.append(el("span", "", name), el("span", "", text)); };
  row("Tapşırıq", r.title);
  row("Nəticə", (STATUS[r.status] || r.status) + (r.ended ? `, ${lasted(r.ended - r.started)}` : ""));
  row("Etdiyi", r.tools && (Object.entries(r.tools).map(([name, n]) => `${n} ${TOOLS[name] || name}`).join(", ") || "alət işlətməyib"));
  row("Baxdığı", r.looked?.length && r.looked.join(", ") + (r.looked_more ? ` və daha ${r.looked_more}` : ""));
  row("Token", r.tokens ? parts(r.tokens) : r.status === "running" ? "" : "məlum deyil");
  row("Agent", r.card);
  if (r.mode === "write" || r.mode === "work") row("Rejim", r.mode === "work" ? "sərbəst iş" : "yazma, ayrıca nüsxədə");
  (r.decisions || []).forEach((d) => row(d.allowed ? "İcazə" : "Rədd", `${d.action === "apply" ? "faylları dəyişmək" : d.action === "command" ? "əmr" : "fayl"}: ${d.what || "?"}`));
  row("Model", r.model + (r.effort ? `, ${r.effort}` : "")); row("Qovluq", r.folder);
  if (r.undone) row("Qaytarılıb", `${r.undone} fayl`);
  if (r.point && r.status !== "running") more.append(undoBox(r.run_id));
  // The answer itself is only in memory, so it can be opened until AETHER is closed.
  if (runs.some((x) => x.run_id === r.run_id && !x.old)) { const b = el("button", "see", "Cavaba bax"); b.type = "button"; b.onclick = () => { tab("task"); show(r.run_id); }; more.append(b); }
  box.append(head, more);
  return box;
};
// What the person did in the file panel stands among the runs, by time.
const changed = (f) => {
  const W = window.aetherFiles, box = el("details", "past"), head = el("summary", "run " + (f.failed.length ? "failed" : "ok")), more = el("div", "more");
  box.dataset.id = "files" + f.ts; more.classList.add("wide");
  head.append(el("i"), el("b", "", f.done.length ? W.summary(f.done) : "fayl əməliyyatı alınmadı"), el("small", "", `${when(f.ts)} · siz, fayl paneli${f.root ? ` · ${f.root}` : ""}`));
  f.done.forEach((o) => more.append(el("span", "", W.where(o) + (o.trash ? ` (zibildə: ${o.trash})` : ""))));
  f.failed.forEach((o) => more.append(el("span", "bad", `alınmadı: ${W.where(o)}`)));
  box.append(head, more);
  return box;
};
// What AuditPulse saw: the person's folders outside AETHER, changed by any program.
const DID = { create: "yaradıldı", delete: "silindi", modify: "dəyişdirildi", rename: "adı dəyişdi", chmod: "icazəsi dəyişdi", chown: "sahibi dəyişdi", denied: "cəhdi rədd edildi" };
const name = (path) => path.split("\\").pop() || path;
const seen = (g) => {
  const box = el("details", "past"), head = el("summary", "run " + (g.what === "denied" ? "failed" : "seen")), more = el("div", "more"), did = DID[g.what] || g.what;
  box.dataset.id = "audit" + g.id;
  head.append(el("i"), el("b", "", g.count === 1 ? `«${name(g.files[0].path)}» ${did}` : `${num(g.count)} element: ${did}`), el("small", "", `${when(g.ts)} · ${g.program || "naməlum proqram"}`));
  const row = (title, text) => { if (text) more.append(el("span", "", title), el("span", "", text)); };
  row("Proqram", g.exe || "məlum deyil"); row("İstifadəçi", g.user);
  if (g.count > 1 && when(g.since) !== when(g.ts)) row("Vaxt", `${when(g.since)} – ${when(g.ts)}`);
  g.files.forEach((f, i) => { more.append(el("span", "", i ? "" : g.count > 1 ? "Fayllar" : "Fayl"), el("span", "", f.path + (f.to ? ` → ${name(f.to)}` : ""))); });
  if (g.count > g.files.length) row("", `və daha ${num(g.count - g.files.length)}`);
  box.append(head, more);
  return box;
};
const computer = (data, sum, box, opened) => {
  sum.append(el("p", "big", `${num(data.count)}${data.more ? "+" : ""} dəyişiklik`), el("p", "step", `AuditPulse izləyir: ${data.watched.map(name).join(", ") || "heç bir qovluq"}. Qalan qovluqlar burada görünmür.`));
  const a = el("button", "step", "Audit səhifəsini aç"); a.type = "button"; a.onclick = () => window.aetherAudit?.open(); sum.append(a);
  let last = "";
  data.groups.forEach((g) => { const d = day(g.ts); if (d !== last) box.append(el("h3", "", last = d)); const e = seen(g); e.open = opened.has(e.dataset.id); box.append(e); });
  if (!data.groups.length) box.append(el("p", "step", "Bu müddətdə dəyişiklik olmayıb."));
  if (data.lines > data.groups.length) box.append(el("p", "step", `Son ${data.groups.length} sətir göstərilir, cəmi ${num(data.lines)}.`));
};
let asked = 0;
const journal = async () => {
  const mine = ++asked, box = $("a-past"), sum = $("a-sum"), days = saved.days ?? "7";
  panel.querySelectorAll("#a-days button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.days === days));
  const src = saved.src === "computer" ? "computer" : "aether"; panel.querySelectorAll("#a-src button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.src === src));
  let data;
  try { data = await api((src === "computer" ? "audit" : "journal") + "?days=" + days); } catch (e) { if (mine === asked) { sum.replaceChildren(el("p", "step bad", e.message)); box.replaceChildren(); } return; }
  if (mine !== asked) return; // another period was picked meanwhile
  const opened = new Set([...box.querySelectorAll("details[open]")].map((d) => d.dataset.id)), top = box.scrollTop;
  sum.replaceChildren(); box.replaceChildren();
  if (src === "computer") { computer(data, sum, box, opened); box.scrollTop = top; return; }
  if (!data.count) sum.append(el("p", "step", "Bu müddətdə agentlərə tapşırıq verilməyib."));
  const all = { new: 0, cached: 0, out: 0 }, unknown = data.models.reduce((n, m) => n + m.unknown, 0);
  data.models.forEach((m) => { all.new += m.new; all.cached += m.cached; all.out += m.out; });
  if (data.count) sum.append(el("p", "big", `${num(total(all))} token`), el("p", "step", `${data.count} tapşırıq: ${parts(all)}`));
  const most = Math.max(1, ...data.models.map(total));
  data.models.forEach((m) => { const row = el("div", "model"), bar = el("i"); bar.style.width = `${100 * total(m) / most}%`; row.append(el("span", "", m.model), el("span", "", `${m.runs} tapşırıq`), el("b", "", num(total(m))), bar); sum.append(row); });
  if (unknown) sum.append(el("p", "step", `${unknown} yarımçıq tapşırığın tokeni məlum deyil və cəmdə yoxdur.`));
  let last = "";
  const both = [...data.runs.map((r) => [r.started, entry, r]), ...data.files.map((f) => [f.ts, changed, f])].sort((a, b) => b[0] - a[0]);
  both.forEach(([ts, make, x]) => { const d = day(ts); if (d !== last) box.append(el("h3", "", last = d)); const e = make(x); e.open = opened.has(e.dataset.id); box.append(e); });
  if (data.count > data.runs.length) box.append(el("p", "step", `Siyahıda son ${data.runs.length} tapşırıq var, cəm hamısını sayır.`));
  box.scrollTop = top;
};
const tab = (name) => { closeReview(); panel.dataset.tab = name; panel.querySelectorAll("#a-tabs button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.tab === name)); if (name === "journal") journal(); save(); };
panel.querySelectorAll("#a-tabs button").forEach((b) => { b.onclick = () => tab(b.dataset.tab); });
panel.querySelectorAll("#a-src button").forEach((b) => { b.onclick = () => { saved.src = b.dataset.src; $("a-past").scrollTop = 0; journal(); save(); }; });
panel.querySelectorAll("#a-days button").forEach((b) => { b.onclick = () => { saved.days = b.dataset.days; journal(); save(); }; });

/* ---------- opening and closing ---------- */
const close = () => { if (panel.hidden) return; closeReview(); panel.hidden = true; document.body.classList.remove("side"); B.reframe(); save(); };
// cmd: from the command line. A task is only written into the field; sending it stays a person's click.
const open = async (cmd) => {
  // The project that was being looked at is the natural folder for the task.
  const g = B.groups[B.state.grp], f = B.files[B.state.sel], near = f ? f.p.split("/").slice(0, -1)[0] : g?.dir?.split("/")[0];
  if (B.busy) B.clear();
  window.aetherNexus?.close(); window.aetherAudit?.close(); window.aetherFiles?.close();
  const first = panel.hidden;
  panel.hidden = false; document.body.classList.add("side"); if (first) B.reframe();
  if (cmd?.src) saved.src = cmd.src;
  tab(cmd?.do === "journal" ? "journal" : "task");
  await load();
  if (near && !card() && form.dataset.view !== "edit" && info?.folders.some((x) => x.path === near)) { folder.value = near; fillMode(); }
  if (cmd?.do === "task") { pick(""); if (info?.providers.some((p) => p.id === cmd.provider)) { if (saved.provider !== cmd.provider) saved.model = saved.effort = ""; choose(cmd.provider); } prompt.value = cmd.text; }
  save(); wake();
  if (cmd?.do === "task") prompt.focus();
};
button.onclick = () => open();
$("a-close").onclick = close;
// The details of a file and this panel share the right side: whichever was opened last is shown.
new MutationObserver(() => { if (!document.querySelector("#info").hidden) close(); }).observe(document.querySelector("#info"), { attributes: true, attributeFilter: ["hidden"] });
addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) { e.stopImmediatePropagation(); document.activeElement?.blur(); if (review) closeReview(); else close(); } }, true);

window.aetherAgents = { open, close, wake };
// The map reloads when files change; not under someone's fingers.
window.aetherHold = () => !!review || panel.contains(document.activeElement) && document.activeElement !== document.body;

if (saved.open) { prompt.value = saved.prompt || ""; shown = null; const again = saved.shown; open(saved.tab === "journal" ? { do: "journal" } : undefined).then(() => { if (again) show(again); }); }
else wake(); // the badge and the head know about runs even with the panel closed
}
}
