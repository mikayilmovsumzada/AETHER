// The master folder: its name under CORTEX, and the list to change it.
{
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const api = async (path, body) => {
  const r = await fetch("/api/" + path, body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const data = await r.json().catch(() => null);
  if (!r.ok || !data) throw new Error(data?.message || "Server cavab vermədi. AETHER-i yenidən açın.");
  return data;
};
const head = document.querySelector("#left header");
if (head) {
const button = el("button"); button.id = "rootbtn"; button.type = "button"; button.setAttribute("aria-expanded", "false"); button.title = "Əsas qovluğu dəyiş";
const list = el("div", "panel ui"); list.id = "roots"; list.hidden = true; list.setAttribute("role", "dialog"); list.setAttribute("aria-label", "Əsas qovluq");
head.append(button); document.body.append(list);
let now = "";
const close = (back) => { if (list.hidden) return; list.hidden = true; button.setAttribute("aria-expanded", "false"); if (back) button.focus(); };
const draw = (data, wrong) => {
  now = data.folders.find((f) => f.now)?.path || ""; button.replaceChildren(el("b", "", data.folders.find((f) => f.now)?.name || "?"), el("span", "", "dəyiş"));
  list.replaceChildren(el("b", "title", "Əsas qovluq"), el("p", "", "Xəritə və agentlər bu qovluqda işləyir. Hər qovluğun öz agentləri var."));
  data.folders.forEach((f) => {
    const b = el("button", "folder"); b.type = "button"; b.setAttribute("aria-pressed", f.now); b.append(el("b", "", f.name), el("small", "", f.path));
    b.onclick = () => f.now ? close(true) : go(b, { path: f.path }, data); list.append(b);
  });
  const other = el("button", "other", "Başqa qovluq seç…"); other.type = "button"; other.onclick = () => go(other, { pick: true }, data);
  list.append(other); if (wrong) { const p = el("p", "bad", wrong); p.setAttribute("role", "alert"); list.append(p); }
};
const go = async (from, body, data) => {
  list.querySelectorAll("button").forEach((b) => { b.disabled = true; });
  if (body.pick) from.textContent = "Windows pəncərəsində seçin…";
  try {
    const next = await api("root", body), path = next.folders.find((f) => f.now)?.path;
    if (path !== now) { location.reload(); return; } // everything on the page belongs to the folder
    draw(next);
  } catch (e) { draw(data, e.message); }
};
const open = async () => { try { draw(await api("roots")); } catch (e) { draw({ folders: [] }, e.message); } list.style.top = Math.max(14, button.getBoundingClientRect().bottom + 8) + "px"; list.hidden = false; button.setAttribute("aria-expanded", "true"); list.querySelector("button")?.focus(); };
button.onclick = () => list.hidden ? open() : close();
document.addEventListener("pointerdown", (e) => { if (!list.contains(e.target) && !button.contains(e.target)) close(); }, true);
window.addEventListener("keydown", (e) => { if (e.key === "Escape" && !list.hidden) { e.stopImmediatePropagation(); close(true); } }, true);
window.aetherRoot = { open };
// The page is always new, the program behind it only since its last start. When the two differ, the person is told.
const news = el("div", "panel ui"); news.id = "news"; news.hidden = true; news.setAttribute("role", "status"); document.body.append(news);
const again = async (b, p) => {
  b.disabled = true; b.textContent = "Başlayır…";
  try { await api("restart", {}); } catch (e) { p.textContent = e.message; b.disabled = false; b.textContent = "Yenidən başlat"; return; }
  await new Promise((r) => setTimeout(r, 1200));
  for (let k = 0; k < 40; k++) { try { if ((await fetch("/api/fresh")).ok) { location.reload(); return; } } catch { /* not up yet */ } await new Promise((r) => setTimeout(r, 500)); }
  p.textContent = "Açılmadı. AETHER-i bağlayıb AETHER.bat ilə yenidən açın."; b.remove();
};
const fresh = () => api("fresh").then((d) => {
  if (!d.old) { news.hidden = true; return; } if (!news.hidden) return;
  const p = el("p", "", d.can ? "AETHER yenilənib." : "AETHER yenilənib. Qara pəncərəni bağlayıb AETHER.bat ilə yenidən açın."); news.replaceChildren(p);
  if (d.can) { const b = el("button", "", "Yenidən başlat"); b.type = "button"; b.onclick = () => again(b, p); news.append(b); } news.hidden = false;
}).catch(() => {});
fresh(); addEventListener("focus", fresh); setInterval(() => { if (!document.hidden) fresh(); }, 60000);
api("roots").then((d) => draw(d)).catch(() => { button.hidden = true; });
}
}
