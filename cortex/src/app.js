{
const $ = (s) => document.querySelector(s);
const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };
const D = JSON.parse($("#data").textContent);
const F = D.files, G = D.groups, L = D.links, N = F.length;
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
const TAU = Math.PI * 2, clamp = (v, a, b) => Math.min(b, Math.max(a, v));

let seed = 20261225;
const rnd = () => { seed = (seed + 0x6d2b79f5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
const gauss = () => Math.sqrt(-2 * Math.log(1 - rnd())) * Math.cos(TAU * rnd());

/* ---------- graph ---------- */
const out = F.map(() => []), inc = F.map(() => []);
L.forEach((l, i) => { out[l[0]].push(i); inc[l[1]].push(i); });
const deg = F.map((_, i) => out[i].length + inc[i].length);
const members = G.map(() => []);
F.forEach((f, i) => members[f.g].push(i));
const nameOf = (i) => F[i].p.split("/").pop();
// Repeated names (index.html, fonts.css) also carry the folder that tells them apart.
const label = (() => {
  const same = {}; F.forEach((_, i) => (same[nameOf(i)] ||= []).push(i));
  const dirs = (i) => F[i].p.split("/").slice(0, -1), text = [];
  Object.entries(same).forEach(([name, ids]) => {
    if (ids.length === 1) { text[ids[0]] = name; return; }
    const n = {}; ids.forEach((i) => new Set(dirs(i)).forEach((d) => (n[d] = (n[d] || 0) + 1)));
    ids.forEach((i) => { const d = dirs(i).reduceRight((best, x) => (best === null || n[x] < n[best] ? x : best), null); text[i] = d ? `${name} (${d})` : name; });
  });
  return (i) => text[i];
})();
const fold = (s) => s.toLowerCase().replace(/ə/g, "e").replace(/[ıİ]/g, "i").replace(/i̇/g, "i").replace(/ş/g, "s").replace(/ç/g, "c").replace(/ğ/g, "g").replace(/ö/g, "o").replace(/ü/g, "u");
const hay = F.map((f) => fold(f.p + " " + (f.h || "")));
const DAY = 86400, dayOf = (t) => { const d = new Date(t * 1000); d.setHours(0, 0, 0, 0); return Math.round(d.getTime() / 1000 / DAY); };
const days = F.map((f) => dayOf(f.t)), d0 = Math.min(...days), d1 = Math.max(...days);
const perDay = {}; days.forEach((d) => (perDay[d] = (perDay[d] || 0) + 1));
const MON = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avqust", "sentyabr", "oktyabr", "noyabr", "dekabr"];
// The time axis: empty weeks and years shrink, busy days get room. axis(day) gives 0..1, dayAt() goes back.
const knots = Object.keys(perDay).map(Number).sort((a, b) => a - b), ticks = [0];
for (let i = 1; i < knots.length; i++) ticks.push(ticks[i - 1] + 1 + 0.45 * Math.log2(knots[i] - knots[i - 1]) + 0.16 * (Math.sqrt(perDay[knots[i]]) + Math.sqrt(perDay[knots[i - 1]])));
const warp = (v, xs, ys) => { if (v <= xs[0]) return ys[0]; let a = 0, b = xs.length - 1; if (v >= xs[b]) return ys[b]; while (b - a > 1) { const m = (a + b) >> 1; if (xs[m] <= v) a = m; else b = m; } return ys[a] + (ys[b] - ys[a]) * (v - xs[a]) / (xs[b] - xs[a]); };
const long = ticks[ticks.length - 1] || 1, axis = (d) => warp(d, knots, ticks) / long, dayAt = (u) => warp(u * long, ticks, knots);
const yearNow = new Date(d1 * DAY * 1000 + 43200000).getFullYear();
const dayText = (d) => { const x = new Date(d * DAY * 1000 + 43200000), y = x.getFullYear(); return x.getDate() + " " + MON[x.getMonth()] + (y === yearNow ? "" : " " + y); };
const stamp = (t) => { const x = new Date(t * 1000); return x.getDate() + " " + MON[x.getMonth()] + " " + x.getFullYear(); };
const size = (b) => b < 1024 ? b + " B" : b < 1048576 ? Math.round(b / 1024) + " KB" : b < 1073741824 ? (b / 1048576).toFixed(1).replace(".", ",") + " MB" : (b / 1073741824).toFixed(1).replace(".", ",") + " GB";

/* ---------- three layouts: galaxy, brain, time ---------- */
const V = T.Vector3, col = G.map((g) => new T.Color(g.color));
const A = [0, 1, 2].map(() => new Float32Array(N * 3));   // star positions per layout
const dustN = innerWidth < 900 ? 15000 : 38000;
const B = [0, 1, 2].map(() => new Float32Array(dustN * 3));
const dustG = new Float32Array(dustN), dustT = new Float32Array(dustN);

// galaxy
const START = { memory: [0, 0, 6], site: [-46, 10, 8], ctf: [-14, 36, -10], cpulse: [-34, -30, 8], discord: [14, 24, 18], mail: [6, -24, 22], hyper: [60, -10, 0], media: [40, 32, -24], edu: [28, -46, -10], cert: [-84, -14, -18], jet: [-64, -50, -10], burp: [6, 56, 0], cv: [-6, -46, -14], sponsor: [-22, 18, 32], pitch: [-60, 40, -10] };
const rad = members.map((m) => 6 + 0.98 * Math.sqrt(m.length));
const ctr = G.map((g) => new V(...(START[g.id] || [gauss() * 40, gauss() * 30, gauss() * 15])));
for (let k = 0; k < 260; k++) for (let i = 0; i < G.length; i++) {
  for (let j = i + 1; j < G.length; j++) {
    const d = ctr[i].clone().sub(ctr[j]), want = (rad[i] + rad[j]) * 0.9 + 4, len = d.length() || 1;
    if (len < want) { d.multiplyScalar((want - len) / len * 0.25); d.z *= 0.5; ctr[i].add(d); ctr[j].sub(d); }
  }
  ctr[i].x *= 0.9985; ctr[i].y *= 0.997; ctr[i].z *= 0.985;
}
const edge = (k, s) => s * Math.max(...ctr.map((c, g) => s * c[k] + rad[g])), mid = new V(...["x", "y", "z"].map((k) => (edge(k, 1) + edge(k, -1)) / 2)); ctr.forEach((c) => c.sub(mid));
const tilt = G.map((_, i) => new T.Quaternion().setFromUnitVectors(new V(0, 0, 1), new V(Math.sin(i * 2.4) * 0.62, 0.5 + Math.cos(i * 1.7) * 0.42, 1).normalize()));
const spiral = (g, arm, arms, t, wide) => {
  const r = rad[g] * (0.05 + 0.95 * t), a = arm / arms * TAU + t * 4.1 + gauss() * wide * (0.25 + 0.5 * (1 - t));
  return new V(Math.cos(a) * r, Math.sin(a) * r, gauss() * rad[g] * 0.075 * (1.25 - t)).applyQuaternion(tilt[g]).add(ctr[g]);
};
const armCount = members.map((m) => (m.length < 20 ? 2 : m.length < 200 ? 3 : 4));
members.forEach((m, g) => {
  const folders = {}; m.forEach((i) => { const k = F[i].p.split("/").slice(0, -1).slice(0, g === 6 ? 3 : 3).join("/"); (folders[k] ||= []).push(i); });
  const arms = Array.from({ length: armCount[g] }, () => []);
  Object.values(folders).sort((a, b) => b.length - a.length).forEach((f) => arms.reduce((a, b) => (b.length < a.length ? b : a)).push(...f));
  arms.forEach((list, a) => list.sort((x, y) => deg[y] - deg[x]).forEach((i, k) => {
    const p = spiral(g, a, arms.length, Math.pow((k + 0.6) / (list.length + 0.4), 0.62), 0.42); p.toArray(A[0], i * 3);
  }));
});

// brain: side view along X, two hemispheres in Z, folds carved out of the surface
const folds = (x, y, z) => Math.sin(x * 0.30 + 2.2 * Math.sin(y * 0.19 + z * 0.12)) * Math.sin(y * 0.33 + 2.0 * Math.sin(z * 0.21 + x * 0.15)) + 0.45 * Math.sin(z * 0.38 + 1.8 * Math.sin(x * 0.24 + y * 0.1));
const dir = () => { const z = rnd() * 2 - 1, a = rnd() * TAU, r = Math.sqrt(1 - z * z); return [r * Math.cos(a), z, r * Math.sin(a)]; };
const brainPoint = (star) => {
  for (;;) {
    const part = rnd();
    if (part < 0.05) { const t = rnd(), a = rnd() * TAU, r = (5.2 - 2.4 * t) * Math.sqrt(rnd()); return [-9 - 7 * t + Math.cos(a) * r, -15 - 27 * t, Math.sin(a) * r]; }
    if (part < 0.16) { const [x, y, z] = dir(), p = [-27 + x * 14, -20 + y * 9.5, z * 18]; if (Math.abs(Math.sin(p[1] * 1.75)) < 0.42) continue; return p; }
    const temporal = part < 0.31; let [x, y, z] = dir(), p;
    if (temporal) { const s = rnd() < 0.5 ? -1 : 1; p = [11 + x * 23, -11 + y * 9.5 - x * 2.5, s * 17 + z * 9.5]; }
    else { if (y < -0.35) y = -0.35 - (y + 0.35) * -0.35; p = [x * 44, 6 + y * 29 - (x > 0.55 ? (x - 0.55) * 9 : 0), z * 28]; p[2] += Math.sign(p[2] || 1) * 1.7; if (y > 0 && Math.abs(z) < 0.13) p[1] -= (0.13 - Math.abs(z)) * 62; }
    const f = Math.abs(folds(...p));
    if (rnd() > clamp((f - 0.13) / 0.2, 0.012, 1)) continue;
    const s = star ? 0.86 + rnd() * 0.14 : rnd() < 0.84 ? 0.965 + 0.055 * clamp(f * 1.6, 0, 1) : 0.45 + rnd() * 0.5;
    return [p[0] * s, 6 + (p[1] - 6) * s, p[2] * s];
  }
};
const ZONE = { hyper: [28, 6], media: [6, 26], edu: [16, -14], jet: [-24, 20], site: [-6, 4], cpulse: [-40, 2], ctf: [-28, -21], discord: [40, 14], mail: [-13, -32], cv: [-12, 32], sponsor: [38, -8], pitch: [-38, 18], memory: [2, 6] };
const pool = Array.from({ length: 5200 }, () => brainPoint(true)), pull = G.map(() => 0);
const zone = G.map((g) => ZONE[g.id]); // a folder without a fixed place takes the spot farthest from the others
zone.forEach((z, i) => { if (z) return; const taken = zone.filter(Boolean), room = (p) => Math.min(...taken.map((q) => Math.hypot(p[0] - q[0], p[1] - q[1]))); zone[i] = pool.reduce((a, b) => (room(b) > room(a) ? b : a)).slice(0, 2); });
const near = (p) => { let best = 0, bd = 1e9; for (let g = 1; g < G.length; g++) { const dx = p[0] - zone[g][0], dy = p[1] - zone[g][1], d = dx * dx + dy * dy * 1.25 - pull[g]; if (d < bd) { bd = d; best = g; } } return best; };
{ // balance the regions so each one matches its share (small projects get a visible minimum)
  const share = members.map((m, g) => (g ? Math.max(0.028, Math.pow(m.length / N, 0.72)) : 0)), tot = share.reduce((a, b) => a + b);
  for (let k = 0; k < 70; k++) { const c = G.map(() => 0); for (let i = 0; i < 1500; i++) c[near(pool[i])]++; for (let g = 1; g < G.length; g++) pull[g] += (share[g] / tot - c[g] / 1500) * 1500 * (1 - k / 90); }
}
const queue = G.map(() => []); pool.forEach((p) => queue[near(p)].push(p));
members.forEach((m, g) => m.forEach((i) => {
  let p;
  if (g === 0) { const [x, y, z] = dir(), r = 4 + rnd() * 9; p = [2 + x * r * 1.5, 5 + y * r, z * r]; }
  else p = queue[g].pop() || (() => { for (let k = 0; k < 400; k++) { const q = brainPoint(true); if (near(q) === g) return q; } return [zone[g][0] + gauss() * 4, zone[g][1] + gauss() * 4, gauss() * 12]; })();
  A[1].set([p[0] * 1.32, p[1] * 1.32 + 3, p[2] * 1.32], i * 3);
}));

// time: every day is a knot of files on a helix
const helix = (d) => { const u = axis(d), a = u * TAU * 1.9 - 0.6; return [(u - 0.5) * 172, Math.sin(a) * 27, Math.cos(a) * 27]; };
const blob = (d) => 1 + 0.62 * Math.sqrt(perDay[d] || 0);
F.forEach((f, i) => { const h = helix(days[i]), [x, y, z] = dir(), r = blob(days[i]) * Math.cbrt(rnd()); A[2].set([h[0] + x * r, h[1] + y * r, h[2] + z * r], i * 3); });

for (let i = 0, g = 0; i < dustN; i++) {
  const s = Math.floor(rnd() * N); g = rnd() < 0.8 ? F[s].g : Math.floor(rnd() * G.length);
  const m = members[g], n = m[Math.floor(rnd() * m.length)];
  spiral(g, Math.floor(rnd() * armCount[g]), armCount[g], Math.pow(rnd(), 0.72) * 1.16, 0.62).toArray(B[0], i * 3);
  const p = brainPoint(false), bg = near(p);
  B[1].set([p[0] * 1.32, p[1] * 1.32 + 3, p[2] * 1.32], i * 3);
  // The brain region decides the colour there, so keep one group per speck: take the region's own galaxy.
  if (rnd() < 0.985) { g = bg; const mm = members[g]; spiral(g, Math.floor(rnd() * armCount[g]), armCount[g], Math.pow(rnd(), 0.72) * 1.16, 0.62).toArray(B[0], i * 3); dustT[i] = days[mm[Math.floor(rnd() * mm.length)]]; } else dustT[i] = days[n];
  dustG[i] = g;
  const d = rnd() < 0.3 ? dayAt(rnd()) : days[members[g][Math.floor(rnd() * members[g].length)]], h = helix(d), sp = rnd() < 0.3 ? 1.1 : blob(Math.round(d)) * 0.75;
  B[2].set([h[0] + gauss() * sp, h[1] + gauss() * sp, h[2] + gauss() * sp], i * 3);
}

/* ---------- scene ---------- */
const canvas = $("#sky");
// AETHER shows the brain inside its digital head. It stays unlit until it is woken, then the head steps back.
const CORE = !!D.core;
let awake = false, glowK = CORE ? 0.3 : 1;
let R;
try { R = new T.WebGLRenderer({ canvas, antialias: false, powerPreference: "high-performance" }); } catch { $("#fail").hidden = false; throw new Error("WebGL yoxdur"); }
R.setClearColor(new T.Color(0.0012 / 12.92, 0.002 / 12.92, 0.0024 / 12.92), 1);
const scene = new T.Scene(), cam = new T.PerspectiveCamera(42, 1, 1, 2400), world = new T.Group(); scene.add(world);
const ctl = new T.OrbitControls(cam, canvas);
Object.assign(ctl, { enableDamping: true, dampingFactor: 0.07, minDistance: 14, maxDistance: 620, rotateSpeed: 0.55, zoomSpeed: 0.9, autoRotateSpeed: 0.45, autoRotate: !calm });
const attr = (a, n) => new T.BufferAttribute(a, n);
const uni = { uW: { value: new V(CORE ? 0 : 1, CORE ? 1 : 0, 0) }, uPx: { value: 1 }, uT: { value: 0 }, uCut: { value: 1e9 }, uWarp: { value: 0 }, uG: { value: new Float32Array(G.length).fill(1) }, uDust: { value: 0.3 } };
const dustGeo = new T.BufferGeometry();
dustGeo.setAttribute("position", attr(B[0], 3)); dustGeo.setAttribute("b1", attr(B[1], 3)); dustGeo.setAttribute("b2", attr(B[2], 3));
dustGeo.setAttribute("g", attr(dustG, 1)); dustGeo.setAttribute("day", attr(dustT, 1));
{ const c = new Float32Array(dustN * 3), r = new Float32Array(dustN); for (let i = 0; i < dustN; i++) { const k = col[dustG[i]], w = rnd() * 0.12; c.set([k.r + (1 - k.r) * w, k.g + (1 - k.g) * w, k.b + (1 - k.b) * w], i * 3); r[i] = rnd(); } dustGeo.setAttribute("color", attr(c, 3)); dustGeo.setAttribute("r", attr(r, 1)); }
const glow = { transparent: true, depthWrite: false, depthTest: false, blending: T.AdditiveBlending };
const dust = new T.Points(dustGeo, new T.ShaderMaterial({ ...glow, uniforms: uni,
  vertexShader: `attribute vec3 b1,b2,color;attribute float g,day,r;uniform vec3 uW;uniform float uPx,uT,uCut,uWarp,uDust;uniform float uG[${G.length}];varying vec3 vC;varying float vA;
  void main(){vec3 p=position*uW.x+b1*uW.y+b2*uW.z;float a=uWarp*(r*2.4+.4);p.xz=mat2(cos(a),-sin(a),sin(a),cos(a))*p.xz;p*=1.+uWarp*(r-.35)*.7;
  vec4 m=modelViewMatrix*vec4(p,1.);gl_Position=projectionMatrix*m;gl_PointSize=clamp((.7+r*r*1.5)*uPx*330./-m.z,1.15*uPx,11.*uPx);
  float on=step(day,uCut+.001);vC=color;vA=on*uDust*(.45+.55*fract(r*7.3))*(.8+.2*sin(uT*(.5+r)+r*40.))*uG[int(g+.5)]*smoothstep(4.,26.,-m.z)*mix(1.,.06+1.1*smoothstep(-.35,.85,(m.z-(modelViewMatrix*vec4(0.,4.,0.,1.)).z)/38.),uW.y);}`,
  fragmentShader: `varying vec3 vC;varying float vA;void main(){float d=length(gl_PointCoord-.5)*2.;float a=smoothstep(1.,.1,d)*vA;if(a<.004)discard;gl_FragColor=vec4(vC*a,a);}` }));
dust.frustumCulled = false; world.add(dust);

const pos = new Float32Array(A[CORE ? 1 : 0]), starA = new Float32Array(N).fill(1), goalA = new Float32Array(N).fill(1), hot = new Float32Array(N), goalH = new Float32Array(N);
const base = F.map((f, i) => (/(kod|sənəd|konfiq)/.test(f.k) ? 2.5 : 1.75) + 1.05 * Math.log2(1 + deg[i]));
const starGeo = new T.BufferGeometry();
starGeo.setAttribute("position", attr(pos, 3)); starGeo.setAttribute("a", attr(starA, 1)); starGeo.setAttribute("h", attr(hot, 1));
starGeo.setAttribute("s", attr(new Float32Array(base), 1)); starGeo.setAttribute("day", attr(new Float32Array(days), 1));
{ const c = new Float32Array(N * 3); F.forEach((f, i) => col[f.g].toArray(c, i * 3)); starGeo.setAttribute("color", attr(c, 3)); }
const stars = new T.Points(starGeo, new T.ShaderMaterial({ ...glow, uniforms: uni,
  vertexShader: `attribute vec3 color;attribute float a,h,s,day;uniform float uPx,uT,uCut;varying vec3 vC;varying float vA,vH;
  void main(){vec4 m=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*m;float age=uCut-day;float born=uCut>9e8?0.:exp(-max(age,0.)*.9);
  gl_PointSize=clamp(s*(1.+h*.9+born*1.1)*uPx*540./-m.z,3.2*uPx,84.*uPx);vC=color;vH=clamp(h+born*.8,0.,1.);
  vA=step(day,uCut+.001)*a*(.86+.14*sin(uT*1.3+day*3.+s*17.));}`,
  fragmentShader: `varying vec3 vC;varying float vA,vH;void main(){float d=length(gl_PointCoord-.5)*2.;if(d>1.)discard;float core=smoothstep(.27,.05,d),halo=pow(1.-d,2.1);
  vec3 c=mix(vC,vec3(1.),core*.68);float a=(core*.9+halo*(.62+vH*.5))*vA;gl_FragColor=vec4(c*a,a);}` }));
stars.frustumCulled = false; world.add(stars);

const linePos = new Float32Array(L.length * 6), lineCol = new Float32Array(L.length * 6), lineA = new Float32Array(L.length), goalL = new Float32Array(L.length);
const lineGeo = new T.BufferGeometry(); lineGeo.setAttribute("position", attr(linePos, 3)); lineGeo.setAttribute("color", attr(lineCol, 3));
const lines = new T.LineSegments(lineGeo, new T.ShaderMaterial({ ...glow, vertexShader: `attribute vec3 color;varying vec3 vC;void main(){vC=color;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`, fragmentShader: `varying vec3 vC;void main(){gl_FragColor=vec4(vC,1.);}` }));
lines.frustumCulled = false; world.add(lines);

// far background
{ const n = 1300, p = new Float32Array(n * 3), c = new Float32Array(n).fill(0); for (let i = 0; i < n; i++) { const [x, y, z] = dir(), r = 700 + rnd() * 500; p.set([x * r, y * r, z * r], i * 3); c[i] = rnd(); }
  const g = new T.BufferGeometry(); g.setAttribute("position", attr(p, 3)); g.setAttribute("r", attr(c, 1));
  const b = new T.Points(g, new T.ShaderMaterial({ ...glow, uniforms: uni, vertexShader: `attribute float r;uniform float uPx;varying float v;void main(){v=.12+r*r*.5;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);gl_PointSize=(1.+r*1.1)*uPx;}`, fragmentShader: `varying float v;void main(){float d=length(gl_PointCoord-.5)*2.;gl_FragColor=vec4(vec3(.72,.92,.86)*v*smoothstep(1.,.2,d),1.);}` })); b.frustumCulled = false; scene.add(b); }

// light travelling along links
const PN = calm ? 0 : 110, pulsePos = new Float32Array(Math.max(1, PN) * 3), pulseCol = new Float32Array(Math.max(1, PN) * 3), pulses = Array.from({ length: PN }, () => ({ l: -1, t: 1, v: 1 }));
const pulseGeo = new T.BufferGeometry(); pulseGeo.setAttribute("position", attr(pulsePos, 3)); pulseGeo.setAttribute("color", attr(pulseCol, 3));
const pulsePts = new T.Points(pulseGeo, new T.ShaderMaterial({ ...glow, uniforms: uni, vertexShader: `attribute vec3 color;uniform float uPx;varying vec3 vC;void main(){vC=color;vec4 m=modelViewMatrix*vec4(position,1.);gl_Position=projectionMatrix*m;gl_PointSize=clamp(uPx*420./-m.z,2.5*uPx,11.*uPx);}`, fragmentShader: `varying vec3 vC;void main(){float d=length(gl_PointCoord-.5)*2.;gl_FragColor=vec4(vC*pow(max(0.,1.-d),1.6),1.);}` }));
pulsePts.frustumCulled = false; world.add(pulsePts);

const comp = new T.EffectComposer(R); comp.addPass(new T.RenderPass(scene, cam));
const bloom = new T.UnrealBloomPass(new T.Vector2(256, 256), 0.62, 0.62, 0.12); comp.addPass(bloom); comp.addPass(new T.OutputPass());

/* ---------- state ---------- */
let shape = CORE ? 1 : 0, W = [0, 1, 2].map((k) => +(k === shape)), from = [...W], morph = 1, sel = -1, grp = -1, hits = null, over = -1, cut = null, playing = false, fly = null, dirty = 1, last = performance.now(), idleAt = 0, small = false;
const NAMES = ["Qalaktika", "Beyin", "Zaman"];
const at = (i, a = pos) => new V(a[i * 3], a[i * 3 + 1], a[i * 3 + 2]);
const shown = (i) => cut === null || days[i] <= cut;

const dozing = () => CORE && shape === 1 && !awake;
function goals() {
  if (sel >= 0 || grp >= 0 || hits || cut !== null) awake = true;
  const near = new Set();
  if (sel >= 0) { near.add(sel); out[sel].forEach((l) => near.add(L[l][1])); inc[sel].forEach((l) => near.add(L[l][0])); }
  for (let i = 0; i < N; i++) {
    let a = 1; if (hits) a = hits.has(i) ? 1.15 : 0.06; else if (sel >= 0) a = near.has(i) ? 1.1 : 0.1; else if (grp >= 0) a = F[i].g === grp ? 1.1 : 0.12;
    if (dozing()) a = 0.19;
    goalA[i] = a; goalH[i] = i === sel ? 1 : i === over ? 0.8 : (sel >= 0 && near.has(i)) || (hits && hits.has(i)) ? 0.28 : 0;
  }
  L.forEach((l, k) => {
    const [a, b, t] = l, cross = F[a].g !== F[b].g; let v = t === 3 ? 0.5 : cross ? 0.15 : t === 2 ? 0.13 : 0.085;
    if (hits) v = hits.has(a) && hits.has(b) ? 0.3 : 0.008;
    else if (sel >= 0) v = a === sel || b === sel ? (deg[sel] > 60 ? 0.34 : 0.62) : 0.008;
    else if (grp >= 0) v = F[a].g === grp && F[b].g === grp ? 0.2 : F[a].g === grp || F[b].g === grp ? 0.22 : 0.008;
    if (sel < 0) v *= clamp(4.2 / Math.sqrt(Math.max(deg[a], deg[b])), 0.2, 1);
    goalL[k] = dozing() ? v * 0.12 : v;
  });
  dirty = 1; live = L.map((_, k) => k).filter((k) => sel >= 0 || grp >= 0 || hits ? goalL[k] > 0.03 : L[k][2] === 3 || F[L[k][0]].g !== F[L[k][1]].g || k % 4 === 0);
}
let live = [];

function layout(dt) {
  if (morph < 1) {
    morph = calm ? 1 : Math.min(1, morph + dt / 2.1);
    const k = morph < 0.5 ? 4 * morph ** 3 : 1 - Math.pow(-2 * morph + 2, 3) / 2;
    for (let j = 0; j < 3; j++) W[j] = from[j] + ((j === shape ? 1 : 0) - from[j]) * k;
    uni.uWarp.value = Math.sin(Math.PI * k) * 0.55; uni.uW.value.set(...W); dirty = 1;
    for (let i = 0; i < N; i++) {
      const r = (i * 0.618034) % 1, a = uni.uWarp.value * (r * 2.4 + 0.4), s = 1 + uni.uWarp.value * (r - 0.35) * 0.7, q = i * 3;
      const x = A[0][q] * W[0] + A[1][q] * W[1] + A[2][q] * W[2], y = A[0][q + 1] * W[0] + A[1][q + 1] * W[1] + A[2][q + 1] * W[2], z = A[0][q + 2] * W[0] + A[1][q + 2] * W[1] + A[2][q + 2] * W[2];
      pos[q] = (Math.cos(a) * x + Math.sin(a) * z) * s; pos[q + 1] = y * s; pos[q + 2] = (-Math.sin(a) * x + Math.cos(a) * z) * s;
    }
    starGeo.attributes.position.needsUpdate = true;
  }
  if (!dirty) return;
  let moving = morph < 1; const e = calm ? 1 : 1 - Math.exp(-dt * 7);
  for (let i = 0; i < N; i++) { const a = goalA[i] - starA[i], h = goalH[i] - hot[i]; if (Math.abs(a) + Math.abs(h) > 0.004) moving = true; starA[i] += a * e; hot[i] += h * e; }
  for (let g = 0; g < G.length; g++) { const want = hits ? 0.12 : sel >= 0 ? (F[sel].g === g ? 0.5 : 0.14) : grp >= 0 ? (g === grp ? 1.15 : 0.13) : 1, d = want - uni.uG.value[g]; if (Math.abs(d) > 0.004) moving = true; uni.uG.value[g] += d * e; }
  L.forEach((l, k) => {
    const d = goalL[k] - lineA[k]; if (Math.abs(d) > 0.002) moving = true; lineA[k] += d * e;
    const a = l[0], b = l[1], v = shown(a) && shown(b) ? lineA[k] * (sel < 0 ? 1 - 0.5 * W[1] : 1) : 0, q = k * 6, ca = col[F[a].g], cb = col[F[b].g];
    for (let j = 0; j < 3; j++) { linePos[q + j] = pos[a * 3 + j]; linePos[q + 3 + j] = pos[b * 3 + j]; }
    lineCol[q] = ca.r * v; lineCol[q + 1] = ca.g * v; lineCol[q + 2] = ca.b * v; lineCol[q + 3] = cb.r * v; lineCol[q + 4] = cb.g * v; lineCol[q + 5] = cb.b * v;
  });
  for (const k of ["a", "h"]) starGeo.attributes[k].needsUpdate = true;
  lineGeo.attributes.position.needsUpdate = lineGeo.attributes.color.needsUpdate = true;
  dirty = moving ? 1 : 0;
}

/* ---------- camera ---------- */
const VIEW = [[0, 0.1, 1], [0.32, 0.16, 1], [0.12, 0.24, 1]], EXT = [[Math.max(...ctr.map((c, g) => Math.abs(c.x) + rad[g] * 1.14)), Math.max(...ctr.map((c, g) => Math.abs(c.y) + rad[g] * 1))], CORE ? [98, 92] : [69, 60], [112, 46]];
function insets() { const s = innerWidth < 900; if (!s && document.body.classList.contains("nexus")) return { l: 300, r: 300, t: 60, b: 90 }; if (!s && document.body.classList.contains("pulse")) return { l: 0, r: $("#pulse").offsetWidth + 28, t: 60, b: 90 }; return { l: s || document.body.classList.contains("clean") ? 0 : 278, r: tree && !s ? $("#files").offsetWidth + 28 : !s && document.body.classList.contains("side") ? $("#agents:not([hidden]), #fs:not([hidden])").offsetWidth + 28 : s || $("#info").hidden || document.body.classList.contains("clean") ? 0 : 358, t: s ? 96 : CORE ? 58 : 40, b: s ? (($("#info").hidden) ? (CORE ? 190 : 120) : innerHeight * 0.44) : CORE ? 125 : 60 }; }
let shift = [0, 0], shiftTo = [0, 0];
function frame(ext) { const i = insets(), w = Math.max(200, innerWidth - i.l - i.r), h = Math.max(200, innerHeight - i.t - i.b), k = Math.tan(cam.fov * Math.PI / 360); return Math.max(ext[1] / (k * h / innerHeight), ext[0] / (k * cam.aspect * w / innerWidth)); }
function go(target, dist, dirv, ms = 1300) {
  world.updateMatrixWorld(); const d = dirv ? new V(...dirv).normalize() : cam.position.clone().sub(ctl.target).normalize();
  fly = { t0: ctl.target.clone(), p0: cam.position.clone(), t1: target.clone(), p1: target.clone().add(d.multiplyScalar(dist)), s: performance.now(), ms: calm ? 1 : ms };
}
function place() { const i = insets(); shiftTo = [-(i.l - i.r) / 2, (i.b - i.t + (window.aetherLift || 0)) / 2]; document.documentElement.style.setProperty("--shift", (i.l - i.r) / 2 + "px"); }
function home(ms) { place(); go(new V(0, CORE && shape === 1 ? -6 : 0, 0), frame(EXT[shape]), VIEW[shape], ms); }
function centre(list, a) { const c = new V(); list.forEach((i) => c.add(at(i, a))); c.multiplyScalar(1 / list.length); let r = 0; list.forEach((i) => (r += at(i, a).distanceTo(c))); return [c, r / list.length]; }

function setShape(s) {
  if (s === shape && morph >= 1) return; from = [...W]; shape = s; morph = 0;
  document.querySelectorAll("#shapes button").forEach((b, i) => b.setAttribute("aria-pressed", i === s));
  goals();
  if (sel >= 0) focusStar(sel); else if (grp >= 0) focusGroup(grp); else home(2100);
  if (document.body.classList.contains("clean")) toast(NAMES[s]);
}
function focusStar(i) {
  place(); const c = at(i, A[shape]), far = [...out[i].map((l) => L[l][1]), ...inc[i].map((l) => L[l][0])].map((j) => at(j, A[shape]).distanceTo(c)).sort((a, b) => a - b);
  const reach = far.length ? far[Math.floor((far.length - 1) * 0.7)] : 0; go(c, clamp(frame([reach * 1.05 + 6, reach * 0.95 + 6]), 46, 190), null);
}
function focusGroup(g) { place(); const [c, r] = centre(members[g], A[shape]); go(c, frame([r * 1.9 + 7, r * 1.7 + 7]), shape === 0 ? new V(0, 0, 1).applyQuaternion(tilt[g]).add(new V(0, 0, 0.7)).toArray() : null); }

/* ---------- panels ---------- */
$("#sum").textContent = `${N} fayl, ${L.length} əlaqə`; $("#made").textContent = `Yenilənib: ${D.made}`;
const row = (c, text, note, fn, sub) => { const b = el("button", "row"); const d = el("span", "dot"); d.style.setProperty("--c", c); b.append(d, el("b", "", text), el("small", "", note ?? "")); if (sub) b.append(el("em", "", sub)); b.onclick = fn; return b; };
function drawList() {
  const box = $("#list"); box.replaceChildren(); box.classList.toggle("hits", !!hits);
  if (hits) {
    const all = [...hits].sort((a, b) => fold(nameOf(b)).includes(term) - fold(nameOf(a)).includes(term) || deg[b] - deg[a]);
    all.slice(0, 60).forEach((i, k) => { const b = row(G[F[i].g].color, nameOf(i), deg[i] || "", () => pick(i), F[i].p.split("/").slice(0, -1).join("/") || "kök qovluq"); if (k === hitAt) b.classList.add("at"); box.append(b); });
    if (!all.length) box.append(el("div", "none", "Belə fayl tapılmadı.")); else if (all.length > 60) box.append(el("div", "none", `Daha ${all.length - 60} fayl var, sözü dəqiqləşdirin.`));
    order = all; return;
  }
  G.map((g, i) => i).sort((a, b) => (b === 0) - (a === 0) || members[b].length - members[a].length).forEach((i) => { const b = row(G[i].color, G[i].name, members[i].length, () => (grp === i && sel < 0 ? clear() : openGroup(i))); b.classList.toggle("on", grp === i); b.title = G[i].about; box.append(b); });
}
let term = "", hitAt = 0, order = [];
$("#q").oninput = (e) => { term = fold(e.target.value.trim()); hitAt = 0; const w = term.split(/\s+/).filter(Boolean); hits = w.length ? new Set(hay.map((h, i) => (w.every((x) => h.includes(x)) ? i : -1)).filter((i) => i >= 0)) : null; sel = grp = -1; showInfo(); drawList(); goals(); };
$("#q").onkeydown = (e) => {
  if (e.key === "ArrowDown" || e.key === "ArrowUp") { e.preventDefault(); hitAt = clamp(hitAt + (e.key === "ArrowDown" ? 1 : -1), 0, Math.min(order.length, 60) - 1); drawList(); $("#list .at")?.scrollIntoView({ block: "nearest" }); }
  if (e.key === "Enter" && hits && order.length) { e.target.blur(); pick(order[hitAt]); }
};
function endSearch() { hits = null; term = ""; $("#q").value = ""; }

/* ---------- a folder's files ---------- */
// Every file of a folder as a tree: open what the browser can show, download one file, or a whole folder as ZIP.
const SVG = (d, w = 18) => `<svg width="${w}" height="${w}" viewBox="0 0 18 18" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">${d}</svg>`;
const DOWN = SVG('<path d="M9 2.5v8.2M5.6 7.6 9 11l3.4-3.4M3 14.8h12"/>'), CHEV = SVG('<path d="m6.5 4 5 5-5 5"/>', 14), LOCK = SVG('<rect x="4" y="8" width="10" height="7" rx="1.6"/><path d="M6.2 8V5.8a2.8 2.8 0 0 1 5.6 0V8"/>', 15);
const VIEW_EXT = /\.(png|jpe?g|webp|gif|svg|ico|mp4|webm|mp3|wav|m4a|ogg|pdf|html?|txt|json|css|m?js)$/i;
const LOCAL_EXT = /\.(jfif|avif|bmp|m4v|mov|mkv|ogv|aac|oga|opus|flac)$/i; // only AETHER's own player shows these
const enc = (p) => p.split("/").map(encodeURIComponent).join("/"), dirOf = (p) => p.split("/").slice(0, -1).join("/");
const TEXT_EXT = /\.(md|csv|log|jsonc|cjs|tsx?|jsx|py|ps1|bat|sh|ya?ml|toml|xml|ini|cfg|srt|vtt|sql|gitignore)$/i; // the Worker shows these as text
const ROOTNAME = D.rootName || "AETHER";
const openUrl = (p) => (D.open || (D.online ? "/o/" : "../")) + enc(p), getUrl = (what, p) => D.online ? `/${what}/${enc(p)}` : `${D.local}/${what}/${enc(p)}?k=${D.key}${what === "z" && tree ? [...chosen()].map((e) => "&e=" + encodeURIComponent(e)).join("") : ""}`;
const canOpen = (f) => !f.x && (VIEW_EXT.test(f.p) || (!!(D.online || D.open) && TEXT_EXT.test(f.p)) || (!!D.open && LOCAL_EXT.test(f.p))) && !(D.online && f.s > WHOLE && !MEDIA.test(f.p));
const WHOLE = 24 << 20, MEDIA = /\.(mp4|webm|mp3|wav|m4a|ogg)$/i; // online, bigger files come in parts: yukle.py
let tree = null; // the open folder: { dir, open: Set, q, at }
// The extension filter: a button and marks that can be chosen together. Both file lists use it and each keeps its choice per folder.
const extOf = (p) => { const name = p.split("/").pop(), k = name.lastIndexOf("."); return k > 0 && k < name.length - 1 ? name.slice(k + 1).toLowerCase() : ""; };
function extFilter(changed) {
  const b = el("button", "extb"), pane = el("div", "exts"); b.type = "button"; pane.hidden = true; pane.setAttribute("role", "group"); pane.setAttribute("aria-label", "Uzantıya görə filtr");
  let on = new Set();
  const flip = (open) => { pane.hidden = !open; b.setAttribute("aria-expanded", open); };
  const mark = (text, n, fn) => { const m = el("button", "", text); m.type = "button"; if (n != null) m.append(el("small", "", n)); m.onclick = fn; return m; };
  b.onclick = () => flip(pane.hidden); flip(false);
  return {
    b, pane, close: () => { const was = !pane.hidden && !b.hidden; if (was) { flip(false); b.focus(); } return was; }, shut: () => flip(false),
    set(paths, chosen) {
      on = chosen; const n = new Map([...on].map((e) => [e, 0])); paths.forEach((p) => { const e = extOf(p); n.set(e, (n.get(e) || 0) + 1); });
      b.hidden = n.size < 2 && !on.size; if (b.hidden) flip(false); b.classList.toggle("on", on.size > 0); b.textContent = on.size ? `Filtr: ${on.size}` : "Filtr"; b.title = on.size ? [...on].map((e) => e ? "." + e : "uzantısız").join(", ") : "Uzantıya görə filtr";
      const at = document.activeElement?.dataset?.ext, top = pane.scrollTop;
      pane.replaceChildren(...[...n].sort((x, y) => y[1] - x[1] || abc.compare(x[0], y[0])).map(([e, c]) => { const m = mark(e ? "." + e : "uzantısız", c, () => { const next = new Set(on); next.delete(e) || next.add(e); changed(next); }); m.dataset.ext = e; m.setAttribute("aria-pressed", on.has(e)); return m; }));
      if (on.size) { const m = mark("Təmizlə", null, () => { changed(new Set()); b.focus(); }); m.className = "wipe"; pane.prepend(m); }
      pane.scrollTop = top; if (at != null) [...pane.children].find((m) => m.dataset.ext === at)?.focus({ preventScroll: true });
    },
  };
}
const filters = new Map(), chosen = () => filters.get(tree.dir) || new Set(), passes = (p) => !chosen().size || chosen().has(extOf(p));
// Folders the map leaves out: in AETHER they are rows of the file list, read from the disk when one is opened.
let tops = []; const rest = new Map(); // path → its listing, or "wait", or an error text
const reach = async (path) => { const r = await fetch("/api/rest" + (path ? "?path=" + encodeURIComponent(path) : "")), d = await r.json(); if (!r.ok) throw new Error(d.message); return d; };
const loadTops = () => D.open && reach("").then((d) => { tops = d.folders; if (tree) { tree.node = branch(tree.dir); drawTree(); } }).catch(() => {});
function loadRest(path) { rest.set(path, "wait"); reach(path).catch((e) => e.message).then((d) => { rest.set(path, d); if (tree) drawTree(); }); }
function ask(then) { if (D.online) { then?.(true); return; } const s = document.createElement("script"); window.brainFiles = 0; s.src = `${D.local}/ok.js?k=${D.key}&${Date.now()}`; const done = (ok) => { s.remove(); document.body.classList.toggle("nofiles", !ok); then?.(ok); }; s.onload = () => done(window.brainFiles === 1); s.onerror = () => done(false); document.head.append(s); }
function download(what, path, name) {
  ask((ok) => { // asked every time: a link to a stopped program would replace the map with an error page
    if (!ok) { toast("Endirmə hazır deyil: arxa plandakı proqram işləmir", 4200); return; }
    if (D.online && (what === "z" || F.find((f) => f.p === path)?.s > (MEDIA.test(path) ? WHOLE / 3 : WHOLE))) { assemble(what, path, name); return; }
    const a = document.createElement("a"); a.href = getUrl(what, path); a.click(); toast(`${name} endirilir`, 2600);
  });
}
function branch(dir) {
  const on = filters.get(dir)?.size;
  const node = { dirs: new Map(), files: [], n: 0, s: 0, free: 0 }, cut = dir ? dir.length + 1 : 0;
  F.forEach((f, i) => {
    if (dir && !f.p.startsWith(dir + "/") || on && !filters.get(dir).has(extOf(f.p))) return;
    const parts = f.p.slice(cut).split("/"); let at = node, path = dir; at.n++; at.s += f.s; at.free += !f.x;
    parts.slice(0, -1).forEach((x) => { path = path ? path + "/" + x : x; if (!at.dirs.has(x)) at.dirs.set(x, { path, dirs: new Map(), files: [], n: 0, s: 0, free: 0 }); at = at.dirs.get(x); at.n++; at.s += f.s; at.free += !f.x; });
    at.files.push(i);
  });
  tops.forEach((p) => {
    if (dir && !p.startsWith(dir + "/") || on && !tree?.open.has(p)) return; // unread folders cannot be filtered
    const parts = p.slice(cut).split("/"); let at = node, path = dir;
    parts.slice(0, -1).forEach((x) => { path = path ? path + "/" + x : x; if (!at.dirs.has(x)) at.dirs.set(x, { path, dirs: new Map(), files: [], n: 0, s: 0, free: 0 }); at = at.dirs.get(x); });
    (at.rest ||= []).push(p);
  });
  return node;
}
const abc = new Intl.Collator("az", { numeric: true, sensitivity: "base" });
const iconBtn = (html, title, fn) => { const b = el("button", "ic"); b.innerHTML = html; b.title = title; b.setAttribute("aria-label", title); b.onclick = fn; return b; };
function fileRow(i, depth, where) {
  const f = typeof i === "number" ? F[i] : i, r = el("div", "fr"), name = f.p.split("/").pop(), main = el(canOpen(f) ? "a" : "button", "fm"), t = el("span", "ft"); r.style.setProperty("--d", depth); main.style.setProperty("--c", G[f.g]?.color || "var(--soft)");
  t.append(el("b", "", name), el("small", "", where ?? `${size(f.s)}, ${stamp(f.m)}`)); main.append(el("span", "dot"), t); r.append(main);
  if (canOpen(f)) { main.href = openUrl(f.p); main.target = "_blank"; main.rel = "noopener"; main.title = "Aç"; }
  else if (f.x) { main.disabled = true; r.classList.add("shut"); }
  else { main.title = "Endir"; main.onclick = () => download("f", f.p, name); }
  if (f.x) { const k = el("span", "ic"); k.innerHTML = LOCK; k.title = "Gizli fayl: yalnız adı görünür"; r.append(k); } else r.append(iconBtn(DOWN, `Endir: ${name}`, () => download("f", f.p, name)));
  if (tree.at === f.p) r.classList.add("at"); return r;
}
function dirRow(name, node, depth) {
  const r = el("div", "fr dir"), on = tree.open.has(node.path), main = el("button", "fm"), t = el("span", "ft"), c = el("span", "chev"); r.style.setProperty("--d", depth); c.innerHTML = CHEV;
  t.append(el("b", "", name), el("small", "", node.n ? `${node.n} fayl, ${size(node.s)}` : "xəritədə yoxdur")); main.append(c, t); main.setAttribute("aria-expanded", on); main.dataset.dir = node.path;
  main.onclick = () => { on ? tree.open.delete(node.path) : tree.open.add(node.path); drawTree(); [...$("#tree").querySelectorAll("[data-dir]")].find((x) => x.dataset.dir === node.path)?.focus({ preventScroll: true }); };
  r.append(main); if (node.free && (D.open || !chosen().size)) r.append(iconBtn(DOWN + "<i>ZIP</i>", `Qovluğu ZIP kimi endir: ${name}`, () => download("z", node.path, name + ".zip"))); return r;
}
function restRow(path, depth, list) {
  const r = el("div", "fr dir rest"), on = tree.open.has(path), main = el("button", "fm"), t = el("span", "ft"), c = el("span", "chev"), got = rest.get(path); r.style.setProperty("--d", depth); c.innerHTML = CHEV;
  t.append(el("b", "", path.split("/").pop()), el("small", "", tops.includes(path) ? "xəritədə yoxdur" : "")); main.append(c, t); main.setAttribute("aria-expanded", on); main.dataset.dir = path;
  main.onclick = () => { if (on) { tree.open.delete(path); rest.delete(path); } else tree.open.add(path); drawTree(); [...$("#tree").querySelectorAll("[data-dir]")].find((x) => x.dataset.dir === path)?.focus({ preventScroll: true }); };
  r.append(main); list.append(r); if (!on) return;
  const say = (text) => { const n = el("div", "none", text); list.append(n); };
  if (!got) { loadRest(path); return say("Oxunur…"); } if (got === "wait") return say("Oxunur…"); if (typeof got === "string") return say(got);
  got.dirs.forEach((d) => restRow(path + "/" + d, depth + 1, list)); const files = got.files.filter((f) => passes(f.p)); files.sort((a, b) => abc.compare(a.p, b.p)).forEach((f) => list.append(fileRow(f, depth + 1)));
  if (got.more) say(`Daha ${got.more} fayl və ya qovluq var.`); else if (!got.dirs.length && !files.length) say(got.files.length ? "Bu uzantıda fayl yoxdur." : "Boşdur.");
}
function drawTree() {
  const under = F.filter((f) => !tree.dir || f.p.startsWith(tree.dir + "/")), on = chosen().size;
  picker.set([...under, ...[...rest].flatMap(([p, got]) => tree.open.has(p) && got.files || [])].map((f) => f.p), chosen());
  $("#fsum").textContent = on ? `${under.length} fayldan ${tree.node.n} fayl, ${size(tree.node.s)}` : `${tree.node.n} fayl, ${size(tree.node.s)}`;
  $("#zip").hidden = !tree.node.free || !!on && !D.open; $("#zip").lastElementChild.textContent = on ? "Seçilənləri endir (ZIP)" : "Hamısını endir (ZIP)";
  const box = $("#tree"), top = box.scrollTop, root = tree.node, list = document.createDocumentFragment(), w = fold(tree.q).split(/\s+/).filter(Boolean); let shownFiles = 0;
  if (w.length) {
    const cut = tree.dir ? tree.dir.length + 1 : 0, hit = F.map((f, i) => i).filter((i) => (!tree.dir || F[i].p.startsWith(tree.dir + "/")) && passes(F[i].p) && w.every((x) => fold(F[i].p.slice(cut)).includes(x)));
    hit.sort((a, b) => abc.compare(F[a].p, F[b].p)).slice(0, 400).forEach((i) => list.append(fileRow(i, 0, `${dirOf(F[i].p).slice(cut) || "bu qovluqda"}, ${size(F[i].s)}`))); shownFiles = hit.length;
    if (!hit.length) list.append(el("div", "none", "Bu qovluqda belə fayl yoxdur.")); else if (hit.length > 400) list.append(el("div", "none", `Daha ${hit.length - 400} fayl var, sözü dəqiqləşdirin.`));
  } else (function walk(node, depth) {
    [...node.dirs].sort((a, b) => abc.compare(a[0], b[0])).forEach(([name, d]) => {
      while (d.dirs.size === 1 && !d.files.length && !d.rest) { const [n2, d2] = [...d.dirs][0]; name += " / " + n2; d = d2; } // a lone folder in a folder is one row
      list.append(dirRow(name, d, depth)); if (tree.open.has(d.path)) walk(d, depth + 1);
    });
    [...node.files].sort((a, b) => abc.compare(nameOf(a), nameOf(b))).forEach((i) => list.append(fileRow(i, depth)));
    node.rest?.forEach((p) => restRow(p, depth, list));
  })(root, 0);
  if (on && !w.length) { if (!root.n) list.append(el("div", "none", "Xəritədə bu uzantıda fayl yoxdur.")); if (tops.some((p) => (!tree.dir || p.startsWith(tree.dir + "/")) && !tree.open.has(p))) list.append(el("div", "none", "Xəritədə olmayan qovluqlar filtrə düşmür. Filtri təmizləyin, qovluğu açın və yenidən seçin.")); }
  box.replaceChildren(list); box.scrollTop = top; const all = allDirs(root); $("#unfold").hidden = !all.length || !!w.length; $("#unfold").textContent = all.every((p) => tree.open.has(p)) ? "Hamısını yığ" : "Hamısını aç";
}
const allDirs = (node) => [...node.dirs.values()].flatMap((d) => [d.path, ...allDirs(d)]);
function openFiles(dir, at = "", keep = null) {
  if (!F.some((f) => !dir || f.p.startsWith(dir + "/"))) return;
  if (tree && tree.dir !== dir) picker.shut();
  const first = !tree, node = branch(dir), dirs = allDirs(node);
  tree = { dir, node, at, was: keep?.was || null, q: keep?.q || "", open: new Set(keep ? keep.open : node.n <= 200 ? dirs : dirs.filter((p) => at.startsWith(p + "/"))) }; ask();
  const crumbs = $("#crumbs"), parts = dir ? dir.split("/") : []; crumbs.replaceChildren();
  [ROOTNAME, ...parts].slice(0, -1).forEach((x, k) => { const b = el("button", "", x); b.onclick = () => openFiles(parts.slice(0, k).join("/")); crumbs.append(b, el("span", "", "/")); }); crumbs.hidden = !parts.length;
  $("#fname").textContent = parts.at(-1) || ROOTNAME; $("#fq").value = tree.q;
  $("#zip").onclick = () => download("z", dir, (parts.at(-1) || ROOTNAME) + ".zip");
  rest.clear(); loadTops(); $("#files").hidden = false; document.body.classList.add("infiles"); if (first && !keep) aim(); else place(); $("#tree").scrollTop = 0; drawTree(); if (keep) $("#tree").scrollTop = keep.scroll; else $("#tree .at")?.scrollIntoView({ block: "center" });
}
function closeFiles() { if (!tree) return; tree = null; $("#files").hidden = true; document.body.classList.remove("infiles"); place(); }
const aim = () => { if (innerWidth < 900) place(); else if (sel >= 0) focusStar(sel); else if (grp >= 0) focusGroup(grp); else place(); }, leave = () => { closeFiles(); aim(); };
$("#fclose").onclick = leave; $("#fq").oninput = (e) => { tree.q = e.target.value.trim(); $("#tree").scrollTop = 0; drawTree(); };
$("#unfold").onclick = () => { const all = allDirs(tree.node); tree.open = new Set(all.every((p) => tree.open.has(p)) ? [] : all); drawTree(); };
$("#zip").innerHTML = DOWN + "<span></span>";
const picker = extFilter((next) => {
  const had = chosen().size; if (!had) tree.was = [...tree.open]; next.size ? filters.set(tree.dir, next) : filters.delete(tree.dir);
  tree.node = branch(tree.dir);
  if (!next.size) { const all = allDirs(tree.node); tree.open = new Set([...(tree.was || (tree.node.n <= 200 ? all : [])), ...[...tree.open].filter((p) => rest.has(p))]); tree.was = null; }
  else if (tree.node.n <= 200) allDirs(tree.node).forEach((p) => tree.open.add(p)); // few files left: show them at once
  $("#tree").scrollTop = 0; drawTree();
});
{ const row = el("div", "frow"), find = $("#files .find"); find.before(row); row.append(find, picker.b); row.after(picker.pane); }

const closeX = () => { const b = el("button", "x"); b.setAttribute("aria-label", "Bağla"); b.innerHTML = '<svg width="14" height="14" viewBox="0 0 14 14" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"><path d="m2 2 10 10M12 2 2 12"/></svg>'; b.onclick = clear; return b; };
const TYPE = ["", "adı çəkilir", "import", "xidmət"];
function section(title, ids, side) {
  const f = document.createDocumentFragment(); if (!ids.length) return f; f.append(el("h3", "", `${title}: ${ids.length}`));
  const list = ids.map((l) => [L[l][side], L[l]]).sort((a, b) => b[1][2] - a[1][2] || deg[b[0]] - deg[a[0]]);
  const add = (from, to) => list.slice(from, to).forEach(([i, l]) => f.append(row(G[F[i].g].color, label(i), TYPE[l[2]], () => pick(i), l[3] || "")));
  add(0, 40); if (list.length > 40) f.append(el("div", "none", `və daha ${list.length - 40} fayl`)); return f;
}
function showInfo() {
  closeFiles(); const box = $("#info"), had = box.hidden; box.replaceChildren(); box.scrollTop = 0; box.hidden = sel < 0 && grp < 0; if (had !== box.hidden) place(); if (box.hidden) return;
  const dl = el("dl"), fact = (k, v) => dl.append(el("dt", "", k), el("dd", "", v)); box.append(closeX());
  if (sel >= 0) {
    const f = F[sel], g = G[f.g], w = el("button", "where"), d = el("span", "dot"); d.style.setProperty("--c", g.color); w.append(d, el("span", "", g.name)); w.onclick = () => openGroup(f.g);
    box.append(w, el("h2", "", nameOf(sel))); if (f.h) box.append(el("p", "about", f.h)); box.append(el("p", "path", f.p));
    const acts = el("div", "acts"), c = el("button", "", "Yolu kopyala"); c.onclick = async () => { try { await navigator.clipboard.writeText(f.p); c.textContent = "Kopyalandı"; } catch { c.textContent = "Kopyalanmadı"; } setTimeout(() => (c.textContent = "Yolu kopyala"), 1500); }; acts.append(c);
    if (canOpen(f)) { const a = el("a", "", "Faylı aç"); a.href = openUrl(f.p); a.target = "_blank"; a.rel = "noopener"; acts.prepend(a); }
    if (!f.x) { const b = el("button", "", "Endir"); b.onclick = () => download("f", f.p, nameOf(sel)); acts.prepend(b); }
    { const b = el("button", "", "Qovluğun faylları"); b.onclick = () => openFiles(dirOf(f.p), f.p); acts.append(b); }
    fact("Növ", f.k); fact("Həcm", size(f.s)); fact("Yaranıb", stamp(f.t)); fact("Son dəyişiklik", stamp(f.m)); fact("Əlaqə", deg[sel]); box.append(acts, dl);
    if (!deg[sel]) { const dirn = f.p.split("/").slice(0, -1).join("/"), n = F.filter((x) => x.p.split("/").slice(0, -1).join("/") === dirn).length - 1; box.append(el("p", "about", `Başqa faylda bu faylın adına rast gəlinmədi. Eyni qovluqda daha ${n} fayl var.`)); }
    box.append(section("Bunlara bağlanır", out[sel], 1), section("Buna bağlananlar", inc[sel], 0));
  } else {
    const g = G[grp], m = members[grp]; box.append(el("h2", "", g.name), el("p", "about", g.about)); const kinds = {};
    { const a = el("div", "acts"), b = el("button", "main", g.dir ? "Bütün fayllar" : `${ROOTNAME} qovluğunun faylları`); b.onclick = () => openFiles(g.dir); a.append(b); box.append(a); }
     m.forEach((i) => (kinds[F[i].k] = (kinds[F[i].k] || 0) + 1));
    const cross = {}; L.forEach(([a, b]) => { const x = F[a].g, y = F[b].g; if (x !== y && (x === grp || y === grp)) { const o = x === grp ? y : x; cross[o] = (cross[o] || 0) + 1; } });
    fact("Fayl", m.length); fact("Həcm", size(m.reduce((s, i) => s + F[i].s, 0))); fact("İlk fayl", stamp(Math.min(...m.map((i) => F[i].t)))); fact("Son dəyişiklik", stamp(Math.max(...m.map((i) => F[i].m)))); box.append(dl, el("h3", "", "Fayl növləri"));
    const top = Math.max(...Object.values(kinds)); Object.entries(kinds).sort((a, b) => b[1] - a[1]).forEach(([k, n]) => { const b = el("div", "bar"), t = el("span"), i = el("i"); i.style.cssText = `display:block;width:${Math.max(3, n / top * 100)}%`; b.style.setProperty("--c", g.color); t.append(i); b.append(el("span", "", k), t, el("span", "", n)); box.append(b); });
    const cs = Object.entries(cross).sort((a, b) => b[1] - a[1]); if (cs.length) { box.append(el("h3", "", "Bağlı layihələr")); cs.forEach(([o, n]) => box.append(row(G[o].color, G[o].name, n, () => openGroup(+o)))); }
    const hub = m.filter((i) => deg[i]).sort((a, b) => deg[b] - deg[a]).slice(0, 10); if (hub.length) { box.append(el("h3", "", "Ən çox bağlı fayllar")); hub.forEach((i) => box.append(row(g.color, label(i), deg[i], () => pick(i)))); }
  }
}
function pick(i) { if (cut !== null && !shown(i)) endGrow(); endSearch(); sel = i; grp = -1; showInfo(); drawList(); goals(); marks(); focusStar(i); idleAt = performance.now() + 6000; }
function openGroup(g) { endSearch(); sel = -1; grp = g; showInfo(); drawList(); goals(); marks(); focusGroup(g); }
function clear() { endSearch(); sel = grp = -1; showInfo(); drawList(); goals(); marks(); home(); }

/* ---------- signing out (online only) ---------- */
if (D.online) {
  const b = $("#me"), m = $("#out"), shut = () => { m.hidden = true; b.setAttribute("aria-expanded", "false"); }; b.hidden = false;
  b.onclick = (e) => { e.preventDefault(); m.hidden = !m.hidden; b.setAttribute("aria-expanded", String(!m.hidden)); };
  addEventListener("pointerdown", (e) => { if (!m.contains(e.target) && !b.contains(e.target)) shut(); });
  m.querySelectorAll("button").forEach((x) => (x.onclick = async () => { x.disabled = true; try { const r = await fetch("/cixis" + (x.dataset.all ? "?hamisi" : ""), { method: "POST" }); if (!r.ok) throw 0; location.replace("/giris"); } catch { x.disabled = false; toast("Çıxış alınmadı, interneti yoxlayın", 3500); } }));
}

/* ---------- labels ---------- */
const box = $("#marks"), gl = G.map((g, i) => { const b = el("button", "gl ui", g.name); b.style.setProperty("--c", g.color); b.tabIndex = -1; b.onclick = () => openGroup(i); box.append(b); return b; });
// A font arrives only when a label first uses it: measure the labels again then.
document.fonts.addEventListener("loadingdone", () => { for (const e of box.children) e._w = 0; });
const dl = []; { const seen = []; for (let d = d0; d <= d1; d++) if (perDay[d] >= 60 || d === d0 || d === d1) seen.push(d); seen.forEach((d) => { const e = el("span", "dl", `${dayText(d)}: ${perDay[d] || 0} fayl`); e.hidden = true; box.append(e); dl.push([d, e]); }); }
let nl = [];
function marks() {
  nl.forEach(([, e]) => e.remove()); nl = []; let ids = [];
  if (sel >= 0) ids = [sel, ...[...new Set([...out[sel].map((l) => L[l][1]), ...inc[sel].map((l) => L[l][0])])].sort((a, b) => deg[b] - deg[a]).slice(0, 13)];
  else if (grp >= 0) ids = members[grp].filter((i) => deg[i]).sort((a, b) => deg[b] - deg[a]).slice(0, 12);
  ids.forEach((i) => { const e = el("span", "nl" + (i === sel ? " big" : ""), i === sel ? nameOf(i) : label(i)); box.append(e); nl.push([i, e]); });
}
const v = new V(), mvp = new T.Vector3();
const proj = (x, y, z) => { v.set(x, y, z).project(cam); return [(v.x + 1) / 2 * innerWidth, (1 - v.y) / 2 * innerHeight, v.z]; };
const gc = [0, 1, 2].map((s) => G.map((_, g) => { const [c, r] = centre(members[g], A[s]); return s === 1 ? c.clone().sub(new V(0, 6, 0)).multiplyScalar(g ? 1.42 : 1).add(new V(0, 6, 0)) : c.clone().add(new V(0, s ? 0 : rad[g] * 0.62 + 2.5, 0)); }));
function labels() {
  const used = [], ins = insets(), fits = (x, y, w, h) => !used.some((u) => x < u[0] + u[2] && u[0] < x + w && y < u[1] + u[3] && u[1] < y + h);
  const put = (e, x, y, w, h, o) => { e.style.transform = `translate(${Math.round(x)}px,${Math.round(y)}px)`; e.style.opacity = o; e.style.visibility = o > 0.02 ? "visible" : "hidden"; if (o > 0.02) used.push([x, y, w, h]); };
  const wide = (e) => (e._w ||= e.offsetWidth) || 90;
  nl.forEach(([i, e]) => { const [x, y, z] = proj(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]), w = wide(e), ok = z < 1 && shown(i) && fits(x + 9, y - 10, w, 19); put(e, x + 9, y - 10, w, 19, ok ? 1 : 0); });
  gl.forEach((e, g) => {
    if (shape === 2 || dozing() || morph < 0.75 || sel >= 0 || hits || (cut !== null && !members[g].some(shown))) return put(e, -999, -999, 1, 1, 0);
    const c = gc[shape][g], [x, y, z] = proj(c.x, c.y, c.z), w = wide(e), depth = cam.position.distanceTo(c) / cam.position.distanceTo(ctl.target); let yy = clamp(y - 12, 62, innerHeight - (innerWidth < 900 ? 150 : 96)), xx = clamp(x - w / 2, ins.l + 6, innerWidth - ins.r - w - 6);
    for (let k = 0; k < 5 && !fits(xx, yy, w, 24); k++) yy += k % 2 ? -26 * (k + 1) : 26 * (k + 1);
    put(e, xx, yy, w, 24, z > 1 || !fits(xx, yy, w, 24) ? 0 : grp >= 0 && grp !== g ? 0.25 : clamp(1.9 - depth, 0.45, 1));
  });
  dl.forEach(([d, e]) => { e.hidden = shape !== 2 || morph < 0.75; if (e.hidden) return; const h = helix(d), [x, y, z] = proj(h[0], h[1] + blob(d) + 4, h[2]), w = wide(e), xx = clamp(x - w / 2, ins.l + 6, innerWidth - ins.r - w - 6); let yy = y - 14; for (let k = 1; k < 5 && !fits(xx, yy, w, 20); k++) yy = y - 14 - 22 * k; put(e, xx, yy, w, 20, z < 1 && (cut === null || d <= cut) && fits(xx, yy, w, 20) ? 1 : 0); });
}

/* ---------- pointer ---------- */
let down = null;
function nearest(mx, my, reach) { let best = -1, bd = reach; const e = cam.matrixWorldInverse; for (let i = 0; i < N; i++) { if (!shown(i) || goalA[i] < 0.2) continue; const [x, y, z] = proj(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]); if (z > 1) continue; const d = Math.hypot(x - mx, y - my) - Math.min(7, base[i]); if (d < bd) { bd = d; best = i; } } return best; }
function hover(i, x, y) { if (i !== over) { over = i; goals(); } canvas.classList.toggle("hot", i >= 0); const t = $("#tip"); t.hidden = i < 0; if (i < 0) return; t.replaceChildren(el("b", "", label(i)), el("span", "", `${G[F[i].g].name}, ${deg[i]} əlaqə`)); t.style.transform = `translate(${Math.min(x + 16, innerWidth - t.offsetWidth - 10)}px,${Math.min(y + 14, innerHeight - t.offsetHeight - 10)}px)`; }
canvas.addEventListener("pointerdown", (e) => { down = [e.clientX, e.clientY]; fly = null; idleAt = performance.now() + 9000; $("#q").blur(); });
canvas.addEventListener("pointermove", (e) => { if (e.pointerType === "mouse" && !e.buttons && !document.body.classList.contains("clean")) hover(nearest(e.clientX, e.clientY, 11), e.clientX, e.clientY); });
canvas.addEventListener("pointerleave", () => hover(-1));
canvas.addEventListener("wheel", () => { fly = null; idleAt = performance.now() + 9000; }, { passive: true });
canvas.addEventListener("pointerup", (e) => {
  if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 6) return; if (document.body.classList.contains("clean")) return clean(false);
  const i = nearest(e.clientX, e.clientY, e.pointerType === "mouse" ? 13 : 24); if (i >= 0) pick(i); else if (sel >= 0 || grp >= 0) clear();
});

/* ---------- growth replay ---------- */
const ICON = { play: '<svg width="13" height="14" viewBox="0 0 13 14" fill="currentColor"><path d="M2 1.2v11.6L12 7z"/></svg>', pause: '<svg width="12" height="14" viewBox="0 0 12 14" fill="currentColor"><path d="M1.5 1h3v12h-3zM7.5 1h3v12h-3z"/></svg>' };
function showCut() { uni.uCut.value = cut === null ? 1e9 : cut; $("#play").innerHTML = playing ? ICON.pause : ICON.play; if (cut !== null) { $("#day").textContent = dayText(Math.floor(cut)); $("#seen").textContent = `${days.filter((d) => d <= cut).length} fayl`; $("#cut").value = axis(cut) * 1000; } dirty = 1; }
function grow() { awake = true; goals(); if (cut === null) { if (sel >= 0 || grp >= 0 || hits) clear(); $("#time").hidden = document.body.classList.contains("clean"); cut = d0 - 0.5; playing = true; } else if (cut >= d1 && !playing) { cut = d0 - 0.5; playing = true; } else playing = !playing; showCut(); }
function endGrow() { cut = null; playing = false; $("#time").hidden = true; showCut(); }
$("#play").onclick = grow; $("#stop").onclick = endGrow; $("#cut").oninput = (e) => { playing = false; cut = dayAt(e.target.value / 1000); showCut(); };

let toastAt; function toast(s, ms = 1900) { const t = $("#toast"); t.textContent = s; t.hidden = false; clearTimeout(toastAt); toastAt = setTimeout(() => (t.hidden = true), ms); }
function clean(on) { document.body.classList.toggle("clean", on); if (!on) $("#time").hidden = cut === null; hover(-1); place(); if (sel < 0 && grp < 0) home(700); if (on) toast("C və ya klik: geri qayıt"); }

/* ---------- buttons, keys ---------- */
const next = () => setShape((shape + 1) % 3), isClean = () => document.body.classList.contains("clean");
document.querySelectorAll("#shapes button").forEach((b) => (b.onclick = () => setShape(+b.dataset.s)));
$("#b-shape").onclick = next; $("#b-grow").onclick = grow; $("#b-home").onclick = clear; $("#b-clean").onclick = () => clean(true);
addEventListener("keydown", (e) => {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); $("#q").focus(); $("#q").select(); return; }
  if (e.key === "Escape") { if (tree && picker.close()) return; document.activeElement?.blur(); if (tree) leave(); else if (isClean()) clean(false); else if (cut !== null) endGrow(); else clear(); return; }
  if (tree || document.body.classList.contains("nexus") || e.ctrlKey || e.metaKey || e.altKey || /INPUT/.test(e.target.tagName) && e.target.type === "search" || e.target.closest?.("textarea, select, #agents, #fs")) return;
  const k = e.key.toLowerCase(), f = { " ": next, g: grow, r: clear, c: () => clean(!isClean()), "/": () => $("#q").focus(), 1: () => setShape(0), 2: () => setShape(1), 3: () => setShape(2) }[k];
  if (f && !e.repeat) { e.preventDefault(); if (k === " ") document.activeElement?.blur(); f(); }
});

/* ---------- loop ---------- */
let px = Math.min(devicePixelRatio || 1, 1.6), slow = 0;
function resize() { cam.aspect = innerWidth / innerHeight; cam.updateProjectionMatrix(); R.setPixelRatio(px); R.setSize(innerWidth, innerHeight, false); comp.setPixelRatio(px); comp.setSize(innerWidth, innerHeight); uni.uPx.value = px * clamp(innerHeight / 800, 0.72, 1.4); gl.forEach((e) => (e._w = 0)); place(); }
addEventListener("resize", () => { resize(); if (sel < 0 && grp < 0) home(400); });
const o = new T.Color();
const hooks = [];
function tick(now) {
  requestAnimationFrame(tick); const dt = Math.min(0.3, (now - last) / 1000), real = now - last; last = now; uni.uT.value = calm ? 0 : now / 1000;
  if (real > 38 && real < 400) { if (++slow > 45 && px > 0.8) { px = Math.max(0.8, px * 0.8); slow = 0; resize(); } } else slow = Math.max(0, slow - 0.5);
  if (playing) { cut = dayAt(axis(cut) + dt / 15); if (cut >= d1) { cut = d1; playing = false; } showCut(); }
  layout(dt);
  glowK += ((dozing() ? 0.3 : 1) - glowK) * (1 - Math.exp(-dt * 4));
  uni.uDust.value = 0.6 * W[0] + 1.0 * W[1] * glowK + 0.36 * W[2]; { const want = (0.62 * W[0] + 0.42 * W[1] + 0.5 * W[2]) * (sel >= 0 || grp >= 0 ? 0.62 : 1); bloom.strength += (want - bloom.strength) * 0.08; }
  if (fly) { const t = Math.min(1, (now - fly.s) / fly.ms), k = t < 0.5 ? 4 * t ** 3 : 1 - Math.pow(-2 * t + 2, 3) / 2; ctl.target.lerpVectors(fly.t0, fly.t1, k); cam.position.lerpVectors(fly.p0, fly.p1, k); if (t >= 1) fly = null; }
  ctl.autoRotate = !calm && !fly && now > idleAt && over < 0 && sel < 0; ctl.autoRotateSpeed = CORE && shape === 1 ? 0.45 * Math.cos(now / 9000) : 0.45; /* the head only sways */ ctl.update();
  const e = 1 - Math.exp(-dt * 6); shift[0] += (shiftTo[0] - shift[0]) * e; shift[1] += (shiftTo[1] - shift[1]) * e; cam.setViewOffset(innerWidth, innerHeight, shift[0], shift[1], innerWidth, innerHeight); cam.updateMatrixWorld();
  pulses.forEach((p, i) => {
    p.t += dt * p.v; if (p.t >= 1) { p.l = live.length ? live[Math.floor(Math.random() * live.length)] : -1; p.t = Math.random() * 0.2; p.v = 0.22 + Math.random() * 0.4; }
    const l = L[p.l], ok = l && morph >= 1 && shown(l[0]) && shown(l[1]), q = i * 3; if (!ok) { pulseCol[q] = pulseCol[q + 1] = pulseCol[q + 2] = 0; return; }
    o.copy(col[F[l[0]].g]).lerp(col[F[l[1]].g], p.t); const f = Math.sin(Math.PI * p.t) * (sel >= 0 ? 0.95 : 0.6) * (dozing() ? 0.1 : 1);
    for (let j = 0; j < 3; j++) pulsePos[q + j] = pos[l[0] * 3 + j] + (pos[l[1] * 3 + j] - pos[l[0] * 3 + j]) * p.t; pulseCol[q] = o.r * f; pulseCol[q + 1] = o.g * f; pulseCol[q + 2] = o.b * f;
  });
  pulseGeo.attributes.position.needsUpdate = pulseGeo.attributes.color.needsUpdate = true;
  hooks.forEach((f) => f(now, dt, W));
  comp.render(); if (!isClean()) labels();
}
/* ---------- keeping up with the disk ---------- */
// versiya.js is rewritten on every rebuild. When it names another version the page reloads and puts the view back.
let touched = 0, held = false;
["pointerdown", "wheel", "keydown", "pointermove"].forEach((n) => addEventListener(n, (e) => { if (n !== "pointermove" || e.buttons) touched = performance.now(); held = n === "pointerdown" || (n === "pointermove" && e.buttons > 0); }, { passive: true, capture: true }));
addEventListener("pointerup", () => (held = false), true);
const anchor = () => sel >= 0 ? at(sel, A[shape]) : grp >= 0 ? centre(members[grp], A[shape])[0] : new V();
function remember() {
  try { sessionStorage.setItem("beyin", JSON.stringify({ shape, awake, sel: sel >= 0 ? F[sel].p : null, grp: grp >= 0 ? G[grp].id : null, cam: cam.position.toArray(), aim: ctl.target.toArray(), at: anchor().toArray(), files: F.map((f) => f.p), scroll: [$("#info").scrollTop, $("#list").scrollTop], tree: tree && { dir: tree.dir, at: tree.at, q: tree.q, open: [...tree.open], was: tree.was, scroll: $("#tree").scrollTop }, filters: [...filters].map(([dir, on]) => [dir, [...on]]) })); } catch { /* the view starts over */ }
}
function recall() { try { const s = JSON.parse(sessionStorage.getItem("beyin")); sessionStorage.removeItem("beyin"); return s; } catch { return null; } }
function check() {
  if (document.hidden || held || performance.now() - touched < 2500 || hits || cut !== null || morph < 1 || fly || isClean() || window.assembling?.() || window.aetherHold?.()) return;
  const s = document.createElement("script"); s.src = "versiya.js?" + Date.now(); s.onerror = () => s.remove();
  s.onload = () => { s.remove(); const v = window.brainVersion; if (!v || v === D.v) return; try { if (sessionStorage.getItem("beyin-v") === v) return; sessionStorage.setItem("beyin-v", v); } catch { return; } remember(); location.reload(); };
  document.head.append(s);
}
setInterval(check, D.online ? 60000 : 4000); document.addEventListener("visibilitychange", check);

resize(); shift = [...shiftTo]; drawList(); goals(); showCut(); starA.set(goalA); lineA.set(goalL);
const saved = recall();
if (saved) {
  awake = !!saved.awake; shape = saved.shape; glowK = dozing() ? 0.3 : 1; W = [0, 1, 2].map((k) => +(k === shape)); from = [...W]; uni.uW.value.set(...W); pos.set(A[shape]); starGeo.attributes.position.needsUpdate = true;
  document.querySelectorAll("#shapes button").forEach((b, i) => b.setAttribute("aria-pressed", i === shape));
  goals();
  sel = saved.sel ? F.findIndex((f) => f.p === saved.sel) : -1; grp = saved.grp ? G.findIndex((g) => g.id === saved.grp) : -1;
  showInfo(); drawList(); goals(); marks(); starA.set(goalA); lineA.set(goalL); place(); shift = [...shiftTo];
  const lost = (saved.sel && sel < 0) || (saved.grp && grp < 0), step = lost ? new V() : anchor().sub(new V(...saved.at));
  cam.position.set(...saved.cam).add(step); ctl.target.set(...saved.aim).add(step); [$("#info").scrollTop, $("#list").scrollTop] = saved.scroll; idleAt = performance.now() + 1500;
  if (lost) home();
  saved.filters?.forEach(([dir, on]) => filters.set(dir, new Set(on)));
  if (saved.tree) openFiles(saved.tree.dir, saved.tree.at, saved.tree);
  const was = new Set(saved.files), is = new Set(F.map((f) => f.p)), plus = F.filter((f) => !was.has(f.p)).length, minus = saved.files.filter((p) => !is.has(p)).length;
  if (plus || minus) toast("Xəritə yeniləndi: " + [plus && `${plus} yeni`, minus && `${minus} silinmiş`].filter(Boolean).join(", ") + " fayl", 4500);
} else { document.querySelectorAll("#shapes button").forEach((b, i) => b.setAttribute("aria-pressed", i === shape)); const d = frame(EXT[shape]); cam.position.set(...VIEW[shape]).normalize().multiplyScalar(calm ? d : d * 2.1); home(2200); }
requestAnimationFrame(tick);
const wake = (on) => { if (awake === on) return; awake = on; goals(); marks(); };
window.brain = { place, extFilter, extOf, reframe: () => (sel < 0 && grp < 0 ? home(700) : place()), scene, cam, canvas, core: CORE, wake, get awake() { return awake; }, get dozing() { return dozing(); }, groups: G, files: F, fold, nearest, onFrame: (f) => hooks.push(f), get busy() { return sel >= 0 || grp >= 0 || !!hits; }, pick, openGroup, folder: (p) => (p ? openFiles(p) : closeFiles()), setShape, clear, get state() { return { shape, sel, grp, cut, px, morph, files: N, links: L.length }; }, find: (p) => F.findIndex((f) => f.p === p), screen: (i) => proj(pos[i * 3], pos[i * 3 + 1], pos[i * 3 + 2]) };
}
