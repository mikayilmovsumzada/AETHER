// The command line under the head: CORTEX is driven from here (voice will feed the same commands).
{
const B = window.brain, C = window.aetherCommands;
if (B) {
const H = window.aetherHead || { set() {}, hit: () => false };
const bar = document.createElement("form"); bar.id = "cmd"; bar.className = "panel ui";
bar.innerHTML = '<p id="say" role="status" aria-live="polite" hidden></p><label><span id="mood">gözləyir</span><input type="search" id="order" placeholder="Əmr yaz: tap, aç, geri, kömək" autocomplete="off" spellcheck="false" aria-label="Əmr"></label>';
document.body.append(bar);
const name = document.createElement("div"); name.id = "name"; name.className = "ui"; name.setAttribute("aria-hidden", "true");
name.innerHTML = "<b>AETHER</b><span></span>"; document.body.append(name);
B.onFrame(() => document.body.classList.toggle("rest", B.dozing)); // the name stands there while the brain sleeps
const input = bar.querySelector("#order"), say = bar.querySelector("#say"), moodText = bar.querySelector("#mood");
const NAMES = { idle: ["gözləyir", "#5fe8cf"], listening: ["dinləyir", "#7fdcff"], thinking: ["düşünür", "#a98bff"], asking: ["təsdiq gözləyir", "#ffd34d"] };
const HELP = "agentlər: agent panelini açır. codex-ə tapşır: … (claude üçün də): tapşırığı panelə yazır, siz göndərirsiniz. fayllar: qovluqlara baxmaq, köçürmək, ad dəyişmək, silmək. jurnal: agentlərin gördüyü işlər və token xərci. nexus: saytların, botların və tapşırıqların vəziyyəti. qovluq: əsas qovluğu dəyişir. beyin (və ya başa klik): beyni yandırır. tap ad: faylı axtarır. aç ad: layihəni və ya faylı açır. geri: bir addım geri. qalaktika, zaman: başqa görünüş.";
// Lights the brain, wherever the map was.
const wake = () => { B.setShape(1); B.wake(true); };
const BRAIN = ["beyin", "beyni", "cortex", "cortexi"];

let back, working = "", now = "idle";
// While an agent is at work the head keeps thinking (or asking), whatever else happens.
const feel = (state) => { clearTimeout(back); now = state; const s = state === "idle" && working ? working : state; H.set(s); moodText.textContent = name.lastChild.textContent = NAMES[s][0]; document.documentElement.style.setProperty("--pulse", NAMES[s][1]); };
window.aetherWorking = (on) => { if (on !== working) { working = on; feel(now); } };
const answer = (text) => { say.textContent = text; say.hidden = !text; };
const base = (p) => C.fold(p.split("/").pop());
const find = (what) => { const words = what.split(" "); return B.files.map((_, i) => i).filter((i) => { const text = C.fold(B.files[i].p + " " + (B.files[i].h || "")); return words.every((w) => text.includes(w)); }); };
// Shows the matches in the list on the left, the same way as typing in the search box.
const list = (what) => { const q = document.querySelector("#q"); q.value = what; q.dispatchEvent(new Event("input")); };

const search = (what) => {
  const hits = find(what);
  if (hits.length === 1) { B.pick(hits[0]); return `Tapdım: ${B.files[hits[0]].p}`; }
  list(what);
  return hits.length ? `${hits.length} fayl tapıldı, siyahı soldadır.` : "Belə fayl tapmadım.";
};
const open = (what) => {
  if (BRAIN.includes(what)) { wake(); return ""; }
  let g = B.groups.findIndex((x) => C.fold(x.name) === what);
  if (g < 0) g = B.groups.findIndex((x) => C.fold(x.name).startsWith(what));
  const exact = B.files.map((_, i) => i).filter((i) => { const n = base(B.files[i].p); return n === what || n.replace(/\.[^.]+$/, "") === what; });
  if (g >= 0) { B.openGroup(g); return `${B.groups[g].name} açıldı.`; }
  if (exact.length === 1) { B.pick(exact[0]); return `Açıldı: ${B.files[exact[0]].p}`; }
  return search(what);
};
// One step back: out of a file or project first, then the brain goes dark and the head is there again.
const back1 = (busy) => { if (busy) B.clear(); else B.wake(false); };
const run = (cmd) => {
  if (cmd.do === "help") return HELP;
  if (cmd.do === "root") { window.aetherRoot?.open(); return ""; }
  if (cmd.do === "nexus") { window.aetherNexus?.open(); return ""; }
  // Everything else happens on the map of files, so the map of services makes room. Going back only closes it.
  if (window.aetherNexus?.isOpen && cmd.do !== "unknown") { window.aetherNexus.close(); if (cmd.do === "home") return ""; }
  if (cmd.do === "agents" || cmd.do === "task" || cmd.do === "journal") { window.aetherAgents?.open(cmd); return cmd.do === "task" ? "Tapşırıq paneldədir. Yoxlayıb «Göndər» basın." : ""; }
  if (cmd.do === "files") { window.aetherFiles?.open(); return ""; }
  if (cmd.do === "home") { back1(B.busy); return ""; }
  if (cmd.do === "shape") { if (cmd.shape === 1) wake(); else B.setShape(cmd.shape); return ""; }
  if (cmd.do === "search") return search(cmd.what);
  if (cmd.do === "open") return open(cmd.what);
  return "Bu əmri bilmirəm. «kömək» yaz.";
};

bar.onsubmit = (e) => {
  e.preventDefault();
  const cmd = C.parse(input.value);
  if (!cmd) return;
  feel("thinking");
  answer(run(cmd));
  input.value = "";
  back = setTimeout(() => feel(document.activeElement === input ? "listening" : "idle"), 900);
};
// A search field has no submit button, so Enter is handled here.
input.addEventListener("keydown", (e) => { if (e.key === "Enter" && document.activeElement === document.body) { e.preventDefault(); input.focus(); } });
feel("idle");
// The map answers Escape and clicks first, so what was open is noted before it does (the capture phase).
let busy = false, down = null;
addEventListener("keydown", (e) => { if (e.key === "Escape") busy = B.busy || document.body.classList.contains("clean") || B.state.cut !== null || document.activeElement !== document.body; }, true);
addEventListener("keydown", (e) => { if (e.key === "Escape" && !busy) B.wake(false); });
addEventListener("pointerdown", (e) => { busy = B.busy; down = [e.clientX, e.clientY]; }, true);
B.canvas.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6 || document.body.classList.contains("clean") || B.state.shape !== 1) return;
  if (H.hit(e.clientX, e.clientY)) { if (!B.awake) B.wake(true); }
  else if (!busy && B.nearest(e.clientX, e.clientY, 13) < 0) B.wake(false);
});
B.canvas.addEventListener("pointermove", (e) => { B.canvas.style.cursor = !e.buttons && !B.awake && H.hit(e.clientX, e.clientY) ? "pointer" : ""; });
}
}
