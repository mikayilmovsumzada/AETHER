// The conversation with AETHER, above the command line. The server talks to the model; here its words are shown and
// said, and what it wants to show is opened. Everything it writes is plain text, never markup.
{
const B = window.brain, U = window.aetherControl, V = window.aetherVoice, H = window.aetherHead;
if (B && U && V) {
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const api = async (path, body) => {
  const r = await fetch("/api/" + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const got = await r.json().catch(() => ({})); if (!r.ok) throw Object.assign(new Error(got.message || "Server cavab vermədi. AETHER-i yenidən açın."), { code: got.code || got.error }); return got;
};
const LOOKS = { day: "günün işlərinə baxır", find: "fayllarda axtarır", list: "qovluğa baxır", read: "oxuyur", grep: "mətnlərdə axtarır", journal: "jurnala baxır", changes: "dəyişikliklərə baxır", nexus: "xidmətlərə baxır", agents: "agentlərə baxır", search: "internetdə axtarır", page: "səhifəni oxuyur" };
const MODES = { read: "yalnız oxuyur", work: "qovluqda işləyir", write: "nüsxədə yazır" };

const box = el("section"); box.id = "talk"; box.hidden = true; box.setAttribute("aria-label", "Söhbət");
const top = el("header"), shut = el("button", "", "✕"), log = el("div"); log.id = "t-log"; log.setAttribute("role", "log"); log.setAttribute("aria-live", "polite"); log.tabIndex = 0;
shut.type = "button"; shut.setAttribute("aria-label", "Söhbəti yığ"); top.append(el("span", "", "Söhbət"), shut); box.append(top, log); U.bar.prepend(box);
const icon = (d) => `<svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${d}</svg>`;
const past = el("button"), loud = el("button"), pick = el("button"), mic = el("button");
pick.innerHTML = icon('<path d="M8 14.5l4-4 4 4"/>'); past.innerHTML = icon('<path d="M4 5h16v11H9l-5 4z"/>'); loud.innerHTML = icon('<path d="M4 9.5v5h3.5L12 18.5v-13L7.5 9.5zM15.5 9a4.2 4.2 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>'); mic.innerHTML = icon('<rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>');
for (const [b, id, name] of [[past, "t-past", "Söhbəti göstər"], [loud, "t-loud", "Cavabları səslə oxu"], [pick, "t-pick", "Səsi seç"], [mic, "t-mic", "Səslə danış"]]) { b.type = "button"; b.id = id; b.title = name; b.setAttribute("aria-label", name); U.bar.querySelector("label").after(b); }
const row = el("div", "line"); U.bar.append(row); row.append(U.bar.querySelector("label"), past, loud, pick, mic);

let loading = -1e9, after = 0, busy = false, mine = false, begun = false, aloud = false, bubble = null, cards = new Map(), timer = 0, touched = 0, first = true, failed = 0;
const open = (on) => { box.hidden = !on; document.body.classList.toggle("talk", on); past.setAttribute("aria-pressed", on); if (on) { U.say(""); log.scrollTop = 1e9; } };
const line = (cls, text) => { const near = log.scrollHeight - log.scrollTop - log.clientHeight < 60, e = el("p", cls, text); log.append(e); while (log.childElementCount > 120) log.firstChild.remove(); if (near || cls === "me") log.scrollTop = 1e9; return e; };
const note = (text) => { open(true); line("note", text); };
// The scene moves up as the log grows, so that the lips stay in sight.
new ResizeObserver(() => {
  const h = U.bar.offsetHeight; document.documentElement.style.setProperty("--cmdh", h + "px");
  window.aetherLift = box.hidden || innerWidth < 901 || document.body.classList.contains("infiles") ? 0 : Math.max(0, h - 60) * 1.05; B.place();
}).observe(U.bar);

/* ---------- the face ---------- */
let calm = 0, waits = null;
const face = () => {
  clearTimeout(calm);
  const speaking = V.speaking || busy && !!bubble;
  U.feel(speaking ? "speaking" : busy || V.hearing ? "thinking" : V.listening || document.activeElement === U.input ? "listening" : "idle");
  const near = busy || V.speaking || V.listening || V.hearing;
  if (V.loading && V.speaking && !waits) waits = line("step", "səs yüklənir, cavabı bir azdan oxuyacaq"); else if (waits && (!V.loading || !V.speaking)) { waits.remove(); waits = null; }
  if (near) H?.face(true); else calm = setTimeout(() => H?.face(false), 3500);
  mic.setAttribute("aria-pressed", V.listening); loud.setAttribute("aria-pressed", V.on);
  U.input.placeholder = V.listening ? (V.hearing ? (performance.now() - loading < 45000 ? "Səs tanıma yüklənir, bu yarım dəqiqəyə qədər çəkə bilər…" : "Dediyinizi yazıram…") : V.speaking || busy ? "" : "Danışın, dinləyirəm…") : V.loading && V.on ? "Səs yüklənir, bu vaxt yaza bilərsiniz…" : "Yazın: sual, tapşırıq, nə istəyirsiniz";
};
U.input.addEventListener("focus", () => { api("chat?after=" + after).catch(() => {}); warm(); if (V.on) V.ready(); });
let warmed = 0;
const warm = () => { if (performance.now() - warmed > 60000 || !warmed) { warmed = performance.now(); api("warm", {}).catch(() => {}); } };

/* ---------- what it shows ---------- */
const act = (e) => {
  if (e.do === "voice") { if (e.metal != null) V.metal = e.metal; if (e.name === "off") V.on = false; else { if (e.name) V.name = e.name; speaker(true); } return; }
  if (e.do === "open") {
    if (window.aetherNexus?.isOpen) window.aetherNexus.close(); window.aetherAudit?.close();
    window.aetherFiles?.close?.(); window.aetherAgents?.close?.();
    if (!e.dir) { const i = B.find(e.path); if (i >= 0) B.pick(i); return; }
    const g = B.groups.findIndex((x) => x.dir === e.path); if (g >= 0) B.openGroup(g); else B.folder(e.path); return;
  }
  if (e.do === "root") { // everything on the page belongs to the folder; its words are heard first
    if (window.aetherFiles?.unsaved?.()) { note("Redaktorda saxlanmamış mətn var. Onu saxlayıb F5 basın."); return; }
    const end = performance.now() + 9000, go = () => { if ((V.speaking || busy) && performance.now() < end) setTimeout(go, 300); else location.reload(); }; setTimeout(go, 1500); return;
  }
  if (e.what === "home") { window.aetherNexus?.close?.(); window.aetherAudit?.close(); window.aetherFiles?.close?.(); window.aetherAgents?.close?.(); B.folder(null); B.clear(); B.wake(false); return; }
  const cmd = { nexus: { do: "nexus" }, audit: { do: "audit" }, files: { do: "files" }, journal: { do: "journal" }, agents: { do: "agents" }, root: { do: "root" }, brain: { do: "shape", shape: 1 }, galaxy: { do: "shape", shape: 0 }, time: { do: "shape", shape: 2 }, memory: { do: "memory" } }[e.what];
  if (cmd) U.run(cmd);
};
const card = (e) => {
  const c = el("div", "card"); c.append(el("b", "", e.agent), el("small", "", `${e.folder} · ${MODES[e.mode] || e.mode}`), el("p", "", e.text));
  const go = el("button", "go", "Göndər"), no = el("button", "", "Ləğv et"), foot = el("div"); go.type = no.type = "button"; foot.append(go, no); c.append(foot);
  const pick = async (allow) => { go.disabled = no.disabled = true; try { await api("chat", { task: e.task, allow }); touched = performance.now(); soon(0); } catch (x) { foot.replaceChildren(el("small", "", x.message)); } };
  go.onclick = () => pick(true); no.onclick = () => pick(false); cards.set(e.task, foot); log.append(c); log.scrollTop = 1e9;
};
// The day's brief as rows from the lists themselves; a row opens the place it was taken from.
const brief = (e) => {
  const c = el("div", "brief"); c.append(el("b", "", "Günün icmalı"), el("small", "", e.day));
  for (const r of e.rows) { const b = el("button", r.warn ? "warn" : ""); b.type = "button"; b.title = r.about || "Aç"; b.append(el("span", "", r.when), el("span", "", r.text)); b.onclick = () => act(r.path ? { do: "open", path: r.path } : { do: "show", what: r.show }); c.append(b); }
  if (e.more) c.append(el("small", "", `və daha ${e.more}`)); if (!e.rows.length) c.append(el("small", "", "Tarixi yaxın olan iş yoxdur.")); log.append(c);
  log.scrollTop += (c.previousElementSibling || c).getBoundingClientRect().top - log.getBoundingClientRect().top; // its own words stay in sight above the rows
};
// The pages an answer rests on; they open in the person's own browser.
const sources = (e) => {
  const p = el("p", "sources", "Mənbə: "), near = log.scrollHeight - log.scrollTop - log.clientHeight < 60;
  e.rows.filter((r) => /^https?:\/\//.test(r.url)).forEach((r) => { const a = el("a", "", r.site); a.href = r.url; a.title = r.title; a.target = "_blank"; a.rel = "noreferrer noopener"; p.append(a, " "); }); log.append(p); if (near) log.scrollTop = 1e9;
};
// What it remembered, with a way back at once.
const kept = (e) => {
  const p = line("step", e.text + " "); if (!e.id) return;
  const b = el("button", "", e.gone ? "Qaytar" : "Sil"); b.type = "button"; p.append(b);
  b.onclick = async () => { b.disabled = true; try { await api("memory", e.gone ? { back: e.id } : { drop: e.id }); b.replaceWith(e.gone ? "Qaytarıldı." : "Silindi."); } catch (x) { b.replaceWith(x.message); } };
};
// The brain of this computer learns from the person: under its last answer they may write how it should have been.
let learns = false, wish = "", lesson = null;
const teach = (p, said) => {
  lesson?.remove(); const b = lesson = el("button", "teach", "Öyrət"); b.type = "button"; b.title = "Bu cavab necə olmalı idi?"; p.after(b);
  b.onclick = () => {
    const f = el("form", "teach"), t = el("textarea"), ok = el("button", "go", "Yadda saxla"), no = el("button", "", "Ləğv et"), foot = el("div"), say = el("small", "", "Düzgün cavabı öz sözlərinizlə yazın.");
    t.value = p.textContent; t.maxLength = 900; t.rows = 3; t.setAttribute("aria-label", "Düzgün cavab"); no.type = "button"; foot.append(ok, no); f.append(say, t, foot); b.replaceWith(f); lesson = null; t.focus(); f.scrollIntoView({ block: "nearest" });
    no.onclick = () => { f.remove(); U.input.focus(); };
    f.onsubmit = async (e) => { e.preventDefault(); ok.disabled = true; try { await api("memory", { teach: { said, answer: t.value } }); f.replaceWith(el("p", "step", "Öyrəndim. Buna oxşar mesajda belə danışacağam.")); U.input.focus(); } catch (x) { ok.disabled = false; say.textContent = x.message; } };
  };
};
// It speaks first. Aloud only when the voice is on and nobody is talking or writing.
let missed = false;
const aside = async (e) => {
  if (document.hidden) { missed = true; return; }
  open(true);
  if ((V.on || V.listening) && !V.taking && !V.hearing && !busy && await V.free() && await V.ready() && !busy) { V.speak(e.say ?? e.text); V.flush(); }
};
document.addEventListener("visibilitychange", () => { if (!document.hidden && missed) { missed = false; open(true); } if (!document.hidden) soon(0); });
// The model leaves empty lines where its orders were.
const over = () => { if (bubble) bubble.textContent = bubble.textContent.trimEnd(); bubble = null; };
const event = (e, live) => {
  if (e.type === "me") begun = true;
  const here = live && mine && begun; // what another window asked for is only written here, and so is the rest of the answer before this one
  if (e.type === "me") { over(); wish = e.text; lesson?.remove(); line("me", e.text); }
  else if (e.type === "text") { if (!bubble) bubble = line("said", ""); const near = log.scrollHeight - log.scrollTop - log.clientHeight < 60; bubble.textContent += e.text; if (near) log.scrollTop = 1e9; if (here) { if (aloud) V.speak(e.say ?? e.text); else H?.more(e.text); } }
  else if (e.type === "look") { over(); line("step", LOOKS[e.what] + (e.about ? `: ${e.about}` : "")); if (here && aloud) V.flush(); }
  else if (e.type === "do") { if (here) act(e); }
  else if (e.type === "task") { card(e); over(); if (live) open(true); }
  else if (e.type === "settled") { cards.get(e.task)?.replaceChildren(el("small", e.bad ? "bad" : "", e.text)); if (live) window.aetherAgents?.wake(); } // the head starts to think
  else if (e.type === "news") { line("note", e.text); if (live && document.hidden) missed = true; if (live && !document.hidden) { open(true); if (V.on || V.listening) { V.speak(e.text, "az"); V.flush(); } } } // the program's own words are Azerbaijani
  else if (e.type === "own") { over(); line("said own", e.text); if (live) aside(e); }
  else if (e.type === "brief") { over(); brief(e); }
  else if (e.type === "sources") { sources(e); }
  else if (e.type === "memory") { over(); kept(e); }
  else if (e.type === "wiped") { log.replaceChildren(); over(); past.hidden = true; open(false); }
  else if (e.type === "error") { line("bad", e.message); if (here && aloud) { V.speak(e.message, "az"); V.flush(); } }
  else if (e.type === "end") { if (here && aloud) V.flush(); const p = bubble || [...log.querySelectorAll(".said:not(.own)")].pop(); over(); if (live && learns && wish && !e.stopped && p) teach(p, wish); if (here) mine = false; }
};

/* ---------- asking the server ---------- */
const soon = (ms) => { clearTimeout(timer); timer = setTimeout(poll, ms); };
let asking = false, giving = false, sent = 0; // an answer asked for before the last message knows nothing of it
const poll = async () => {
  if (asking) return soon(80);
  asking = true; const before = sent;
  try {
    // `here`: somebody is looking, and is not in the middle of saying or writing something.
    const here = !document.hidden && !V.taking && !V.hearing && !V.speaking && !U.input.value;
    const got = await api("chat?after=" + after + (here ? "&here=1" : "")), live = !first; failed = 0; learns = got.learns; V.lang = got.lang || "az";
    if (got.last < after) { after = 0; log.replaceChildren(); first = true; soon(0); return; } // the server started anew
    for (const e of got.events) { after = e.seq; event(e, live); }
    if (first) { first = false; for (const [id, foot] of cards) if (id !== got.task && foot.querySelector("button")) foot.replaceChildren(el("small", "", "Artıq gözləmir.")); past.hidden = !log.childElementCount; }
    if (got.events.length) { past.hidden = false; touched = performance.now(); }
    if (before !== sent || giving) { soon(giving ? 80 : 0); return; }
    if (busy !== got.busy || got.events.length) { busy = got.busy; face(); }
  } catch { failed++; if (busy) { busy = false; mine = false; line("bad", "Server cavab vermədi. AETHER-i yenidən açın."); face(); } }
  finally { asking = false; }
  soon(busy ? 120 : failed ? 8000 : document.hidden ? 6000 : 2000);
};
const screen = () => {
  const s = B.state, on = [];
  if (window.aetherNexus?.isOpen) on.push("NEXUS xidmət xəritəsi açıqdır");
  if (!document.querySelector("#agents")?.hidden) on.push("agent paneli açıqdır");
  if (!document.querySelector("#fs")?.hidden) on.push("fayl paneli açıqdır");
  if (s.sel >= 0) on.push("seçilmiş fayl: " + B.files[s.sel].p); else if (s.grp >= 0) on.push("açıq layihə: " + B.groups[s.grp].name);
  return on.join("; ") || (B.dozing ? "üz (IDENTITY)" : "faylların xəritəsi");
};
// A message for the model. Returns false when it could not be given.
const send = async (text, spoken = false) => {
  open(true); V.hush(); aloud = spoken || V.on; mine = true; begun = false; busy = giving = true; sent++; bubble = null; face();
  if (aloud && !(await V.ready())) { aloud = false; edge(); }
  try { await api("chat", { text, screen: screen(), spoken }); sent++; busy = true; touched = performance.now(); soon(60); return true; }
  catch (e) { mine = false; busy = false; line("bad", e.message); face(); soon(200); return false; }
  finally { giving = false; }
};

/* ---------- voice ---------- */
let told = false;
const edge = () => {
  if (told) return; told = true; open(true);
  const p = line("note", "Azərbaycan səsi açılmadı: Microsoft Edge və internet lazımdır. "), b = el("button", "", "Edge-də aç"); b.type = "button"; p.append(b);
  b.onclick = async () => { try { await api("edge", {}); p.textContent = "Edge pəncərəsi açıldı."; } catch (x) { p.textContent = x.message; } };
};
const inform = () => { if (V.told) return; V.told = true; note("Mikrofondan gələn səs yalnız bu kompüterdə mətnə çevrilir və saxlanmır. " + (learns ? "Cavabı bu kompüterdəki model yazır" : "Həmin mətn Claude-a gedir") + ", son söhbət bu kompüterdə yadda qalır. " + (V.local() ? "Cavabı da bu kompüterdəki səs oxuyur." : "Cavabın mətni isə oxunmaq üçün Microsoft-a gedir.")); };
const speaker = async (on) => { if (on) { const ok = await V.ready(); inform(); if (!ok) { edge(); return; } } V.on = on; face(); };
loud.onclick = () => speaker(!V.on);
// Which voice speaks. A chosen one says its name at once.
const menu = el("div", "panel ui"); menu.id = "voices"; menu.hidden = true; menu.setAttribute("role", "dialog"); menu.setAttribute("aria-label", "Səs"); document.body.append(menu);
const shutMenu = (back) => { if (menu.hidden) return; menu.hidden = true; pick.setAttribute("aria-expanded", "false"); if (back) pick.focus(); };
const HELLO = { az: "Salam, mən ", en: "Hello, I am ", tr: "Merhaba, ben ", ru: "Здравствуйте, я ", de: "Hallo, ich bin ", fr: "Bonjour, je suis ", es: "Hola, soy " };
const hello = async () => { V.hush(); if (await V.ready()) { V.speak((HELLO[V.lang] || HELLO.az) + V.name.split(" ")[0] + "."); V.flush(); } else edge(); };
// Sentences with a feeling: ElevenLabs says them with the person's own key, which the server locks away and never gives back.
let felt = {}, why = "";
const feeling = async (body = {}) => { felt = await api("feeling", body); V.feels = felt.voices.filter((f) => felt.on || felt.ready.kept[f]); why = ""; };
feeling().catch(() => {});
// Without the internet the kept sentences sound, the rest is said plainly: nothing to report.
V.unfelt = (text, code) => { if (text === why || code === "off" || code === "offline" && Object.values(felt.ready?.kept || {}).some(Boolean)) return; why = text; note(text + " Bu cümləni adi səs oxuyur."); };
// Sentences made once and kept on this computer (app/ready.py).
const drawReady = (family) => {
  const told = el("p"), foot = el("div", "foot"), make = el("button", "", "Hazır ifadələri yarat"); make.type = "button"; foot.append(make);
  const show = () => {
    const { kept, all, busy, why } = felt.ready, n = kept[family] || 0; make.hidden = busy || n >= all; make.textContent = n ? "Qalanını yarat" : "Hazır ifadələri yarat";
    told.textContent = n >= all ? `${all} hazır ifadə bu kompüterdədir, internetsiz də hisslə səslənir.` : busy ? `Hazır ifadələr yaradılır: ${n}/${all}` : (why ? why + " " : "") + (n ? `${n}/${all} hazır ifadə saxlanıb.` : `${all} qısa ifadə bir dəfə yaradılıb bu kompüterdə saxlanır və internetsiz də hisslə səslənir. Bu, təxminən 5500 kredit xərcləyir.`);
    if (busy) setTimeout(async () => { if (!told.isConnected || menu.hidden) return; try { await feeling(); show(); } catch (x) { told.textContent = x.message; } }, 1500);
  };
  make.onclick = async () => { try { await feeling({ ready: family }); show(); } catch (x) { told.textContent = x.message; } };
  show(); return [told, foot];
};
const drawFeeling = () => {
  const part = el("div", "feels"), say = el("p"), redo = async (body) => { try { await feeling(body); part.replaceWith(drawFeeling()); menu.querySelector(".feels input,.feels button")?.focus(); } catch (x) { say.textContent = x.message; } };
  part.append(el("b", "title", "Emosiyalı cümlələr"));
  if (felt.key) {
    const on = el("label", "check"), box = el("input"), foot = el("div", "foot"), test = el("button", "", "Sına"), off = el("button", "", "Açarı sil"); box.type = "checkbox"; box.checked = felt.on; on.append(box, el("span", "", "ElevenLabs ilə oxu")); test.type = off.type = "button"; test.disabled = !V.feels.includes(V.now.split(" ")[0]);
    box.onchange = () => redo({ on: box.checked }); off.onclick = () => redo({ key: null }); foot.append(test, off);
    test.onclick = async () => { V.hush(); why = ""; if (await V.ready()) { V.speak("⟦qorxu⟧Alo? Kimsə var orada?"); V.flush(); } };
    say.textContent = "Yalnız hisslə deyilən cümlələrin mətni ElevenLabs-ə gedir və kredit xərcləyir. Robotik effekt onlara da qoşulur."; part.append(on, foot, say);
    if (V.feels.includes(V.now.split(" ")[0]) || felt.voices.includes(V.now.split(" ")[0])) part.append(...drawReady(V.now.split(" ")[0]));
    // The copy of our own voice at ElevenLabs: the person makes it there from the sample and writes its id here.
    const family = V.now.split(" ")[0];
    if (["Etherion", "Etherial"].includes(family)) {
      const own = felt.own.includes(family), told = el("p"), f = el("form"), id = el("input"), ok = el("button", "", own ? "Dəyiş" : "Yaz"), row = el("div", "foot"), make = el("button", "", "Nümunə hazırla"), drop = el("button", "", "Səsi ayır");
      told.textContent = own ? family + " emosiyanı öz səsi ilə deyir." : (family === "Etherion" ? "Hələ Abbas səsi ilə deyir. " : "Etherial üçün hələ səs yoxdur. ") + "Öz səsi üçün: nümunəni hazırlayın, ElevenLabs-də ondan «Instant Voice Clone» yaradın, səsin ID-sini bura yazın.";
      id.placeholder = family + " səs ID-si"; id.autocomplete = "off"; id.setAttribute("aria-label", family + " səs ID-si"); f.append(id, ok); f.onsubmit = (e) => { e.preventDefault(); redo({ family, voice: id.value }); };
      make.type = drop.type = "button"; drop.onclick = () => redo({ family, voice: null });
      make.onclick = async () => { make.disabled = true; told.textContent = "Hazırlanır, bir dəqiqəyə qədər çəkə bilər."; try { const r = await api("feeling", { sample: V.now }); told.textContent = `Hazırdır (${r.seconds} saniyə): ${r.path}`; } catch (x) { told.textContent = x.message; } make.disabled = false; };
      row.append(make); if (own) row.append(drop); part.append(told, f, row);
    }
  } else {
    const f = el("form"), key = el("input"), ok = el("button", "", "Qoş"); key.type = "password"; key.autocomplete = "off"; key.placeholder = "ElevenLabs API açarı"; key.setAttribute("aria-label", "ElevenLabs API açarı"); f.append(key, ok);
    say.textContent = "Qorxu, sevinc kimi hisslə deyilən cümlələri ElevenLabs oxuya bilər. Bunun üçün öz hesabınız (18 yaşdan) və açarınız lazımdır. Açar bu kompüterdə qorunub saxlanır."; f.onsubmit = (e) => { e.preventDefault(); const typed = key.value; key.value = ""; redo({ key: typed }); }; part.append(f, say);
  }
  return part;
};
const drawMenu = async () => {
  await feeling().catch(() => {});
  const all = await V.voices(), near = all.some((v) => v.own); menu.replaceChildren(el("b", "title", "Səs"));
  // The language in which it speaks and hears; the words on the screen stay Azerbaijani.
  await window.aetherMemory?.ask().then((got) => {
    const row = el("label", "lang"), which = el("select"); V.lang = got.lang;
    for (const l of got.langs) { const o = el("option", "", l.name); o.value = l.id; o.selected = l.id === got.lang; which.append(o); }
    which.onchange = async () => { const was = V.lang; which.disabled = true; try { V.lang = (await window.aetherMemory.ask({ lang: which.value })).lang; hello(); } catch (e) { which.value = was; note(e.message); } which.disabled = false; which.focus(); };
    row.append(el("span", "", "Danışıq dili"), which); menu.append(row);
  }).catch(() => {});
  all.forEach((v) => {
    const b = el("button", "folder"), what = /^Etheri(on|al)/.exec(v.name); b.type = "button"; b.setAttribute("aria-pressed", v.on);
    b.append(el("b", "", v.name), el("small", "", (what ? (what[1] === "on" ? "kişi" : "qadın") : v.name === "Banu" ? "qadın" : v.name === "Babək" ? "kişi" : "") + (v.own ? ", bu kompüterdə" : ", Microsoft Edge, internetlə")));
    b.onclick = async () => { V.name = v.name; const at = [...menu.children].indexOf(b); hello(); await drawMenu(); menu.children[at]?.focus(); }; menu.append(b);
  });
  if (near) {
    const metal = el("label", "check"), box = el("input"); box.type = "checkbox"; box.checked = V.metal; box.disabled = !V.local(); metal.append(box, el("span", "", "Robotik effekt")); menu.append(metal);
    box.onchange = () => { V.metal = box.checked; hello(); };
    menu.append(drawFeeling());
  } else menu.append(el("p", "", "Etherion və Etherial bu kompüterdə tapılmadı və ya videokart onları aça bilmədi."));
};
pick.setAttribute("aria-haspopup", "dialog"); pick.setAttribute("aria-expanded", "false");
pick.onclick = async () => {
  if (!menu.hidden) { shutMenu(); return; }
  await drawMenu(); const r = pick.getBoundingClientRect(); menu.style.right = Math.max(12, innerWidth - r.right - 60) + "px"; menu.style.bottom = innerHeight - r.top + 12 + "px";
  menu.hidden = false; pick.setAttribute("aria-expanded", "true"); menu.querySelector("[aria-pressed=true]")?.focus();
};
document.addEventListener("pointerdown", (e) => { if (!menu.contains(e.target) && !pick.contains(e.target)) shutMenu(); }, true);
addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) { e.stopImmediatePropagation(); shutMenu(true); } }, true);
if (V.on) V.ready(); // the first sentence should not wait for the model
mic.onclick = async () => {
  if (V.speaking || busy && V.listening) { stop(); return; }
  if (V.listening) { V.listen(false); return; }
  warm(); ear(); V.ready().then(inform); await V.listen(true); face(); // the voice also needs a moment
};
// The recogniser needs some seconds to load, so it begins when the pointer comes near the button.
const ear = () => api("ear", {}).then((r) => { if (r.cold) loading = performance.now(); }).catch(() => {});
mic.addEventListener("pointerenter", ear); mic.addEventListener("focus", ear);
V.held = () => busy; V.change = (why) => { if (why) note(why); face(); };
V.problem = () => { note("Səsi oxumaq alınmadı. Cavab yuxarıda yazılıb."); };
const ENOUGH = /^(dayan|besdi|besdir|sus|stop|mikrofonu sondur|sagol besdir|enough|be quiet|dur|yeter|стоп|хватит|замолчи|genug|arrete|ça suffit|basta|para)$/;
V.heard = (text) => { if (ENOUGH.test(window.aetherCommands.fold(text).replace(/[^\p{L} ]/gu, "").trim())) { V.hush(); V.listen(false); return; } U.submit(text, true); };
setInterval(() => { if (V.listening) mic.style.setProperty("--level", V.level.toFixed(2)); }, 90);

/* ---------- the command line hands over what it does not do itself ---------- */
const stop = () => { V.hush(); if (busy) { mine = false; api("hush", {}).then(() => soon(0)).catch(() => {}); } face(); };
// Says whether there was anything to silence.
const quiet = () => { if (busy || V.speaking) stop(); else if (V.listening) V.listen(false); else return false; return true; };
// What a direct command says. An answer that is still being given is not interrupted by it.
let replies = 0;
const reply = async (text) => {
  if (!text || busy || !(V.on || V.listening)) return;
  const n = ++replies; V.hush();
  if (await V.ready() && n === replies && !busy) { V.speak(text, "az"); V.flush(); }
};
window.aetherChat = { send, stop, quiet, get busy() { return busy; }, reply };
past.onclick = () => open(box.hidden); shut.onclick = () => open(false);
// Escape: first silence, then the microphone (control.js asks `quiet`), then the log; only then the map's own step back.
addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  if (!box.hidden && (U.bar.contains(document.activeElement) || document.activeElement === document.body)) open(false); else return;
  e.preventDefault(); e.stopImmediatePropagation();
}, true);
U.input.addEventListener("blur", () => setTimeout(face, 0));
// The page does not reload itself in the middle of a conversation.
const hold = window.aetherHold;
window.aetherHold = () => hold?.() || busy || V.speaking || V.listening || V.hearing || !!U.input.value || !box.hidden && performance.now() - touched < 90000;
face(); poll();
}
}
