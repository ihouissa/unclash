// Reads one floor of one trade. Parts whose shape is used a few times are written out in
// place ("baked"); shapes that repeat a lot stay single and are drawn many times.
type Head = { trade: string; floor: string; guids: string[]; arrays: Record<string, [string, number, number]> };
export type Chunk = {
  url: string; guids: string[];
  baked: { pos: Float32Array; id: Uint32Array; idx: Uint32Array } | null;
  many: { pos: Float32Array; idx: Uint32Array; mat: Float32Array; id: Uint32Array }[];
  box: number[];
};

self.onmessage = async (e: MessageEvent<{ url: string; base: number }>) => {
  const { url, base } = e.data;
  try {
    const res = await fetch(url);
    if (!res.ok) throw new Error(String(res.status));
    const buf = await res.arrayBuffer();
    const n = new DataView(buf).getUint32(0, true);
    const head: Head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n)));
    const at = 4 + n;
    const u = (k: string) => new Uint32Array(buf, at + head.arrays[k][1], head.arrays[k][2]);
    const fl = (k: string) => new Float32Array(buf, at + head.arrays[k][1], head.arrays[k][2]);
    const vo = u('vo'), fo = u('fo'), shape = u('shape'), mat = fl('mat'), v = fl('v'), f = u('f');
    const uses: number[][] = Array.from({ length: vo.length - 1 }, () => []);
    shape.forEach((s, i) => uses[s].push(i));
    const isMany = (s: number) => uses[s].length >= 6 && (fo[s + 1] - fo[s]) * uses[s].length > 6000;
    let nv = 0, nf = 0;
    uses.forEach((us, s) => { if (!isMany(s)) { nv += (vo[s + 1] - vo[s]) * us.length; nf += (fo[s + 1] - fo[s]) * us.length; } });
    const pos = new Float32Array(nv * 3), id = new Uint32Array(nv), idx = new Uint32Array(nf);
    const box = [1e9, 1e9, 1e9, -1e9, -1e9, -1e9];
    const many: Chunk['many'] = [];
    let pv = 0, pf = 0;
    uses.forEach((us, s) => {
      const a = vo[s], b = vo[s + 1], fa = fo[s], fb = fo[s + 1];
      const big = isMany(s), m4 = big ? new Float32Array(us.length * 16) : null;
      us.forEach((p, k) => {
        const m = mat.subarray(p * 12, p * 12 + 12);
        const start = pv;
        for (let i = a; i < b; i++) {
          const x = v[i * 3], y = v[i * 3 + 1], z = v[i * 3 + 2];
          const X = m[0] * x + m[1] * y + m[2] * z + m[3], Y = m[4] * x + m[5] * y + m[6] * z + m[7], Z = m[8] * x + m[9] * y + m[10] * z + m[11];
          if (X < box[0]) box[0] = X; if (Y < box[1]) box[1] = Y; if (Z < box[2]) box[2] = Z;
          if (X > box[3]) box[3] = X; if (Y > box[4]) box[4] = Y; if (Z > box[5]) box[5] = Z;
          if (!big) { pos[pv * 3] = X; pos[pv * 3 + 1] = Y; pos[pv * 3 + 2] = Z; id[pv++] = base + p; }
        }
        if (big) m4!.set([m[0], m[4], m[8], 0, m[1], m[5], m[9], 0, m[2], m[6], m[10], 0, m[3], m[7], m[11], 1], k * 16);
        else for (let i = fa; i < fb; i++) idx[pf++] = f[i] + start;
      });
      if (big) many.push({ pos: v.slice(a * 3, b * 3), idx: f.slice(fa, fb), mat: m4!, id: Uint32Array.from(us, p => base + p) });
    });
    const out: Chunk = { url, guids: head.guids, baked: nv ? { pos, id, idx } : null, many, box };
    const move = [pos.buffer, id.buffer, idx.buffer, ...many.flatMap(m => [m.pos.buffer, m.idx.buffer, m.mat.buffer, m.id.buffer])];
    (self as unknown as Worker).postMessage(out, [...new Set(move)] as Transferable[]);
  } catch (err) {
    (self as unknown as Worker).postMessage({ url, error: String(err) });
  }
};
