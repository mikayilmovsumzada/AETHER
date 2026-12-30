// The voice of AETHER. Speaking: Etherion and Etherial, made on this computer (app/mouth.py); where they are missing or fail,
// the Azerbaijani voices of Edge, in this window or in the Edge behind the server (app/speaker.py). Listening: the microphone,
// cut into utterances here and turned into text by the server on this same computer.
{
const H = window.aetherHead || { say() {}, more() {} };
const STORE = "aether-voice", RATE = 16000, synth = window.speechSynthesis;
let saved = { on: false, name: "Etherion", metal: true };
try { saved = { ...saved, ...JSON.parse(localStorage.getItem(STORE)) }; } catch { /* starts with the defaults */ }
if (saved.kind !== 2) { saved.name = { "Banu": "Etherial" }[saved.name] || "Etherion"; saved.kind = 2; } // chosen before the own voices came
const save = () => { try { localStorage.setItem(STORE, JSON.stringify(saved)); } catch { /* only for this window then */ } };
const V = window.aetherVoice = {
  get on() { return saved.on; }, set on(v) { saved.on = !!v; save(); if (!v) V.hush(); V.change(); },
  get name() { return saved.name; }, set name(v) { saved.name = v; save(); },
  get metal() { return saved.metal !== false; }, set metal(v) { saved.metal = !!v; save(); },
  get told() { return !!saved.told; }, set told(v) { saved.told = v; save(); },
  feels: [], // the voices whose sentences with a feeling ElevenLabs says (app/feeling.py)
  lang: "az", // the language of the conversation (app/tongue.py)
  loading: false, listening: false, hearing: false, speaking: false, level: 0,
  get taking() { return !!take; }, // the person is saying something right now
  change() {}, heard() {}, problem() {}, unfelt() {}, held: () => false, // the chat puts its own here
};

/* ---------- speaking ---------- */
const voices = (lang = "az") => (synth ? synth.getVoices().filter((v) => v.lang.toLowerCase().startsWith(lang)) : []);
const plain = (s) => s.toLowerCase().replace(/ə/g, "e");
const voice = (lang = "az") => { const all = voices(lang); return all.find((v) => plain(v.name).includes(plain(edgeName()))) || all[0]; };
const EDGE = ["Babək", "Banu"], edgeName = () => EDGE.includes(saved.name) ? saved.name : /^Etherial/.test(saved.name) ? "Banu" : "Babək";
// The list of voices comes a moment after the page.
const own = () => new Promise((done) => { if (!synth) return done(false); let n = 0; const look = () => { if (voices().length) done(true); else if (++n > (window.chrome?.webview ? 2 : 15)) done(false); else setTimeout(look, 120); }; look(); });
// The Edge without a window. Its utterances get the same events as the browser's own ones.
const far = {
  up: false, at: 0, id: 0, live: new Map(), reading: false,
  async ask(body) { const r = await fetch("/api/speaker", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }), d = await r.json(); if (!r.ok) throw new Error(d.message); return d; },
  async wake() { try { const at = (await far.ask({})).at; if (!far.live.size) far.at = at; far.up = true; } catch { far.lost(); } return far.up; },
  lost() { far.up = false; const all = [...far.live.values()]; far.live.clear(); all.forEach((u) => u.onerror({ error: "lost" })); },
  speak(u, text, lang = V.lang) { const id = far.id = Math.max(far.id + 1, Date.now()); far.live.set(id, u); far.asked = performance.now(); far.queue = (far.queue || Promise.resolve()).then(() => far.live.has(id) && far.ask({ id, text, name: edgeName(), lang })).catch(far.lost); far.read(); },
  cancel() { if (!far.live.size) return; far.live.clear(); far.queue = (far.queue || Promise.resolve()).then(() => far.ask({ hush: true })).catch(() => {}); },
  async read() {
    if (far.reading) return; far.reading = true;
    try {
      while (far.live.size) {
        const r = await fetch("/api/speaker?after=" + far.at), got = await r.json(); if (!r.ok || !got.alive) throw 0; far.at = got.at;
        for (const e of got.said) { const u = far.live.get(e.id); if (!u) continue; if (e.ev === "start") u.onstart(); else if (e.ev === "word") u.onboundary({ name: "word", charIndex: e.at }); else { far.live.delete(e.id); if (e.ev === "end") u.onend(); else u.onerror({ error: "voice" }); } }
        if (!got.said.length && performance.now() - far.asked > 60000) throw 0; // it went silent
      }
    } catch { far.lost(); } finally { far.reading = false; }
  },
};
const edge = async () => (far.up && !voices().length ? far.wake() : (await own()) || far.wake());
// The voices of this computer. A sentence is made while the one before it is being said.
const near = {
  names: [], live: new Set(), made: Promise.resolve(), told: Promise.resolve(), ctx: null, src: null, stop: null,
  ask(body, signal, where = "mouth") { return fetch("/api/" + where, { method: "POST", signal, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }); },
  // `Etherion` means its newest version, `Etherion 1.0` that one.
  get name() { return EDGE.includes(saved.name) ? "" : near.names.find((n) => n === saved.name) || near.names.find((n) => n.split(" ")[0] === saved.name.split(" ")[0]) || near.names[0] || ""; },
  async look(wake) { try { const r = await near.ask({ wake }), d = r.ok ? await r.json() : { voices: [] }; near.names = d.voices; near.loads(!!d.loading); } catch { near.names = []; } return !!near.name; },
  // The model needs about half a minute after AETHER is opened: the page says so, or the silence looks like a fault.
  loads(on) { if (V.loading !== on) { V.loading = on; V.change(); } clearTimeout(near.wait); if (on) near.wait = setTimeout(() => near.look(), 1000); },
  speak(u, text, mood = "", lang = V.lang) {
    const job = { u, text, mood, lang, name: near.name, metal: V.metal, stop: new AbortController() }; near.live.add(job);
    const sound = near.made.then(async () => {
      if (!near.live.has(job)) return null;
      near.ctx ||= new AudioContext(); if (near.ctx.state !== "running") await Promise.race([near.ctx.resume(), new Promise((r) => setTimeout(r, 900))]);
      if (near.ctx.state !== "running") throw new Error("still"); // the page may not sound before the first click
      if (job.mood) { // when it cannot, the voice of this computer says the same words
        try {
          const r = await near.ask({ text: seen(job.text), lang: job.lang, mood: job.mood, name: job.name, metal: job.metal }, job.stop.signal, "feeling"); if (!r.ok) { const d = await r.json(); throw Object.assign(new Error(d.message), { code: d.code || d.error }); }
          return await near.ctx.decodeAudioData(await r.arrayBuffer());
        } catch (e) { if (!near.live.has(job)) return null; V.unfelt(e.name === "Error" ? e.message : "Emosiyalı səs açılmadı.", e.code); }
      }
      const r = await near.ask({ text: told(job.text), lang: job.lang, name: job.name, metal: job.metal }, job.stop.signal); if (!r.ok) throw new Error((await r.json()).code);
      return near.ctx.decodeAudioData(await r.arrayBuffer());
    });
    near.made = sound.catch(() => {});
    near.told = Promise.all([near.told, near.made]).then(async () => {
      let buffer = null; try { buffer = await sound; } catch (e) { if (near.live.delete(job)) await near.fail(job, e); return; }
      if (!buffer || !near.live.has(job)) return;
      const src = near.src = near.ctx.createBufferSource(); src.buffer = buffer; src.connect(near.ctx.destination);
      u.onstart({ seconds: buffer.duration }); await new Promise((r) => { src.onended = near.stop = r; src.start(); });
      near.src = near.stop = null; if (near.live.delete(job)) u.onend();
    });
  },
  // Edge says the sentence instead, and the ones after it in their order.
  async fail(job, e) {
    if (e.message !== "still") { if (await near.look()) near.names = []; }
    const up = await edge(); if (!waiting.includes(job.u)) return; // silenced meanwhile
    if (!up || !byEdge(job.u, seen(job.text), job.lang)) { job.u.onerror({ error: "voice" }); return; }
    await new Promise((r) => { const wait = setInterval(() => { if (!waiting.includes(job.u)) { clearInterval(wait); r(); } }, 60); });
  },
  cancel() { for (const job of near.live) job.stop.abort(); near.live.clear(); try { near.src?.stop(); } catch { /* not started */ } near.stop?.(); },
};
const byEdge = (u, said, lang = V.lang) => {
  const v = voice(lang); if (!v) { if (far.up) far.speak(u, said.slice(0, 2000), lang); return far.up; }
  const real = u.real = new SpeechSynthesisUtterance(said); real.voice = v; real.lang = v.lang; real.rate = 1.05; // `u` holds it: the browser forgets utterances nobody holds
  for (const on of ["onstart", "onboundary", "onend", "onerror"]) real[on] = (e) => u[on](e);
  synth.speak(real); return true;
};
V.voices = async () => { await near.look(); return [...near.names.map((name) => ({ name, own: true, on: near.name === name })), ...EDGE.map((name) => ({ name, own: false, on: !near.name && edgeName() === name }))]; };
V.local = () => !!near.name;
Object.defineProperty(V, "now", { get: () => near.name }); // the full name of the voice of this computer that speaks
// Whether the page may sound without having been touched: a word of its own can come before the first click.
V.free = async () => {
  if (navigator.userActivation?.hasBeenActive) return true;
  near.ctx ||= new AudioContext(); if (near.ctx.state !== "running") await Promise.race([near.ctx.resume(), new Promise((r) => setTimeout(r, 900))]);
  return near.ctx.state === "running";
};
V.ready = async () => (!EDGE.includes(saved.name) && await near.look(true)) || edge();
// The voices read every letter the Azerbaijani way, so foreign words are given to them by their sound (app/oxunus.txt).
const SOUNDS = window.aetherSayings || {}, small = (s) => s.replace(/[A-Z]/g, (c) => c.toLowerCase());
const ENDING = /^(l[aə]r)?([ıiuü]m([ıiuü]z)?|[ıiuü]n([ıiuü]z)?|s?[ıiuü])?(n?[ıiuü]n|n[ıiuü]|y[ıiuü]|n?d[aə]n?|[nytd]?[aə]|(y?l|ç)[aə]|d[aə]k[ıi]|l[ıiuü]q?|ç[ıiuü])?(d[ıiuü]r)?$/;
const known = (word) => Object.hasOwn(SOUNDS, word) ? SOUNDS[word] : Object.hasOwn(SOUNDS, small(word)) ? SOUNDS[small(word)] : "";
const sound = (word) => {
  if (known(word)) return shown(word, known(word));
  for (let n = word.length - 1; n > 1; n--) {
    const cut = /[-'’]/.test(word[n]) ? 1 : 0, stem = known(word.slice(0, n)), end = small(word.slice(n + cut));
    if (stem && end && (cut ? /^\p{L}+$/u : ENDING).test(end) && (cut || n > 2)) return stem[0] === "[" ? mark(word, stem + (/^[aeəıioöuü]/.test(end) ? "" : " ") + end) : stem + end;
  }
  return word.includes("-") ? word.split("-").map((w) => shown(w, known(w)) || w).join("-") : word;
};
// `⟨bugları=[B AH1 G] ları⟩`, `⟨спасибо=ru⟩`: what is written, then how it is said, by its English phonemes or in its own language. Only the voices of
// this computer can use it; the lips, Edge and ElevenLabs get the word itself.
const mark = (word, how) => `⟨${word}=${how}⟩`, shown = (word, how) => how[0] === "[" ? mark(word, how) : how;
const seen = (text) => text.replace(/⟨([^⟨⟩=]*)=[^⟨⟩]*⟩/g, "$1"), told = (text) => text.replace(/⟨([^⟨⟩=]*)=([^⟨⟩]*)⟩/g, (all, word, how) => how[0] === "[" ? how : `⟨${how}:${word}⟩`);
const apart = (text, work) => text.split(/(⟨[^⟨⟩]*⟩)/).map((part) => part[0] === "⟨" ? part : work(part)).join("");
// The voice of this computer says a hyphen aloud («tire»): a suffix is joined to its word, other parts are said apart.
// Beside a digit it stays, app/numerals.py needs it there (14:30-da, 10-15).
const unhyphen = (text) => text
  .replace(/(?<=\p{L})-(\p{Ll}+)(?![\p{L}\p{N}-])/gu, (all, end) => ENDING.test(end) ? end : all)
  .replace(/(?<=\p{L})-(?=\p{L})/gu, " ")
  .replace(/(?<=[^\s\d])\s+[-–—]\s+(?=[^\s\d])/gu, ", ").replace(/(?<=\p{L})[–—](?=\p{L})/gu, ", ");
V.sound = (text, lang = V.lang) => lang !== "az" ? text : apart(apart(text, (t) => t.replace(/[\u2010\u2011]/g, "-").replace(/[\p{L}\p{N}]+(?:[-'’][\p{L}\p{N}]+)*/gu, sound)), unhyphen);
V.given = told; // what the voice of this computer is asked to say
let buffer = "", mood = "", tongue = "", waiting = [];
const feels = () => V.feels.includes(near.name.split(" ")[0]);
const utter = (text, mood = "", lang = tongue || V.lang) => {
  const said = V.sound(text.replace(/[*_`#|<>~]+/g, " ").replace(/https?:\/\/\S+/g, "keçid").replace(/\p{Extended_Pictographic}/gu, "").replace(/\s+/g, " ").trim(), lang), lips = seen(said);
  if (!/[\p{L}\p{N}]/u.test(said)) return;
  const local = !!near.name; if (!local && !voice(lang) && !far.up) return;
  const u = {}; waiting.push(u); // with a feeling only in Azerbaijani: the voice of ElevenLabs was made from an Azerbaijani sample V.speaking = true; let words = false;
  const over = () => { if (!waiting.includes(u)) return; waiting = waiting.filter((x) => x !== u); if (!waiting.length) { V.speaking = false; H.say(""); quiet = performance.now(); V.change(); } };
  u.onstart = (e) => {
    if (e?.seconds) { words = true; H.say(lips, Math.max(20, (e.seconds - 0.25) * 1000 / lips.length)); } // the length of the sound is known
    else setTimeout(() => { if (!words && waiting[0] === u) H.say(lips, 66); }, u.real ? 350 : 900);
    V.change();
  };
  u.onboundary = (e) => { if (e.name && e.name !== "word") return; words = true; const word = lips.slice(e.charIndex).match(/^[^\s]+/); if (word) H.say(word[0], 58); };
  u.onend = over; u.onerror = (e) => { if (!["interrupted", "canceled"].includes(e.error)) V.problem("speak"); over(); };
  if (local) near.speak(u, said, feels() && lang === "az" ? mood : "", lang); else byEdge(u, lips, lang);
};
// Text arrives in pieces; every finished sentence is said at once.
const cut = () => {
  let m;
  if (mood && feels()) { // what has a feeling is said in one breath, unless it is long
    while (buffer.length > 380) { const ends = [...buffer.slice(0, 380).matchAll(/[.!?…](?=\s)/g)], n = ends.length ? ends.at(-1).index + 1 : 380; utter(buffer.slice(0, n), mood); buffer = buffer.slice(n); }
    return;
  }
  while ((m = /^[\s\S]*?(?:[.!?…](?=\s)|\n)/.exec(buffer))) { buffer = buffer.slice(m[0].length); utter(m[0]); }
};
// `⟦qorxu⟧ … ⟦/⟧` says with what feeling the words between are said (app/chat.py).
// `lang`: only when it is not the language of the conversation, as the program's own Azerbaijani words.
V.speak = (piece, lang = "") => {
  tongue = lang;   buffer += piece; let m;
  while ((m = /⟦([^⟦⟧]*)⟧/.exec(buffer))) { const rest = buffer.slice(m.index + m[0].length); buffer = buffer.slice(0, m.index); cut(); utter(buffer, mood); buffer = rest; mood = m[1] === "/" ? "" : m[1]; }
  cut();
};
V.flush = () => { utter(buffer, mood); buffer = mood = tongue = ""; };
V.hush = () => { buffer = mood = tongue = ""; waiting = []; V.speaking = false; synth?.cancel(); far.cancel(); near.cancel(); H.say(""); };
addEventListener("pagehide", () => { synth?.cancel(); if (far.live.size) fetch("/api/speaker", { method: "POST", keepalive: true, headers: { "Content-Type": "application/json" }, body: '{"hush":true}' }).catch(() => {}); });

/* ---------- listening ---------- */
const BLOCK = 1024, SEC = RATE / BLOCK; // blocks in a second
let ctx = null, stream = null, node = null, quiet = 0, floor = 0, last = 0;
const pre = [], heard = []; let take = null, loud = 0, still = 0;
// The room's own sound: speech has gaps, so the quiet fifth of the last seconds is the room and not the voice.
const room = (rms) => { heard.push(rms); if (heard.length > SEC * 5) heard.shift(); return Math.max(0.0006, [...heard].sort((a, b) => a - b)[Math.floor(heard.length * 0.2)]); };
const wav = (blocks) => {
  const n = blocks.length * BLOCK, out = new DataView(new ArrayBuffer(44 + n * 2)), text = (at, s) => [...s].forEach((c, i) => out.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); out.setUint32(4, 36 + n * 2, true); text(8, "WAVEfmt "); out.setUint32(16, 16, true); out.setUint16(20, 1, true); out.setUint16(22, 1, true);
  out.setUint32(24, RATE, true); out.setUint32(28, RATE * 2, true); out.setUint16(32, 2, true); out.setUint16(34, 16, true); text(36, "data"); out.setUint32(40, n * 2, true);
  let at = 44; for (const b of blocks) for (const x of b) { out.setInt16(at, Math.max(-1, Math.min(1, x)) * 32767, true); at += 2; }
  return out.buffer;
};
const drop = () => { pre.length = 0; take = null; loud = still = 0; };
// While AETHER thinks or speaks the microphone is not listened to, so it does not hear itself.
const block = (data) => {
  if (!V.listening) return;
  const now = performance.now();
  if (V.hearing || V.speaking || V.held() || now - quiet < 350) { drop(); last = now; V.level = 0; return; }
  let sum = 0; for (const x of data) sum += x * x; const rms = Math.sqrt(sum / data.length); floor = room(rms); V.level = Math.min(1, rms * 9);
  if (!take) {
    // A quiet voice must not be lost. What starts by mistake costs nothing: the recogniser finds no speech in it.
    pre.push(data); if (pre.length > Math.round(SEC * 0.7)) pre.shift();
    loud = rms > Math.max(0.0018, floor * 2.4) ? loud + 1 : Math.max(0, loud - 0.5);
    if (loud >= 3) { take = pre.splice(0); still = 0; V.change(); }
    else if (now - last > 60000) V.listen(false, "Bir dəqiqə səs gəlmədi, mikrofonu söndürdüm.");
    return;
  }
  take.push(data); still = rms < Math.max(0.0014, floor * 1.7) ? still + 1 : 0;
  if (still > SEC || take.length > SEC * 30) { const all = take, spoken = all.length - still; drop(); last = now; if (spoken > SEC * 0.8) send(all); else V.change(); }
};
const send = async (blocks) => {
  V.hearing = true; V.change(); let text = "", bad = "";
  try {
    const r = await fetch("/api/hear", { method: "POST", headers: { "Content-Type": "audio/wav" }, body: wav(blocks) }), got = await r.json();
    if (r.ok) text = got.text; else bad = got.message || "Səs tanınmadı.";
  } catch { bad = "Server cavab vermədi."; }
  V.hearing = false; last = performance.now(); V.change();
  if (bad) V.listen(false, bad); else if (text && V.listening) V.heard(text);
};
V.block = block;
V.listen = async (on, why = "") => {
  if (!on) {
    const was = V.listening; V.listening = false; V.level = 0; drop();
    node?.disconnect(); node = null; stream?.getTracks().forEach((t) => t.stop()); stream = null; ctx?.close().catch(() => {}); ctx = null;
    if (was || why) V.change(why); return false;
  }
  if (V.listening) return true;
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { channelCount: 1, echoCancellation: true, noiseSuppression: true, autoGainControl: true } });
    ctx = new AudioContext({ sampleRate: RATE }); await ctx.resume();
    node = ctx.createScriptProcessor(BLOCK, 1, 1); node.onaudioprocess = (e) => block(new Float32Array(e.inputBuffer.getChannelData(0)));
    ctx.createMediaStreamSource(stream).connect(node); node.connect(ctx.destination); // it runs only when connected; its output stays silent
  } catch (e) {
    V.listen(false, e.name === "NotAllowedError" ? window.chrome?.webview ? "Mikrofona icazə yoxdur. Windows-da Parametrlər, Məxfilik, Mikrofon bölməsində masaüstü proqramlara icazə verin." : "Mikrofona icazə verilməyib. Ünvan sətrindəki və ya pəncərənin başlığındakı mikrofon işarəsindən icazə verin." : e.name === "NotFoundError" ? "Mikrofon tapılmadı." : "Mikrofon açılmadı."); return false;
  }
  V.listening = true; last = performance.now(); heard.length = 0; drop();
  stream.getTracks().forEach((t) => (t.onended = () => V.listen(false, "Mikrofon ayrıldı.")));
  V.change(); return true;
};
}
