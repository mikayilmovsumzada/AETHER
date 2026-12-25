// The agent panel: pick an agent, a model, an effort and a folder, give a task, watch the answer, stop it.
// Everything an agent says is shown as plain text, never as page markup.
{
const B = window.brain;
if (B) {
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const STORE = "aether-agents";
const STATUS = { running: "işləyir", ok: "bitdi", failed: "alınmadı", stopped: "dayandırıldı", unknown: "yarımçıq" };
let info = null, runs = [], shown = null, log = [], timer = 0, saved = {};
try { saved = JSON.parse(sessionStorage.getItem(STORE)) || {}; } catch { /* starts empty */ }

const button = el("button", "panel ui", "Agentlər"); button.id = "agentsbtn"; button.type = "button";
const badge = el("span", "badge"); badge.hidden = true; button.append(badge);
const panel = el("aside", "panel ui"); panel.id = "agents"; panel.hidden = true; panel.setAttribute("aria-label", "Agentlər");
panel.innerHTML = `
  <header><h2>Agentlər</h2><button type="button" id="a-close" aria-label="Bağla">✕</button></header>
  <form id="a-form" autocomplete="off">
    <div id="a-who" role="group" aria-label="Agent"></div>
    <div class="pick"><label>Model<select id="a-model"></select></label><label>Effort<select id="a-effort"></select></label></div>
    <label>Qovluq<select id="a-folder"></select></label>
    <textarea id="a-prompt" rows="4" placeholder="Tapşırığı yazın. Ctrl+Enter göndərir." aria-label="Tapşırıq"></textarea>
    <p id="a-note"></p>
    <div class="go"><p id="a-error" role="alert"></p><button type="submit" id="a-send">Göndər</button></div>
  </form>
  <div id="a-runs" aria-label="Tapşırıqlar"></div>
  <div id="a-head" hidden><span id="a-title"></span><button type="button" id="a-stop">Dayandır</button></div>
  <div id="a-out" aria-live="polite"></div>`;
document.body.append(button, panel);
const $ = (id) => panel.querySelector("#" + id);
const who = $("a-who"), model = $("a-model"), effort = $("a-effort"), folder = $("a-folder"), prompt = $("a-prompt"), out = $("a-out");

const save = () => { try { sessionStorage.setItem(STORE, JSON.stringify({ open: !panel.hidden, shown, provider: saved.provider, model: saved.model, effort: saved.effort, folder: folder.value, prompt: prompt.value })); } catch { /* not kept */ } };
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
};
// The first choice is a middle model, not the dearest one: every run spends the plan's limit.
const usual = (p) => p.models.find((m) => m.id.includes(p.id === "claude" ? "sonnet" : "sol"))?.id || p.models[0]?.id;
const choose = (id) => {
  saved.provider = id;
  who.querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", b.dataset.id === id));
  const p = provider(); model.replaceChildren();
  (p?.models || []).forEach((m) => option(model, m.id, m.id));
  if (p?.models.length) model.value = p.models.some((m) => m.id === saved.model) ? saved.model : usual(p);
  fillEfforts();
  $("a-note").textContent = id === "codex"
    ? "Codex seçilmiş qovluqdan kənardakı faylları da oxuya bilər. Heç nəyi dəyişə bilməz."
    : "Yalnız oxuma: heç nəyi dəyişə bilməz. Oxuduğu mətn modelə göndərilir.";
  $("a-send").disabled = !p?.available;
  error(p && !p.available ? p.reason : info?.error);
  save();
};
model.onchange = () => { saved.model = model.value; fillEfforts(); save(); };
effort.onchange = () => { saved.effort = effort.value; save(); };
folder.onchange = save; prompt.oninput = save;

const load = async () => {
  try { info = await api("agents"); } catch (e) { error(e.message); return; }
  who.replaceChildren();
  info.providers.filter((p) => p.id !== "antigravity" || p.available).forEach((p) => { const b = el("button", "", p.name || p.id); b.type = "button"; b.dataset.id = p.id; b.onclick = () => { saved.model = saved.effort = ""; choose(p.id); }; who.append(b); });
  const wanted = folder.value || saved.folder;
  folder.replaceChildren(); info.folders.forEach((f) => option(folder, f.path, f.name));
  folder.value = info.folders.some((f) => f.path === wanted) ? wanted : "";
  choose(info.providers.some((p) => p.id === saved.provider) ? saved.provider : info.providers.find((p) => p.available)?.id);
};

$("a-form").onsubmit = async (e) => {
  e.preventDefault();
  if (!prompt.value.trim()) return error("Tapşırıq boşdur.");
  error(""); $("a-send").disabled = true;
  try {
    const { run_id } = await api("start", { provider: saved.provider, model: model.value, effort: effort.value, prompt: prompt.value, folder: folder.value });
    prompt.value = ""; show(run_id); await tick();
  } catch (err) { error(err.message); }
  $("a-send").disabled = false; save();
};
prompt.addEventListener("keydown", (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); $("a-form").requestSubmit(); } });

/* ---------- runs and their answers ---------- */
const when = (ts) => new Date(ts * 1000).toLocaleTimeString("az", { hour: "2-digit", minute: "2-digit" });
const drawRuns = () => {
  const box = $("a-runs"), top = box.scrollTop; box.replaceChildren();
  runs.forEach((r) => {
    const b = el("button", "run " + r.status); b.type = "button"; b.setAttribute("aria-pressed", r.run_id === shown);
    b.append(el("i"), el("b", "", r.title || r.model || "tapşırıq"), el("small", "", `${r.provider || ""}, ${when(r.started)}, ${STATUS[r.status] || r.status}`));
    b.onclick = () => show(r.run_id); box.append(b);
  });
  box.scrollTop = top;
  const r = runs.find((x) => x.run_id === shown), head = $("a-head");
  head.hidden = !r; if (!r) return;
  $("a-title").textContent = `${r.model}${r.effort ? ", " + r.effort : ""} · ${r.folder || ""}`; $("a-stop").hidden = r.status !== "running";
};
const line = (e) => {
  if (e.type === "text") return el("div", "answer", e.text);
  if (e.type === "tool") return el("div", "step", e.summary || e.name);
  if (e.type === "file") return el("div", "step", `${e.change}: ${e.path}`);
  if (e.type === "error") return el("div", "step bad", e.message);
  if (e.type === "approval") return el("div", "step bad", `Təsdiq istənilir: ${e.action}. Bu versiya təsdiq verə bilmir.`);
  if (e.type === "finished") { const u = e.usage || {}, n = (u.input_tokens || 0) + (u.output_tokens || 0) + (u.cache_read_input_tokens || 0) + (u.cache_creation_input_tokens || 0); return el("div", "step end", (STATUS[e.status] || e.status) + (n ? ` · ${n.toLocaleString("az")} token` : "")); }
  return null;
};
const show = (id) => {
  if (id !== shown) { shown = id; log = []; out.replaceChildren(); }
  const r = runs.find((x) => x.run_id === id);
  if (r?.old) out.replaceChildren(el("div", "step", "Bu, əvvəlki açılışdakı tapşırıqdır: jurnalda cavabın mətni saxlanmır."));
  drawRuns(); save(); wake();
};
$("a-stop").onclick = async () => { try { await api("stop", { run_id: shown }); } catch (e) { error(e.message); } wake(); };

const tick = async () => {
  clearTimeout(timer);
  try {
    runs = (await api("runs")).runs;
    const r = runs.find((x) => x.run_id === shown);
    if (r && !r.old && !panel.hidden) {
      const after = log.length ? log[log.length - 1].seq : 0, fresh = (await api(`events?run=${encodeURIComponent(shown)}&after=${after}`)).events;
      if (fresh.length && r.run_id === shown && fresh[0].seq > (log.length ? log[log.length - 1].seq : 0)) {
        const bottom = out.scrollHeight - out.scrollTop - out.clientHeight < 40;
        fresh.forEach((e) => { log.push(e); const node = line(e); if (node) out.append(node); });
        if (bottom) out.scrollTop = out.scrollHeight;
      }
    }
    drawRuns();
  } catch (e) { if (!panel.hidden) error(e.message); }
  const busy = runs.filter((r) => r.status === "running").length;
  badge.hidden = !busy; badge.textContent = busy; window.aetherWorking?.(busy > 0);
  clearTimeout(timer); // two calls can overlap; only one of them keeps the loop going
  if (busy) timer = setTimeout(tick, 700);
};
const wake = () => { clearTimeout(timer); timer = setTimeout(tick, 0); };

/* ---------- opening and closing ---------- */
const close = () => { if (panel.hidden) return; panel.hidden = true; document.body.classList.remove("agents"); B.reframe(); save(); };
// cmd: from the command line. A task is only written into the field; sending it stays a person's click.
const open = async (cmd) => {
  // The project that was being looked at is the natural folder for the task.
  const g = B.groups[B.state.grp], f = B.files[B.state.sel], near = f ? f.p.split("/").slice(0, -1)[0] : g?.dir?.split("/")[0];
  if (B.busy) B.clear();
  const first = panel.hidden;
  panel.hidden = false; document.body.classList.add("agents"); if (first) B.reframe();
  await load();
  if (near && info?.folders.some((x) => x.path === near)) folder.value = near;
  if (cmd?.do === "task") { if (info?.providers.some((p) => p.id === cmd.provider)) { if (saved.provider !== cmd.provider) saved.model = saved.effort = ""; choose(cmd.provider); } prompt.value = cmd.text; }
  save(); wake();
  if (cmd?.do === "task") prompt.focus();
};
button.onclick = () => open();
$("a-close").onclick = close;
// The details of a file and this panel share the right side: whichever was opened last is shown.
new MutationObserver(() => { if (!document.querySelector("#info").hidden) close(); }).observe(document.querySelector("#info"), { attributes: true, attributeFilter: ["hidden"] });
addEventListener("keydown", (e) => { if (e.key === "Escape" && !panel.hidden) { e.stopImmediatePropagation(); document.activeElement?.blur(); close(); } }, true);

window.aetherAgents = { open, close };
// The map reloads when files change; not under someone's fingers.
window.aetherHold = () => panel.contains(document.activeElement) && document.activeElement !== document.body;

if (saved.open) { prompt.value = saved.prompt || ""; shown = null; const again = saved.shown; open().then(() => { if (again) show(again); }); }
else wake(); // the badge and the head know about runs even with the panel closed
}
}
