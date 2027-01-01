// What a typed (later: spoken) command means. No page or 3D here, so it can be tested alone.
{
// The same folding as the map's search: Azerbaijani letters match their plain Latin ones.
const fold = (s) => s.toLowerCase().replace(/i̇/g, "i").replace(/ə/g, "e").replace(/ı/g, "i").replace(/ş/g, "s").replace(/ç/g, "c").replace(/ğ/g, "g").replace(/ö/g, "o").replace(/ü/g, "u");
const FILLER = new Set(["layihe", "layiheni", "layihesini", "fayl", "fayli", "faylini", "qovluq", "qovlugu", "qovlugunu"]);
const SHAPES = ["qalaktika", "beyin", "zaman"];
const VERBS = { search: ["tap", "axtar"], open: ["ac", "goster"] };

// "tap server" and "server tap" are both fine: Azerbaijani puts the verb last.
const TASK = /^\s*(claude|klod|codex|kodeks|gemini|cemini|antigravity)(?:\s*[-’']?\s*y?[əea](?![a-zə]))?\s+tap[sş][ıi]r(?![a-zəığöüşç])\s*[:,]?\s*/i;
const parse = (text) => {
  // The task keeps its own letters: only the words before it are read as a command.
  const task = TASK.exec(text);
  if (task) return { do: "task", provider: /^(codex|kodeks)/i.test(task[1]) ? "codex" : /^(gemini|cemini|antigravity)/i.test(task[1]) ? "antigravity" : "claude", text: text.slice(task[0].length).trim() };
  const words = fold(text).trim().split(/\s+/).filter(Boolean), all = words.join(" ");
  if (!words.length) return null;
  if (all === "komek" || all === "?") return { do: "help" };
  if (all === "agentler" || all === "agent" || all === "agentleri ac" || all === "ac agentleri") return { do: "agents" };
  if (["jurnal", "jurnali ac", "ac jurnali", "jurnal ac", "ac jurnal", "jurnali goster", "goster jurnali"].includes(all)) return { do: "journal" };
  if (/^(ac |goster )?(audit(i|-i)?|auditpulse(-?u)?|audit pulse(-?u)?)( ac| goster)?$/.test(all)) return { do: "audit" };
  if (/^(ac |goster )?komputer jurnali(ni)?( ac| goster)?$/.test(all)) return { do: "journal", src: "computer" };
  if (/^(ac |goster )?(fayllar|fayllari|fayl paneli|fayl panelini)( ac| goster)?$/.test(all)) return { do: "files" };
  if (/^(ac |goster )?(nexus(-?u)?|xidmetler(i)?)( ac| goster)?$/.test(all)) return { do: "nexus" };
  if (/^(esas )?(qovluq|qovlugu)( deyis| sec)?$/.test(all) || all === "deyis qovlugu") return { do: "root" };
  if (/^(ac |goster )?(yaddas(i|ini|in)?)( ac| goster)?$/.test(all)) return { do: "memory" };
  if (all === "geri" || all === "hamisi" || all === "sifirla") return { do: "home" };
  if (SHAPES.includes(all) || all === "cortex") return { do: "shape", shape: all === "cortex" ? 1 : SHAPES.indexOf(all) };
  for (const [name, verbs] of Object.entries(VERBS)) {
    const first = verbs.includes(words[0]), last = verbs.includes(words[words.length - 1]);
    if (!first && !last) continue;
    const what = (first ? words.slice(1) : words.slice(0, -1)).filter((w) => !FILLER.has(w)).map((w) => w.replace(/-(i|ni|u|nu)$/, "")).join(" ");
    return what ? { do: name, what, ...(words.some((w) => /^(qovlu[qg]|papka)/.test(w)) && { folder: true }), ...(words.some((w) => /^fayl(i|ini)?$/.test(w)) && { file: true }) } : { do: "unknown" }; // «aç» alone may mean the place just named
  }
  return { do: "unknown" };
};
globalThis.aetherCommands = { parse, fold };
}
