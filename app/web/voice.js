// The voice of AETHER. Speaking: the browser's Azerbaijani voices (only Edge has them). Listening: the microphone,
// cut into utterances here and turned into text by the server on this same computer.
{
const H = window.aetherHead || { say() {}, more() {} };
const STORE = "aether-voice", RATE = 16000, synth = window.speechSynthesis;
let saved = { on: false, name: "Babək" };
try { saved = { ...saved, ...JSON.parse(localStorage.getItem(STORE)) }; } catch { /* starts with the defaults */ }
const save = () => { try { localStorage.setItem(STORE, JSON.stringify(saved)); } catch { /* only for this window then */ } };
const V = window.aetherVoice = {
  get on() { return saved.on; }, set on(v) { saved.on = !!v; save(); if (!v) V.hush(); V.change(); },
  get name() { return saved.name; }, set name(v) { saved.name = v; save(); },
  get told() { return !!saved.told; }, set told(v) { saved.told = v; save(); },
  listening: false, hearing: false, speaking: false, level: 0,
  change() {}, heard() {}, problem() {}, held: () => false, // the chat puts its own here
};

/* ---------- speaking ---------- */
const voices = () => (synth ? synth.getVoices().filter((v) => /^az/i.test(v.lang)) : []);
const plain = (s) => s.toLowerCase().replace(/ə/g, "e");
const voice = () => { const all = voices(); return all.find((v) => plain(v.name).includes(plain(saved.name))) || all[0]; };
// The list of voices comes a moment after the page.
V.ready = () => new Promise((done) => { if (!synth) return done(false); let n = 0; const look = () => { if (voices().length) done(true); else if (++n > 15) done(false); else setTimeout(look, 120); }; look(); });
let buffer = "", waiting = [];
const utter = (text) => {
  const said = text.replace(/[*_`#|<>~]+/g, " ").replace(/https?:\/\/\S+/g, "keçid").replace(/\p{Extended_Pictographic}/gu, "").replace(/\s+/g, " ").trim();
  if (!/[\p{L}\p{N}]/u.test(said)) return;
  const v = voice(); if (!v) return;
  const u = new SpeechSynthesisUtterance(said); u.voice = v; u.lang = v.lang; u.rate = 1.05;
  waiting.push(u); V.speaking = true; let words = false; // kept in a list: the browser forgets utterances nobody holds
  const over = () => { if (!waiting.includes(u)) return; waiting = waiting.filter((x) => x !== u); if (!waiting.length) { V.speaking = false; H.say(""); quiet = performance.now(); V.change(); } };
  u.onstart = () => { setTimeout(() => { if (!words && waiting[0] === u) H.say(said, 66); }, 350); V.change(); };
  u.onboundary = (e) => { if (e.name && e.name !== "word") return; words = true; const word = said.slice(e.charIndex).match(/^[^\s]+/); if (word) H.say(word[0], 58); };
  u.onend = over; u.onerror = (e) => { if (!["interrupted", "canceled"].includes(e.error)) V.problem("speak"); over(); };
  synth.speak(u);
};
// Text arrives in pieces; every finished sentence is said at once.
V.speak = (piece) => {
  buffer += piece; let m;
  while ((m = /^[\s\S]*?(?:[.!?…](?=\s)|\n)/.exec(buffer))) { buffer = buffer.slice(m[0].length); utter(m[0]); }
};
V.flush = () => { utter(buffer); buffer = ""; };
V.hush = () => { buffer = ""; waiting = []; V.speaking = false; synth?.cancel(); H.say(""); };
addEventListener("pagehide", () => synth?.cancel());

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
    V.listen(false, e.name === "NotAllowedError" ? "Mikrofona icazə verilməyib. Ünvan sətrindəki və ya pəncərənin başlığındakı mikrofon işarəsindən icazə verin." : e.name === "NotFoundError" ? "Mikrofon tapılmadı." : "Mikrofon açılmadı."); return false;
  }
  V.listening = true; last = performance.now(); heard.length = 0; drop();
  stream.getTracks().forEach((t) => (t.onended = () => V.listen(false, "Mikrofon ayrıldı.")));
  V.change(); return true;
};
}
