// IDENTITY: the digital head, seen from the side, with CORTEX's brain inside it. Built from simple solids in code.
// Asleep the head is lit and the brain is dark; woken, the head steps back and the files light up.
{
const B = window.brain;
if (B && B.core) {
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

/* ---------- the solid: units in which the head is about 2.6 tall, +z is the face ---------- */
const len = Math.hypot, sat = (v) => Math.max(0, Math.min(1, v));
const ell = (x, y, z, cx, cy, cz, rx, ry, rz) => { const px = x - cx, py = y - cy, pz = z - cz, k0 = len(px / rx, py / ry, pz / rz), k1 = len(px / (rx * rx), py / (ry * ry), pz / (rz * rz)); return k1 ? k0 * (k0 - 1) / k1 : -Math.min(rx, ry, rz); };
const cap = (x, y, z, ax, ay, az, bx, by, bz, r) => { const px = x - ax, py = y - ay, pz = z - az, dx = bx - ax, dy = by - ay, dz = bz - az, h = sat((px * dx + py * dy + pz * dz) / (dx * dx + dy * dy + dz * dz)); return len(px - dx * h, py - dy * h, pz - dz * h) - r; };
const join = (a, b, k) => { const h = sat(0.5 + 0.5 * (b - a) / k); return b + (a - b) * h - k * h * (1 - h); };
const carve = (a, b, k) => -join(-a, b, k);
const solid = (x, y, z) => {
  const s = Math.abs(x); // the face is the same on both sides
  let d = ell(x, y, z, 0, 0.34, -0.08, 0.77, 0.86, 0.9); // skull
  d = join(d, ell(x, y, z, 0, -0.12, 0.14, 0.61, 0.76, 0.66), 0.22); // face
  d = join(d, ell(x, y, z, 0, -0.6, 0.4, 0.33, 0.24, 0.34), 0.18); // chin
  d = carve(d, ell(s, y, z, 0.27, 0.1, 0.86, 0.21, 0.12, 0.22), 0.1); // eye sockets
  d = join(d, ell(s, y, z, 0.27, 0.09, 0.66, 0.14, 0.085, 0.11), 0.03); // eyes
  d = join(d, cap(s, y, z, 0.08, 0.27, 0.76, 0.42, 0.27, 0.62, 0.065), 0.08); // brows
  d = join(d, cap(x, y, z, 0, 0.18, 0.74, 0, -0.16, 0.93, 0.065), 0.09); // nose
  d = join(d, ell(x, y, z, 0, -0.18, 0.9, 0.11, 0.09, 0.11), 0.06);
  d = join(d, ell(s, y, z, 0.1, -0.21, 0.82, 0.08, 0.065, 0.08), 0.05);
  d = join(d, ell(x, y, z, 0, -0.365, 0.76, 0.22, 0.05, 0.09), 0.04); // lips
  d = join(d, ell(x, y, z, 0, -0.465, 0.74, 0.19, 0.055, 0.09), 0.04);
  d = carve(d, ell(x, y, z, 0, -0.415, 0.86, 0.23, 0.012, 0.12), 0.015);
  d = join(d, carve(ell(s, y, z, 0.76, 0.02, -0.08, 0.09, 0.23, 0.15), ell(s, y, z, 0.85, 0.03, -0.05, 0.07, 0.14, 0.08), 0.03), 0.05); // ears
  d = join(d, cap(x, y, z, 0, -0.45, -0.08, 0, -1.35, -0.14, 0.34), 0.16); // neck
  return join(d, ell(x, y, z, 0, -1.72, -0.16, 1.15, 0.38, 0.5), 0.3); // shoulders
};

/* ---------- its surface as rings of points: from outside toward the middle axis ---------- */
const ROWS = 150, COLS = 240, TOP = 1.22, BOTTOM = -1.7, E = 0.004;
const grid = [];
for (let r = 0; r < ROWS; r++) {
  const y = TOP - (r + 0.5) / ROWS * (TOP - BOTTOM), row = [];
  for (let c = 0; c < COLS; c++) {
    const a = c / COLS * Math.PI * 2, dx = Math.sin(a), dz = Math.cos(a);
    let out = 1.7, hit = null;
    for (let d = out; d > 0; d -= 0.035) { if (solid(dx * d, y, dz * d) < 0) { let lo = d, hi = out; for (let k = 0; k < 9; k++) { const m = (lo + hi) / 2; if (solid(dx * m, y, dz * m) < 0) lo = m; else hi = m; } hit = lo; break; } out = d; }
    if (hit === null) { row.push(null); continue; }
    const x = dx * hit, z = dz * hit, n = [solid(x + E, y, z) - solid(x - E, y, z), solid(x, y + E, z) - solid(x, y - E, z), solid(x, y, z + E) - solid(x, y, z - E)], l = len(...n) || 1;
    // How sharply the surface bends here: high on the nose, lips, brows and ears, which is what makes a face readable.
    const F = 0.016, bend = (solid(x + F, y, z) + solid(x - F, y, z) + solid(x, y + F, z) + solid(x, y - F, z) + solid(x, y, z + F) + solid(x, y, z - F) - 6 * solid(x, y, z)) / (F * F);
    row.push({ p: [x, y, z], n: n.map((v) => v / l), c: bend });
  }
  grid.push(row);
}
// The skin is a net: points spread evenly over the surface, the larger ones tied to their neighbours. The same head every time.
let seed = 7; const rnd = () => (seed = (seed * 16807) % 2147483647) / 2147483647;
const all = grid.flat().filter(Boolean); for (let i = all.length - 1; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [all[i], all[j]] = [all[j], all[i]]; }
const spread = (gap) => { // keeps points at least `gap` apart; near(v, reach) lists the kept ones around v
  const cells = new Map(), kept = [], key = (x, y, z) => `${x},${y},${z}`, cell = (v) => v.p.map((q) => Math.floor(q / gap));
  const near = (v, reach) => { const [x, y, z] = cell(v), n = Math.ceil(reach / gap), list = []; for (let i = -n; i <= n; i++) for (let j = -n; j <= n; j++) for (let k = -n; k <= n; k++) for (const w of cells.get(key(x + i, y + j, z + k)) || []) { const d = len(v.p[0] - w.p[0], v.p[1] - w.p[1], v.p[2] - w.p[2]); if (d < reach && w !== v) list.push([d, w]); } return list; };
  for (const v of all) { if (near(v, gap).length) continue; const k = key(...cell(v)); cells.has(k) ? cells.get(k).push(v) : cells.set(k, [v]); kept.push(v); }
  return { kept, near };
};
const points = spread(0.026).kept, knots = spread(0.082), net = [], profile = [], tied = new Set();
knots.kept.forEach((v, i) => (v.i = i));
knots.kept.forEach((v) => knots.near(v, 0.15).sort((a, b) => a[0] - b[0]).slice(0, 4).forEach(([, w]) => { const k = Math.min(v.i, w.i) * 1e5 + Math.max(v.i, w.i); if (!tied.has(k)) { tied.add(k); net.push(v, w); } }));
for (const c of [0, COLS / 2]) for (let r = 0; r + 1 < ROWS; r++) if (grid[r][c] && grid[r + 1][c]) profile.push(grid[r][c], grid[r + 1][c]); // forehead, nose, lips, chin

/* ---------- drawing ---------- */
const uni = { uC: { value: new T.Color("#5fe8cf") }, uOn: { value: 0 }, uScan: { value: -9 }, uSize: { value: 450 } };
const glow = { transparent: true, depthWrite: false, depthTest: false, blending: T.AdditiveBlending };
const skin = (k, size) => new T.ShaderMaterial({ ...glow, uniforms: { ...uni, uK: { value: k }, uBig: { value: size } },
  vertexShader: `attribute vec3 n;attribute float c;uniform float uOn,uScan,uSize,uK,uBig;varying float a;
  void main(){vec4 m=modelViewMatrix*vec4(position,1.);vec3 N=normalize(normalMatrix*n),V=normalize(-m.xyz);
  float f=dot(N,V),rim=pow(1.-abs(f),2.6),lit=max(0.,dot(N,normalize(vec3(-.55,.4,.72))));
  float edge=smoothstep(3.5,13.,c),fold=smoothstep(2.,14.,-c),face=smoothstep(.25,.75,position.z)*step(-1.,position.y);
  a=f>-.02?.04+rim*.62+lit*lit*.2+edge*face*.75-fold*.035:.018;a+=smoothstep(.1,0.,abs(position.y-uScan))*.4*step(-.02,f);
  a*=uOn*uK*smoothstep(-1.68,-.85,position.y);gl_Position=projectionMatrix*m;gl_PointSize=clamp(uSize*uBig*(1.+edge*face*.35)/-m.z,1.2,26.);}`,
  fragmentShader: `uniform vec3 uC;varying float a;void main(){gl_FragColor=vec4(mix(uC,vec3(1.),clamp(a-.5,0.,.6))*a,a);}` });
const dotSkin = skin(0.95, 1);
dotSkin.fragmentShader = `uniform vec3 uC;varying float a;void main(){float d=length(gl_PointCoord-.5)*2.;float k=a*smoothstep(1.,.15,d);gl_FragColor=vec4(mix(uC,vec3(1.),clamp(a-.5,0.,.6))*k,k);}`;
const geo = (list) => { const g = new T.BufferGeometry(); g.setAttribute("position", new T.BufferAttribute(new Float32Array(list.flatMap((v) => v.p)), 3)); g.setAttribute("n", new T.BufferAttribute(new Float32Array(list.flatMap((v) => v.n)), 3)); g.setAttribute("c", new T.BufferAttribute(new Float32Array(list.map((v) => v.c || 0)), 1)); return g; };
const add = (parent, obj) => { obj.frustumCulled = false; parent.add(obj); return obj; };

// Head units to map units. Longer front to back than wide, so that the brain sits inside the skull.
const root = new T.Group(), head = new T.Group(); root.add(head); B.scene.add(root);
root.position.set(5.6, -8, 0); root.rotation.y = Math.PI / 2; // the face looks toward the front of the brain (+x)
root.scale.set(58, 56, 70);
add(head, new T.Points(geo(points), dotSkin));
add(head, new T.Points(geo(knots.kept), (() => { const m = skin(1.15, 1.9); m.fragmentShader = dotSkin.fragmentShader; return m; })()));
add(head, new T.LineSegments(geo(net), skin(0.42, 1)));
add(head, new T.LineSegments(geo(profile), skin(0.8, 1)));
add(head, new T.Points(geo([-0.27, 0.27].map((x) => ({ p: [x, 0.09, 0.8], n: [0, 0, 1] }))), (() => { const m = skin(1.1, 4); m.fragmentShader = dotSkin.fragmentShader; return m; })()));

/* ---------- the dial: rings that always face the viewer, the head in their middle ---------- */
const dial = new T.Group(), DEG = Math.PI / 180, uDial = { value: 0 }; B.scene.add(dial); dial.position.set(5.6, 3, 0);
const flat = (make) => { // line pieces with a strength of their own
  const p = [], a = []; make((x, y, k) => { p.push(x, y, 0); a.push(k); });
  const g = new T.BufferGeometry(); g.setAttribute("position", new T.BufferAttribute(new Float32Array(p), 3)); g.setAttribute("a", new T.BufferAttribute(new Float32Array(a), 1));
  return add(dial, new T.LineSegments(g, new T.ShaderMaterial({ ...glow, uniforms: { uC: uni.uC, uDial }, vertexShader: "attribute float a;varying float v;void main(){v=a;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}",
    fragmentShader: "uniform vec3 uC;uniform float uDial;varying float v;void main(){float k=v*uDial;gl_FragColor=vec4(uC*k,k);}" })));
};
const on = (r, d) => [Math.cos(d * DEG) * r, Math.sin(d * DEG) * r];
const line = (put, r, from, to, k) => { for (let d = from; d < to; d += 1.5) { put(...on(r, d), k); put(...on(r, Math.min(to, d + 1.5)), k); } };
const band = (put, r, w, from, to, k) => { for (let q = 0; q <= w; q += 0.22) line(put, r + q, from, to, k); }; // a thick arc
{ const g = new T.BufferGeometry(); g.setAttribute("position", new T.BufferAttribute(new Float32Array(3), 3)); // the light behind the head
  add(dial, new T.Points(g, new T.ShaderMaterial({ ...glow, uniforms: { uC: uni.uC, uDial, uSize: uni.uSize }, vertexShader: "uniform float uSize;void main(){gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);gl_PointSize=min(1024.,uSize*560./gl_Position.w);}",
    fragmentShader: "uniform vec3 uC;uniform float uDial;void main(){float d=max(0.,1.-length(gl_PointCoord-.5)*2.);float k=d*d*.1*uDial;gl_FragColor=vec4(uC*k,k);}" }))); }
flat((put) => { line(put, 74, 0, 360, 0.3); line(put, 75.4, 0, 360, 0.16); for (const d of [0, 90, 180, 270]) { put(...on(70, d), 0.4); put(...on(93, d), 0.4); } });
const turning = [
  [flat((put) => { band(put, 78.6, 0.3, 8, 104, 0.6); band(put, 78.6, 0.3, 196, 262, 0.6); band(put, 78, 1.4, 150, 152, 0.8); }), 1],
  [flat((put) => { for (let i = 0; i < 90; i++) { const long = i % 9 === 0; put(...on(82.5, i * 4), long ? 0.75 : 0.3); put(...on(long ? 86.5 : 84.3, i * 4), long ? 0.75 : 0.3); } line(put, 81.7, 30, 330, 0.16); }), -0.45],
  [flat((put) => { band(put, 88.4, 0.5, 20, 92, 0.75); band(put, 88.4, 0.5, 222, 268, 0.45); line(put, 90, 96, 150, 0.6); }), -0.8],
  [flat((put) => { line(put, 88.4, 0, 360, 0.12); }), 0],
];

/* ---------- the floor: a grid that fades into the dark ---------- */
const floor = flat((put) => { const far = 330, step = 22, fade = (x, y) => 0.34 * Math.max(0, 1 - len(x, y) / far); for (let i = -far; i <= far; i += step) for (let j = -far; j < far; j += step) { put(i, j, fade(i, j)); put(i, j + step, fade(i, j + step)); put(j, i, fade(j, i)); put(j + step, i, fade(j + step, i)); } });
B.scene.add(floor); floor.rotation.x = -Math.PI / 2; floor.position.set(5.6, -98, 0);

/* ---------- life ---------- */
const MOOD = { idle: ["#5fe8cf", 0.085, 0.05], listening: ["#7fdcff", 0.2, 0.16], thinking: ["#a98bff", 0.55, 0.7], asking: ["#ffd34d", 0.12, 0.1] }; // colour, scan speed, ring speed
let mood = "idle", sweep = 0, spin = 0;
const want = new T.Color(), at = new T.Vector3(), side = new T.Vector3(), middle = new T.Vector3(0, 6, 0);
B.onFrame((now, dt, W) => {
  const [colour, scan, turn] = MOOD[mood], k = 1 - Math.exp(-dt * 4);
  // Full light while the brain sleeps; a faint outline once the files are lit, fainter while one of them is looked at.
  uni.uOn.value += (W[1] * (B.busy ? 0.12 : B.awake ? 0.45 : 1.5) - uni.uOn.value) * k;
  root.visible = uni.uOn.value > 0.01;
  uni.uC.value.lerp(want.set(colour), k);
  sweep = (sweep + dt * scan * 3) % 3.4; uni.uScan.value = calm ? -9 : 1.5 - sweep;
  uni.uSize.value = 0.5 * innerHeight * Math.min(devicePixelRatio || 1, 1.6);
  // The dial stays around the lit brain too, paler, and gives way when one file is looked at.
  uDial.value += (W[1] * (B.busy ? 0.16 : B.awake ? 0.5 : 1) - uDial.value) * k; dial.visible = floor.visible = uDial.value > 0.01;
  dial.quaternion.copy(B.cam.quaternion);
  if (!calm) { spin += dt * turn; turning.forEach(([ring, speed]) => (ring.rotation.z = spin * speed)); }
  head.scale.setScalar(mood === "listening" && !calm ? 1 + Math.sin(now / 240) * 0.008 : 1);
});

window.aetherHead = {
  set(state) { if (MOOD[state]) mood = state; },
  get state() { return mood; },
  // Is this screen point on the head? Only while the head is there to be clicked.
  hit(x, y) {
    if (!root.visible || B.state.shape !== 1) return false;
    at.copy(middle).project(B.cam); side.setFromMatrixColumn(B.cam.matrixWorld, 0).multiplyScalar(60).add(middle).project(B.cam);
    const cx = (at.x + 1) / 2 * innerWidth, cy = (1 - at.y) / 2 * innerHeight, r = Math.abs((side.x + 1) / 2 * innerWidth - cx);
    return Math.hypot((x - cx) / r, (y - cy) / (r * 0.95)) < 1;
  },
};
}
}
