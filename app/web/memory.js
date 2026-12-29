// «Yaddaş»: everything IDENTITY remembers, with a button to delete each note, and whether it may speak first.
{
const U = window.aetherControl, talk = document.querySelector("#talk header");
if (U && talk) {
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const ask = async (body) => {
  const r = await fetch("/api/memory", body ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) } : undefined);
  const got = await r.json().catch(() => ({})); if (!r.ok) throw new Error(got.message || "Server cavab vermədi."); return got;
};
const MONTHS = "yanvar fevral mart aprel may iyun iyul avqust sentyabr oktyabr noyabr dekabr".split(" ");
const date = (ts, hour) => { const d = new Date(ts * 1000); return `${d.getDate()} ${MONTHS[d.getMonth()]} ${d.getFullYear()}` + (hour ? ` ${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}` : ""); };
const box = el("div", "panel ui"), key = el("button", "", "Yaddaş"); box.id = "memory"; box.hidden = true; key.type = "button"; key.id = "t-memory";
box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Yaddaş"); key.setAttribute("aria-haspopup", "dialog"); key.setAttribute("aria-expanded", "false");
document.body.append(box); talk.insertBefore(key, talk.lastChild);
let back = null; // where the focus returns
const button = (text, work) => { const b = el("button", "", text); b.type = "button"; b.onclick = async () => { b.disabled = true; try { await work(b); } catch (e) { b.disabled = false; tell(e.message); } }; return b; };
const status = el("p", "status"); status.setAttribute("role", "status");
const tell = (text) => { status.textContent = text; };
const draw = (got) => {
  const list = el("ul"), own = el("label", "check"), tick = el("input"), foot = el("div", "foot");
  for (const n of got.notes) {
    const li = el("li"), text = el("div"); text.append(el("span", "", n.text), el("small", "", n.when ? `xatırlatma: ${date(n.when, true)}` : date(n.ts)));
    const drop = button("Sil", async () => {
      await ask({ drop: n.id }); tell(""); text.classList.add("gone");
      const undo = button("Qaytar", async () => { draw(await ask({ back: n.id })); }); drop.replaceWith(undo); undo.focus();
    });
    drop.setAttribute("aria-label", `Sil: ${n.text}`); li.append(text, drop); list.append(li);
  }
  tick.type = "checkbox"; tick.checked = got.own; own.append(tick, el("span", "", "Özündən söz aça bilsin"));
  tick.onchange = async () => { try { await ask({ own: tick.checked }); tell(""); } catch (e) { tick.checked = !tick.checked; tell(e.message); } };
  const net = el("label", "check"), out = el("input"); out.type = "checkbox"; out.checked = got.net; net.append(out, el("span", "", "İnternetdə axtara bilsin"));
  out.onchange = async () => { try { await ask({ net: out.checked }); tell(""); } catch (e) { out.checked = !out.checked; tell(e.message); } };
  if (got.talk) {
    let sure = false; const wipe = button("Son söhbəti unut", async (b) => {
      if (!sure) { sure = true; b.disabled = false; b.textContent = "Geri qayıtmır, silinsin?"; return; }
      draw(await ask({ clear: "talk" })); tell("Söhbət silindi, qeydlər qaldı.");
    });
    foot.append(wipe);
  }
  // Which model thinks. The change is at once; the memory stays the same.
  const brain = el("label", "brain"), which = el("select"), school = el("details");
  for (const b of got.brains) { const o = el("option", "", b.name); o.value = b.id; o.selected = b.id === got.brain; which.append(o); }
  which.onchange = async () => { which.disabled = true; try { draw(await ask({ brain: which.value })); tell("Beyin dəyişdi. Yaddaş eyni qalır."); } catch (e) { which.value = got.brain; which.disabled = false; tell(e.message); } };
  brain.append(el("span", "", "Beyin"), which);
  if (got.lessons.length) {
    const taught = el("ul"); school.append(el("summary", "", `Öyrətdikləriniz: ${got.lessons.length}`), taught);
    for (const n of got.lessons) {
      const li = el("li"), text = el("div"), drop = button("Sil", async () => { await ask({ unteach: n.id }); li.remove(); });
      drop.setAttribute("aria-label", `Sil: ${n.said}`); text.append(el("small", "", n.said), el("span", "", n.answer)); li.append(text, drop); taught.append(li);
    }
  }
  const top = el("header"), shut = el("button", "", "✕"); shut.type = "button"; shut.setAttribute("aria-label", "Bağla"); shut.onclick = () => close(); top.append(el("b", "title", "Yaddaş"), shut);
  box.replaceChildren(top, got.notes.length ? list : el("p", "", "Hələ qeyd yoxdur. IDENTITY söhbətdə vacib olanı özü yazır, «yadda saxla» da deyə bilərsiniz."), own,
    el("p", "", "Agent işini bitirəndə, xidmətdə problem olanda, tarix yaxınlaşanda və uzun fasilədən sonra ilk sözü o deyir."), net,
    el("p", "", "Sual tələb edəndə axtarış sözləri DuckDuckGo-ya, açılan səhifənin saytına isə sorğu gedir. Oxuduğu səhifələr cavabın altında görünür."), brain,
    el("p", "", got.learns ? "Modelin özü bu kompüterdədir, söhbət heç yerə göndərilmir (internet axtarışının sözlərindən başqa). Cavabın altındakı «Öyrət» ilə ona necə danışmağı göstərin." : "Yazdığınız Claude-a gedir və onun limitindən işləyir."), ...(got.lessons.length ? [school] : []), foot, status);
  tell("");
};
const close = () => { if (box.hidden) return; box.hidden = true; key.setAttribute("aria-expanded", "false"); if (back?.isConnected) back.focus(); };
const open = async () => {
  if (!box.hidden) return;
  try { draw(await ask()); } catch (e) { U.say(e.message); return; }
  back = document.activeElement; box.style.bottom = U.bar.offsetHeight + 24 + "px"; box.hidden = false; key.setAttribute("aria-expanded", "true"); box.querySelector("button")?.focus();
};
key.onclick = () => (box.hidden ? open() : close());
document.addEventListener("pointerdown", (e) => { if (!box.contains(e.target) && e.target !== key) close(); }, true);
addEventListener("keydown", (e) => { if (e.key === "Escape" && !box.hidden) { e.stopImmediatePropagation(); close(); } }, true);
window.aetherMemory = { open, close, ask, get isOpen() { return !box.hidden; } };
}
}
