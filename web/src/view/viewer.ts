import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import type { Focus, Option, Trade } from '../types';
import type { Chunk } from './loader.worker';

const TEX = 512;                       // 512 x 512 = 262,144 parts
const VERT = /* glsl */`
precision highp float; precision highp int; precision highp usampler2D;
uniform usampler2D state;
#ifdef MANY
in uint pid;
#else
in uint pid;
#endif
flat out uvec4 vState; flat out uint vId; out vec3 vWorld; out float vDepth;
void main() {
  vId = pid;
  vState = texelFetch(state, ivec2(int(pid) % ${TEX}, int(pid) / ${TEX}), 0);
#ifdef MANY
  vec4 w = instanceMatrix * vec4(position, 1.0);
#else
  vec4 w = vec4(position, 1.0);
#endif
  vWorld = w.xyz;
  vec4 mv = viewMatrix * w;
  vDepth = -mv.z;
  gl_Position = vState.r == 0u ? vec4(2.0, 2.0, 2.0, 1.0) : projectionMatrix * mv;
}`;
const FRAG = /* glsl */`
precision highp float; precision highp int;
uniform vec3 colors[8]; uniform vec3 bg; uniform float fade; uniform vec3 clipLo; uniform vec3 clipHi; uniform bool picking; uniform float dark; uniform vec3 focusAt;
flat in uvec4 vState; flat in uint vId; in vec3 vWorld; in float vDepth;
out vec4 outColor;
void main() {
  if (any(lessThan(vWorld, clipLo)) || any(greaterThan(vWorld, clipHi))) discard;
  if (picking) { uint i = vId + 1u; outColor = vec4(float(i & 255u), float((i >> 8) & 255u), float((i >> 16) & 255u), 255.0) / 255.0; return; }
  vec3 n = cross(dFdx(vWorld), dFdy(vWorld));
  n = dot(n, n) > 1e-20 ? normalize(n) : vec3(0.0, 0.0, 1.0);
  vec3 eye = normalize(cameraPosition - vWorld);
  if (dot(n, eye) < 0.0) n = -n;
  float sky = 0.5 + 0.5 * n.z, sun = max(dot(n, normalize(vec3(-0.45, -0.6, 0.66))), 0.0);
  float light = mix(0.52 + 0.26 * sky + 0.34 * sun, 0.34 + 0.26 * sky + 0.42 * sun, dark);
  vec3 c = colors[vState.g] * light;
  if (vState.b > 0u) c = mix(c, vec3(1.0), 0.35);
  float haze = clamp((vDepth - 110.0) / 500.0, 0.0, 0.3);
  float away = clamp(distance(vWorld, focusAt) / 9.0, 0.0, 1.0);
  c = mix(c, bg, fade > 0.0 ? fade * mix(0.86, 1.0, away) : haze);
  outColor = vec4(c, 1.0);
}`;

// Draws thin lines where the surface turns or stops, and soft shade in corners, from depth alone.
const EDGE = /* glsl */`
precision highp float;
uniform sampler2D color; uniform highp sampler2D depth; uniform vec2 px; uniform float near; uniform float far; uniform vec3 ink; uniform float amount; uniform vec2 fov;
in vec2 vUv; out vec4 outColor;
float z(vec2 uv) { float d = texture(depth, uv).r; return near * far / (far - d * (far - near)); }
void main() {
  vec4 c = texture(color, vUv);
  float m = z(vUv);
  if (m < far * 0.98) {
    // On a flat face 1/z is linear on the screen, so its second difference is zero.
    float i = 1.0 / m, l = 1.0 / z(vUv - vec2(px.x, 0.0)), r = 1.0 / z(vUv + vec2(px.x, 0.0)), u = 1.0 / z(vUv + vec2(0.0, px.y)), d = 1.0 / z(vUv - vec2(0.0, px.y));
    float bend = max(abs(l + r - 2.0 * i), abs(u + d - 2.0 * i)) * m;
    float line = smoothstep(0.0012, 0.006, bend) * exp(-m / 260.0);
    float shade = 0.0;
    vec2 reach = vec2(0.55) / (m * fov);
    for (int k = 0; k < 8; k++) {
      float a = float(k) * 0.785 + fract(sin(dot(gl_FragCoord.xy, vec2(12.99, 78.23))) * 437.5) * 0.785;
      vec2 o = vec2(cos(a), sin(a)) * reach * (0.35 + 0.65 * fract(float(k) * 0.618));
      float s = m - z(vUv + o) , t = m - z(vUv - o);
      shade += clamp((s + t) * 2.2, 0.0, 1.0) * smoothstep(1.6, 0.4, abs(s)) * smoothstep(1.6, 0.4, abs(t));
    }
    c.rgb = mix(c.rgb, ink, (line * 0.55 + shade / 8.0 * 0.4) * amount);
  }
  vec3 k = clamp(c.rgb, 0.0, 1.0);
  outColor = vec4(mix(k * 12.92, 1.055 * pow(k, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, k)), 1.0);
}`;

export type Label = { key: string; at: THREE.Vector3; text: string; trade?: string; kind: 'part' | 'clash' | 'ghost' };
type Item = { trade: string; floor: string; url: string; bytes: number; base: number; count: number; box: THREE.Box3; state: 'none' | 'loading' | 'ready'; group: THREE.Group; guids: string[] };

export class Viewer {
  scene = new THREE.Scene();
  focusScene = new THREE.Scene();
  camera = new THREE.PerspectiveCamera(50, 1, 0.05, 900);
  renderer: THREE.WebGLRenderer;
  controls: OrbitControls;
  onLabels: (l: { key: string; x: number; y: number; show: boolean }[]) => void = () => {};
  onProgress: (done: number, total: number) => void = () => {};
  onPick: (hit: { trade: string; guid: string; x: number; y: number } | null) => void = () => {};
  labels: Label[] = [];
  private items: Item[] = [];
  private data = new Uint8Array(TEX * TEX * 4);
  private tex = new THREE.DataTexture(this.data, TEX, TEX, THREE.RGBAIntegerFormat, THREE.UnsignedByteType);
  private uni = {
    state: { value: this.tex }, colors: { value: Array.from({ length: 8 }, () => new THREE.Vector3(.5, .5, .5)) }, bg: { value: new THREE.Vector3() }, fade: { value: 0 },
    clipLo: { value: new THREE.Vector3(-1e6, -1e6, -1e6) }, clipHi: { value: new THREE.Vector3(1e6, 1e6, 1e6) }, picking: { value: false }, dark: { value: 0 }, focusAt: { value: new THREE.Vector3() },
  };
  private mat: Record<'baked' | 'many', THREE.ShaderMaterial>;
  private workers: Worker[] = [];
  private queue: Item[] = [];
  private busy = new Map<Worker, Item>();
  private dirty = true;
  private raf = 0;
  private background = new THREE.Color();
  private fly: null | { t0: number; ms: number; from: [THREE.Vector3, THREE.Vector3]; to: [THREE.Vector3, THREE.Vector3] } = null;
  private trades: Trade[] = [];
  private view = { trades: {} as Record<string, boolean>, floor: null as string | null, focused: false, isolate: false };
  private focusData: Focus | null = null;
  private css = getComputedStyle(document.documentElement);
  private target = new THREE.WebGLRenderTarget(4, 4, { samples: 4, type: THREE.HalfFloatType, depthTexture: new THREE.DepthTexture(4, 4, THREE.UnsignedIntType) });
  private post = {
    color: { value: this.target.texture }, depth: { value: this.target.depthTexture }, px: { value: new THREE.Vector2() }, near: { value: 0.1 }, far: { value: 900 }, ink: { value: new THREE.Color() }, amount: { value: 1 }, fov: { value: new THREE.Vector2() },
  };
  private quad: THREE.Mesh = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, uniforms: this.post, fragmentShader: EDGE, depthTest: false, depthWrite: false,
    vertexShader: 'out vec2 vUv; void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }' }));
  private pickTarget = new THREE.WebGLRenderTarget(1, 1);

  constructor(private el: HTMLElement, private small: boolean) {
    this.renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.autoClear = false;
    el.appendChild(this.renderer.domElement);
    this.renderer.domElement.tabIndex = 0;
    this.renderer.domElement.setAttribute('aria-label', '3D model. Drag to turn, scroll to zoom, right-drag to move.');
    this.camera.up.set(0, 0, 1);
    this.quad.frustumCulled = false;
    this.tex.internalFormat = 'RGBA8UI';
    this.tex.needsUpdate = true;
    const make = (defines: Record<string, string>) => new THREE.ShaderMaterial({ vertexShader: VERT, fragmentShader: FRAG, uniforms: this.uni, defines, glslVersion: THREE.GLSL3, side: THREE.DoubleSide });
    this.mat = { baked: make({}), many: make({ MANY: '' }) };
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.zoomToCursor = true;
    this.controls.enableDamping = false;
    this.controls.addEventListener('change', () => this.draw());
    this.controls.addEventListener('start', () => { this.fly = null; this.last = null; });
    this.renderer.domElement.addEventListener('wheel', () => { this.last = null; }, { passive: true });
    new ResizeObserver(() => this.resize()).observe(el);
    for (let i = 0; i < (small ? 1 : 3); i++) {
      const w = new Worker(new URL('./loader.worker.ts', import.meta.url), { type: 'module' });
      w.onmessage = e => this.loaded(w, e.data);
      this.workers.push(w);
    }
    let down = [0, 0];
    const c = this.renderer.domElement;
    c.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; });
    c.addEventListener('pointerup', e => { if (e.button === 0 && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 4) this.pick(e); });
    this.theme();
    const loop = (t: number) => { this.raf = requestAnimationFrame(loop); this.step(t); };
    this.raf = requestAnimationFrame(loop);
  }

  dispose() { cancelAnimationFrame(this.raf); this.workers.forEach(w => w.terminate()); this.renderer.dispose(); this.renderer.domElement.remove(); }
  draw() { this.dirty = true; }

  /** Our own colours (trades, clash, scene) first, then the family's (ink, raised). */
  color(name: string) { return new THREE.Color(this.css.getPropertyValue(`--c-${name}`).trim() || this.css.getPropertyValue(`--fam-${name}`).trim() || '#888888'); }

  theme() {
    this.css = getComputedStyle(document.documentElement);
    const v = (c: THREE.Color) => new THREE.Vector3(c.r, c.g, c.b);
    this.trades.forEach((t, i) => { this.uni.colors.value[i].copy(v(this.color(t.id))); });
    const bg = this.color('scene');
    this.uni.bg.value.copy(v(bg));
    this.uni.dark.value = bg.getHSL({ h: 0, s: 0, l: 0 }).l < 0.3 ? 1 : 0;
    this.background = bg;
    this.post.ink.value.copy(this.uni.dark.value ? new THREE.Color(0x020504) : this.color('ink'));
    if (this.focusData) this.focus(this.focusData, this.option, false);
    if (this.marks.length) this.setMarks(this.marks.map(m => ({ ...m, at: m.at.toArray() })));
    this.draw();
  }

  // model ------------------------------------------------------------------
  setModel(trades: Trade[]) {
    this.items.forEach(i => this.drop(i));
    this.trades = trades;
    this.items = [];
    this.queue = [];
    this.busy.clear();
    this.data.fill(0);
    let base = 0;
    trades.forEach((t, ti) => t.pack.floors.forEach(f => {
      const item: Item = { trade: t.id, floor: f.floor, url: `/api/model/${t.id}/${t.pack.key}/${f.file}`, bytes: f.bytes, base, count: f.parts, state: 'none', group: new THREE.Group(), guids: [],
        box: new THREE.Box3(new THREE.Vector3(...f.lo), new THREE.Vector3(...f.hi)) };
      for (let i = 0; i < f.parts; i++) { this.data[(base + i) * 4] = 1; this.data[(base + i) * 4 + 1] = ti; }
      base += f.parts;
      this.scene.add(item.group);
      this.items.push(item);
    }));
    this.tex.needsUpdate = true;
    this.theme();
  }

  private drop(i: Item) { i.group.traverse(o => { if (o instanceof THREE.Mesh) o.geometry.dispose(); }); this.scene.remove(i.group); }

  setView(trades: Record<string, boolean>, floor: string | null, focused: boolean, isolate: boolean, focusFloor: string | null) {
    this.view = { trades, floor, focused, isolate };
    for (const i of this.items) {
      i.group.visible = !!trades[i.trade] && !(isolate && focused) && (!floor || i.floor === floor);
    }
    const near = focusFloor ?? floor;
    const order = [...new Set([...this.items].sort((a, b) => a.box.min.z - b.box.min.z).map(i => i.floor))];
    const close = (f: string) => !near || Math.abs(order.indexOf(f) - order.indexOf(near)) <= 1;
    // A phone loads the frame of the building, then only the floors near the problem.
    this.queue = this.items.filter(i => i.state === 'none' && i.group.visible && (!this.small || i.trade === 'str' || (near !== null && close(i.floor))))
      .sort((a, b) => Number(b.floor === near) - Number(a.floor === near) || Number(b.trade === 'str') - Number(a.trade === 'str') || a.bytes - b.bytes);
    this.feed();
    this.fade();
  }

  private fade() {
    const on = this.view.focused && this.focusData;
    this.uni.fade.value = on ? 1 : 0;
    const big = 1e6;
    if (on) {
      const f = this.focusData!, r = 7;
      this.uni.clipLo.value.set(f.lo[0] - r, f.lo[1] - r, f.lo[2] - r);
      this.uni.clipHi.value.set(f.hi[0] + r, f.hi[1] + r, f.hi[2] + r);
      this.uni.focusAt.value.set((f.lo[0] + f.hi[0]) / 2, (f.lo[1] + f.hi[1]) / 2, (f.lo[2] + f.hi[2]) / 2);
    } else { this.uni.clipLo.value.setScalar(-big); this.uni.clipHi.value.setScalar(big); }
    this.draw();
  }

  private feed() {
    for (const w of this.workers) {
      if (this.busy.has(w)) continue;
      const i = this.queue.shift();
      if (!i) break;
      i.state = 'loading';
      this.busy.set(w, i);
      w.postMessage({ url: i.url, base: i.base });
    }
    const want = this.items.filter(i => i.state === 'ready' || i.state === 'loading' || this.queue.includes(i));
    this.onProgress(want.filter(i => i.state === 'ready').reduce((s, i) => s + i.bytes, 0), want.reduce((s, i) => s + i.bytes, 0));
  }

  private loaded(w: Worker, c: Chunk & { error?: string }) {
    const i = this.busy.get(w);
    this.busy.delete(w);
    if (i && i.url === c.url && !c.error) {
      i.state = 'ready';
      i.guids = c.guids;
      const add = (o: THREE.Mesh) => { o.frustumCulled = true; o.matrixAutoUpdate = false; i.group.add(o); };
      const box = new THREE.Box3(new THREE.Vector3(...c.box.slice(0, 3)), new THREE.Vector3(...c.box.slice(3)));
      const sphere = box.getBoundingSphere(new THREE.Sphere());
      if (c.baked) {
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(c.baked.pos, 3));
        const id = new THREE.BufferAttribute(c.baked.id, 1); id.gpuType = THREE.IntType; g.setAttribute('pid', id);
        g.setIndex(new THREE.BufferAttribute(c.baked.idx, 1));
        g.boundingSphere = sphere;
        add(new THREE.Mesh(g, this.mat.baked));
      }
      for (const m of c.many) {
        const g = new THREE.BufferGeometry();
        g.setAttribute('position', new THREE.BufferAttribute(m.pos, 3));
        g.setIndex(new THREE.BufferAttribute(m.idx, 1));
        const id = new THREE.InstancedBufferAttribute(m.id, 1); id.gpuType = THREE.IntType; g.setAttribute('pid', id);
        const mesh = new THREE.InstancedMesh(g, this.mat.many, m.id.length);
        mesh.instanceMatrix = new THREE.InstancedBufferAttribute(m.mat, 16);
        mesh.boundingSphere = sphere;
        add(mesh);
      }
      this.draw();
    } else if (i) i.state = 'none';
    this.feed();
  }

  // markers: one dot for each open problem, larger when it matters more ------
  private marks: { id: string; at: THREE.Vector3; n: number }[] = [];
  private dots: THREE.Points | null = null;
  onMark: (id: string) => void = () => {};
  setMarks(m: { id: string; at: number[]; n: number }[]) {
    this.marks = m.map(x => ({ id: x.id, n: x.n, at: new THREE.Vector3(...(x.at as [number, number, number])) }));
    if (this.dots) { this.dots.geometry.dispose(); (this.dots.material as THREE.Material).dispose(); }
    const g = new THREE.BufferGeometry().setFromPoints(this.marks.map(x => x.at));
    g.setAttribute('n', new THREE.Float32BufferAttribute(this.marks.map(x => x.n), 1));
    this.dots = new THREE.Points(g, new THREE.ShaderMaterial({ transparent: true, depthTest: false, uniforms: { c: { value: this.color('clash') }, e: { value: this.color('raised') }, k: { value: this.renderer.getPixelRatio() }, s: { value: this.small ? 0.7 : 1 } },
      vertexShader: 'attribute float n; uniform float k, s; varying float r; void main() { gl_Position = projectionMatrix * viewMatrix * vec4(position, 1.0); r = (3.0 + n * 1.2) * k * s; gl_PointSize = r * 2.0; }',
      fragmentShader: 'uniform vec3 c, e; varying float r; void main() { float d = length(gl_PointCoord - 0.5) * 2.0 * r; if (d > r) discard; gl_FragColor = vec4(mix(c, e, smoothstep(r - 2.2, r - 1.2, d)), 1.0); \n#include <colorspace_fragment>\n }' }));
    this.dots.frustumCulled = false;
    if (!this.view.focused) this.draw();
  }

  // focus --------------------------------------------------------------------
  private option: Option | null = null;
  private edges(g: THREE.BufferGeometry, color: THREE.Color, dashed = false, opacity = 1) {
    const e = new THREE.EdgesGeometry(g, 28);
    const m = dashed ? new THREE.LineDashedMaterial({ color, dashSize: 0.05, gapSize: 0.035, depthTest: false }) : new THREE.LineBasicMaterial({ color, transparent: true, opacity });
    const l = new THREE.LineSegments(e, m);
    if (dashed) { l.computeLineDistances(); l.renderOrder = 5; }
    return l;
  }
  private geo(m: { v: number[]; f: number[] }) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(m.v, 3));
    g.setIndex(m.f);
    const flat = g.toNonIndexed();
    flat.computeVertexNormals();
    return flat;
  }

  focus(f: Focus | null, option: Option | null, fly = true) {
    this.focusScene.traverse(o => { const m = o as THREE.Mesh; m.geometry?.dispose(); (m.material as THREE.Material | undefined)?.dispose?.(); });
    this.focusScene.clear();
    this.focusData = f;
    this.option = option;
    this.labels = [];
    if (f) {
      const ink = this.color('ink'), dark = this.uni.dark.value > 0;
      this.focusScene.add(new THREE.HemisphereLight(0xffffff, dark ? 0x55605d : 0xb9c4c1, 2.1));
      const sun = new THREE.DirectionalLight(0xffffff, 1.5);
      sun.position.set(-4, -6, 7);
      this.focusScene.add(sun);
      for (const p of f.parts) {
        if (!p.v.length) continue;
        const g = this.geo(p), host = p.side === 'a';
        this.focusScene.add(new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: this.color(p.trade), side: THREE.DoubleSide, transparent: host, opacity: host ? 0.42 : 1, depthWrite: !host, polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1 })));
        this.focusScene.add(this.edges(g, ink, false, host ? 0.75 : 0.4));
      }
      const clash = this.color('clash');
      for (const o of f.overlaps) {
        const g = this.geo(o);
        const m = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ color: clash, emissive: clash, emissiveIntensity: 0.35, depthTest: false, transparent: true, opacity: 0.9, side: THREE.FrontSide }));
        m.renderOrder = 3;
        const e = this.edges(g, ink);
        (e.material as THREE.LineBasicMaterial).depthTest = false;
        e.renderOrder = 4;
        this.focusScene.add(m, e);
      }
      const big = f.overlaps[0];
      if (big) this.labels.push({ key: 'clash', kind: 'clash', at: new THREE.Vector3((big.lo[0] + big.hi[0]) / 2, (big.lo[1] + big.hi[1]) / 2, big.hi[2]), text: `${big.depth_mm} mm overlap` });
      const hit = this.labels[0]?.at ?? new THREE.Vector3((f.lo[0] + f.hi[0]) / 2, (f.lo[1] + f.hi[1]) / 2, (f.lo[2] + f.hi[2]) / 2);
      for (const side of ['a', 'b'] as const) {
        // The first part of each side belongs to the deepest overlap. Put its tag at the end that is further from it.
        const p = f.parts.find(q => q.side === side && q.v.length);
        if (!p) continue;
        const b = new THREE.Box3().setFromArray(p.v), z = b.getSize(new THREE.Vector3());
        const at = { p, b, long: z.x >= z.y && z.x >= z.z ? 'x' : z.y >= z.z ? 'y' : 'z' } as const;
        const c = at.b.getCenter(new THREE.Vector3()), m = at.long, lo = at.b.min[m], hi = at.b.max[m];
        const far = Math.abs(hi - hit[m]) > Math.abs(lo - hit[m]) ? 1 : -1;
        c[m] = hit[m] + far * Math.min(1.3, Math.max(0.35, Math.abs((far > 0 ? hi : lo) - hit[m]) * 0.7));
        this.labels.push({ key: side, kind: 'part', at: c, trade: at.p.trade, text: at.p.what });
      }
      if (option) this.ghost(f, option);
      if (fly) this.flyTo(f.lo, f.hi);
    }
    this.fade();
  }

  private ghost(f: Focus, o: Option) {
    const ink = this.color('ghost');
    const add = (g: THREE.BufferGeometry, v = [0, 0, 0]) => {
      const m = new THREE.Mesh(g, new THREE.MeshBasicMaterial({ color: ink, transparent: true, opacity: 0.1, depthWrite: false, side: THREE.DoubleSide }));
      const e = this.edges(g, ink, true);
      for (const x of [m, e]) { x.position.set(v[0], v[1], v[2]); this.focusScene.add(x); }
    };
    if (o.action === 'move') {
      for (const id of o.parts ?? []) if (f.ghosts[id]) add(this.geo(f.ghosts[id]), o.vector);
      const p = f.parts.find(q => o.parts?.includes(q.guid) && q.v.length), v = o.vector!;
      if (p) {
        const b = new THREE.Vector3((f.lo[0] + f.hi[0]) / 2, (f.lo[1] + f.hi[1]) / 2, (f.lo[2] + f.hi[2]) / 2), d = new THREE.Vector3(...(v as [number, number, number]));
        const a = new THREE.ArrowHelper(d.clone().normalize(), b, d.length(), ink, Math.min(0.12, d.length() * 0.4), 0.07);
        a.traverse(x => { const m = (x as THREE.Mesh).material as THREE.Material | undefined; if (m) m.depthTest = false; x.renderOrder = 6; });
        this.focusScene.add(a);
        this.labels.push({ key: 'ghost', kind: 'ghost', at: b.clone().add(d), text: `Proposed: ${o.distance_mm} mm ${o.direction}` });
      }
    } else for (const [n, it] of o.items.entries()) {
      const [lo, hi] = it.box, org = this.origin;
      const s = [0, 1, 2].map(i => hi[i] - lo[i] + 0.004);
      const at = [0, 1, 2].map(i => (hi[i] + lo[i]) / 2 - org[i]);
      const mid = [0, 1, 2].map(i => (f.lo[i] + f.hi[i]) / 2);
      if (Math.max(...at.map((x, i) => Math.abs(x - mid[i]))) > 9) continue;
      add(new THREE.BoxGeometry(s[0], s[1], s[2]).translate(at[0], at[1], at[2]));
      if (n === 0 || it.clashes.includes(f.overlaps[0]?.clash)) {
        this.labels = this.labels.filter(l => l.key !== 'ghost');
        this.labels.push({ key: 'ghost', kind: 'ghost', at: new THREE.Vector3(at[0] + s[0] / 2, at[1] + s[1] / 2, at[2] - s[2] / 2), text: `Proposed: ${it.size_mm[0]} x ${it.size_mm[1]} mm` });
      }
    }
  }
  origin = [0, 0, 0];

  // Panels float on the model. The middle of the picture is the middle of the part that they leave free.
  private pad = [0, 0, 0, 0];
  private padTo = [0, 0, 0, 0];
  private padT = 0;
  /** Covered pixels: left, right, top, bottom. */
  cover(p: number[]) {
    if (p.every((x, i) => Math.abs(x - this.padTo[i]) < 1)) return;
    this.padTo = p;
    this.refit();
    this.padT = performance.now();
    if (matchMedia('(prefers-reduced-motion: reduce)').matches || !this.moved) this.pad = p;
    this.draw();
  }
  private moved = false;
  private free() {
    const w = this.el.clientWidth || 1, h = this.el.clientHeight || 1, [l, r, t, b] = this.padTo;
    return { w: Math.max(120, w - l - r), h: Math.max(120, h - t - b), W: w, H: h };
  }
  private shift() { return [(this.pad[1] - this.pad[0]) / 2, (this.pad[3] - this.pad[2]) / 2]; }
  private aim() { const [x, y] = this.shift(); if (x || y) this.camera.setViewOffset(this.el.clientWidth, this.el.clientHeight, x, y, this.el.clientWidth, this.el.clientHeight); else this.camera.clearViewOffset(); }

  // camera ---------------------------------------------------------------------
  private last: null | (() => void) = null;
  /** The free space changed. Frame the same thing again, unless the person has moved the view since. */
  refit() { this.last?.(); }
  flyTo(lo: number[], hi: number[], wide = false) {
    this.last = () => this.flyTo(lo, hi, wide);
    const c = new THREE.Vector3((lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, (lo[2] + hi[2]) / 2);
    const size = Math.hypot(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2]);
    this.moved = true;
    const { w, h, H } = this.free(), tall = Math.min(1, w / H, h / H);
    const r = Math.max(2.9, size * 1.25 + 1.6) / tall;
    const dir = wide ? new THREE.Vector3(-0.62, -0.72, 0.42) : new THREE.Vector3(-0.55, -0.72, 0.46);
    dir.normalize();
    let far = r;
    if (wide) {
      const right = new THREE.Vector3().crossVectors(this.camera.up, dir).normalize(), up = new THREE.Vector3().crossVectors(dir, right), t = Math.tan(this.camera.fov * Math.PI / 360) * 0.94;
      far = 0;
      for (let i = 0; i < 8; i++) {
        const p = new THREE.Vector3(i & 1 ? hi[0] : lo[0], i & 2 ? hi[1] : lo[1], i & 4 ? hi[2] : lo[2]).sub(c);
        far = Math.max(far, p.dot(dir) + Math.max(Math.abs(p.dot(right)) / (t * w / H), Math.abs(p.dot(up)) / (t * h / H)));
      }
    }
    const to: [THREE.Vector3, THREE.Vector3] = [c.clone().add(dir.multiplyScalar(far)), c];
    const ms = matchMedia('(prefers-reduced-motion: reduce)').matches ? 0 : 700;
    this.fly = { t0: performance.now(), ms, from: [this.camera.position.clone(), this.controls.target.clone()], to };
    this.draw();
  }
  home(now = false) {
    this.last = null;
    this.resize();
    const b = new THREE.Box3();
    this.items.filter(i => i.group.visible && i.trade !== 'arc').forEach(i => b.union(i.box));
    if (b.isEmpty()) return;
    this.flyTo(b.min.toArray(), b.max.toArray(), true);
    if (now && this.fly) this.fly.ms = 0;
  }

  private resize() {
    const w = this.el.clientWidth, h = this.el.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h);
    const k = this.renderer.getPixelRatio();
    this.target.setSize(w * k, h * k);
    this.post.px.value.set(1 / (w * k), 1 / (h * k));
    const other = Math.abs(this.camera.aspect - w / h) > 0.01;
    this.camera.aspect = w / h;
    this.camera.updateProjectionMatrix();
    if (other) this.refit();
    this.draw();
  }

  private step(t: number) {
    if (this.fly) {
      const f = this.fly, k = f.ms ? Math.min(1, Math.max(0, (t - f.t0) / f.ms)) : 1, e = 1 - Math.pow(1 - k, 3);
      this.camera.position.lerpVectors(f.from[0], f.to[0], e);
      this.controls.target.lerpVectors(f.from[1], f.to[1], e);
      if (k >= 1) this.fly = null;
      this.controls.update();
      this.dirty = true;
    }
    if (this.pad !== this.padTo) {
      const k = Math.min(1, Math.max(0, (t - this.padT) / 220));
      this.pad = k >= 1 ? this.padTo : this.pad.map((x, i) => x + (this.padTo[i] - x) * k);
      this.dirty = true;
    }
    if (!this.dirty) return;
    this.dirty = false;
    this.render();
    const w = this.el.clientWidth, h = this.el.clientHeight, p = new THREE.Vector3();
    this.onLabels(this.labels.map(l => { p.copy(l.at).project(this.camera); return { key: l.key, x: (p.x + 1) / 2 * w, y: (1 - p.y) / 2 * h, show: p.z < 1 && Math.abs(p.x) < 1 && Math.abs(p.y) < 1 }; }));
  }
  private render() {
    const away = this.camera.position.distanceTo(this.controls.target), cam = this.camera;
    cam.near = Math.max(0.05, away / 120);
    cam.far = Math.max(400, away * 4);
    this.aim(); // it also updates the projection
    const t = Math.tan(cam.fov * Math.PI / 360) * 2;
    this.post.near.value = cam.near; this.post.far.value = cam.far; this.post.fov.value.set(t * cam.aspect, t); this.post.amount.value = this.view.focused ? 0.45 : 1;
    this.renderer.setRenderTarget(this.target);
    this.renderer.setClearColor(this.background, 1); // set again here: the renderer converts it for the current target
    this.renderer.clear();
    this.renderer.render(this.scene, this.camera);
    this.renderer.setRenderTarget(null);
    this.renderer.clear();
    this.renderer.render(this.quad, this.camera);
    if (this.dots && !this.view.focused) this.renderer.render(this.dots, this.camera);
    if (this.focusData && this.view.focused) { this.renderer.clearDepth(); this.renderer.render(this.focusScene, this.camera); }
  }

  picture(): Promise<Blob | null> {
    const pad = this.pad;
    this.pad = [0, 0, 0, 0]; // the picture has no panels
    this.render();
    this.pad = pad;
    this.dirty = true;
    const src = this.renderer.domElement, c = document.createElement('canvas'), k = Math.min(1, 960 / src.width);
    c.width = src.width * k; c.height = src.height * k;
    c.getContext('2d')!.drawImage(src, 0, 0, c.width, c.height);
    return new Promise(r => c.toBlob(r, 'image/png'));
  }

  private pick(e: PointerEvent) {
    const r = this.renderer.domElement.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
    if (!this.view.focused) {
      const p = new THREE.Vector3();
      const near = this.marks.map(m => { p.copy(m.at).project(this.camera); return { m, d: Math.hypot((p.x + 1) / 2 * r.width - x, (1 - p.y) / 2 * r.height - y) - m.n }; }).sort((a, b) => a.d - b.d)[0];
      if (near && near.d < (e.pointerType === 'touch' ? 18 : 7)) return this.onMark(near.m.id);
    }
    const [ox, oy] = this.shift();
    this.camera.setViewOffset(r.width, r.height, x + ox, y + oy, 1, 1);
    this.uni.picking.value = true;
    this.renderer.setRenderTarget(this.pickTarget);
    this.renderer.setClearColor(0, 0);
    this.renderer.clear();
    this.renderer.render(this.scene, this.camera);
    const px = new Uint8Array(4);
    this.renderer.readRenderTargetPixels(this.pickTarget, 0, 0, 1, 1, px);
    this.renderer.setRenderTarget(null);
    this.uni.picking.value = false;
    this.aim();
    this.draw();
    const id = px[0] + px[1] * 256 + px[2] * 65536 - 1;
    const it = id >= 0 ? this.items.find(i => id >= i.base && id < i.base + i.count) : undefined;
    this.onPick(it ? { trade: it.trade, guid: it.guids[id - it.base], x, y } : null);
  }
}
