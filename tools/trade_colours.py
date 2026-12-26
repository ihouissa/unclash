"""Find or check trade colours that stay apart for normal, protan, deutan and tritan sight.
check: trade_colours.py     search and write: trade_colours.py --search"""
import json, sys
import numpy as np
F = "web/design.tokens.json"
NAMES = ["str", "arc", "mech", "plumb", "sprinkle", "elec", "fire", "clash"]
# Machado 2009, full strength
SIGHT = np.array([np.eye(3), [[.152286, 1.052583, -.204868], [.114503, .786281, .099216], [-.003882, -.048116, 1.051998]],
                  [[.367322, .860646, -.227968], [.280085, .672501, .047413], [-.011820, .042940, .968881]],
                  [[1.255528, -.076749, -.178779], [-.078411, .930809, .147602], [.004733, .691367, .303900]]])
A = np.array([[.4122214708, .5363325363, .0514459929], [.2119034982, .6806995451, .1073969566], [.0883024619, .2817188376, .6299787005]])
B = np.array([[.2104542553, .793617785, -.0040720468], [1.9779984951, -2.428592205, .4505937099], [.0259040371, .7827717662, -.808675766]])
lin = lambda h: np.array([(lambda c: c / 12.92 if c <= .04045 else ((c + .055) / 1.055) ** 2.4)(int(h[i:i + 2], 16) / 255) for i in (1, 3, 5)])
lab = lambda c: np.cbrt(np.clip(c, 0, 1) @ A.T) @ B.T * 100
def from_lch(l, c, h):
    q = np.linalg.solve(B, np.array([l, c * np.cos(np.radians(h)), c * np.sin(np.radians(h))]) / 100) ** 3
    return np.linalg.solve(A, q)
def hexa(c): return "#" + "".join(f"{round(255 * (x * 12.92 if x <= .0031308 else 1.055 * x ** (1 / 2.4) - .055)):02x}" for x in np.clip(c, 0, 1))
def score(cs):
    x = np.stack([lab(cs @ m.T) for m in SIGHT]); d = np.linalg.norm(x[:, :, None] - x[:, None], axis=-1)
    i, j = np.triu_indices(len(cs), 1); return d[:, i, j]
def report(t):
    for th in ("light", "dark"):
        d = score(np.array([lin(t[th][n]["$value"]) for n in NAMES])); i, j = np.triu_indices(len(NAMES), 1)
        for k, s in enumerate(("normal", "protan", "deutan", "tritan")):
            m = d[k].argmin(); print(f"{th:5} {s:6} closest pair {d[k].min():5.1f}  {NAMES[i[m]]} and {NAMES[j[m]]}")
# family limits: lightness, chroma, hue (OKLCH)
BOX = dict(light=dict(str=((55, 74), (0, 2), (170, 190)), arc=((74, 86), (2, 5), (75, 95)), mech=((40, 62), (10, 17), (240, 262)), plumb=((58, 80), (9, 14), (165, 190)),
                      sprinkle=((60, 76), (13, 18), (48, 68)), elec=((82, 92), (13, 18), (98, 108)), fire=((28, 45), (8, 17), (290, 312)), clash=((48, 58), (18, 24), (354, 366))),
           dark=dict(str=((55, 74), (0, 2), (170, 190)), arc=((40, 60), (2, 5), (70, 95)), mech=((50, 70), (11, 17), (240, 262)), plumb=((70, 88), (9, 15), (165, 190)),
                     sprinkle=((66, 78), (13, 17), (50, 70)), elec=((87, 95), (13, 18), (98, 110)), fire=((42, 60), (11, 19), (290, 312)), clash=((62, 72), (18, 24), (354, 366))))
t = json.load(open(F)); col = t["color"]
if "--search" in sys.argv:
    r = np.random.default_rng(3)
    for th in ("light", "dark"):
        lo, hi = (np.array([[b[k] for b in BOX[th][n]] for n in NAMES], float) for k in (0, 1)); bg = lin(col[th]["bg"]["$value"])
        def val(p):
            cs = np.array([from_lch(*q) for q in p])
            if cs.min() < -.002 or cs.max() > 1.002: return -1
            return min(score(cs).min(), 1.0 * np.linalg.norm(lab(cs) - lab(bg), axis=1).min())
        best, bv = None, -1
        for _ in range(12):
            p = lo + (hi - lo) * r.random(lo.shape); v = val(p)
            for k in range(4000):
                q = np.clip(p + r.normal(0, .12, lo.shape) * (hi - lo) * (r.random(lo.shape) < .25), lo, hi); w = val(q)
                if w > v: p, v = q, w
            if v > bv: best, bv = p, v
        for n, q in zip(NAMES, best): col[th][n]["$value"] = hexa(from_lch(*q))
        print(th, round(bv, 1), {n: col[th][n]["$value"] for n in NAMES})
    json.dump(t, open(F, "w"), indent=2)
report(col)
