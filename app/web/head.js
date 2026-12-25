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
const points = grid.flat().filter(Boolean), rings = [], ribs = [], profile = [];
grid.forEach((row, r) => { if (r % 4 === 0) row.forEach((v, c) => { const w = row[(c + 1) % COLS]; if (v && w) rings.push(v, w); }); });
for (let c = 0; c < COLS; c += 16) for (let r = 0; r + 1 < ROWS; r++) if (grid[r][c] && grid[r + 1][c]) ribs.push(grid[r][c], grid[r + 1][c]);
for (const c of [0, COLS / 2]) for (let r = 0; r + 1 < ROWS; r++) if (grid[r][c] && grid[r + 1][c]) profile.push(grid[r][c], grid[r + 1][c]); // forehead, nose, lips, chin

/* ---------- drawing ---------- */
const uni = { uC: { value: new T.Color("#5c9dff") }, uOn: { value: 0 }, uScan: { value: -9 }, uSize: { value: 450 } };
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
const root = new T.Group(), head = new T.Group(), halo = new T.Group(); root.add(head, halo); B.scene.add(root);
root.position.set(5.6, -8, 0); root.rotation.y = Math.PI / 2; // the face looks toward the front of the brain (+x)
root.scale.set(58, 56, 70); halo.position.y = 0.2;
add(head, new T.Points(geo(points), dotSkin));
add(head, new T.LineSegments(geo(rings), skin(0.17, 1)));
add(head, new T.LineSegments(geo(ribs), skin(0.09, 1)));
add(head, new T.LineSegments(geo(profile), skin(0.8, 1)));
add(head, new T.Points(geo([-0.27, 0.27].map((x) => ({ p: [x, 0.09, 0.8], n: [0, 0, 1] }))), (() => { const m = skin(1.1, 4); m.fragmentShader = dotSkin.fragmentShader; return m; })()));
[[1.2, 0.22, 0.1], [1.34, -0.16, -0.06]].forEach(([radius, tilt, lean], k) => {
  const ring = [], n = 220;
  for (let i = 0; i < n; i++) { if ((i + k * 5) % 23 > 15 - k * 3) continue; for (const j of [i, i + 1]) { const a = j / n * Math.PI * 2; ring.push({ p: [Math.cos(a) * radius, -0.75, Math.sin(a) * radius], n: [0, 1, 0] }); } }
  const holder = new T.Group(); holder.rotation.set(tilt, 0, lean); add(holder, new T.LineSegments(geo(ring), skin(1 - k * 0.35, 1))); halo.add(holder);
});

/* ---------- life ---------- */
const MOOD = { idle: ["#5c9dff", 0.085, 0.06], listening: ["#62e8ff", 0.2, 0.16], thinking: ["#a98bff", 0.55, 0.7], asking: ["#ffd34d", 0.12, 0.1] }; // colour, scan speed, ring speed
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
  halo.visible = mood !== "idle"; // the rings turn only while something is happening
  if (!calm) { spin += dt * turn; halo.children.forEach((h, i) => (h.rotation.y = spin * (i % 2 ? -1 : 1) * (1 + i * 0.35))); }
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
