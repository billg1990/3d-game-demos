"""Stage 3: procedural PBR tiles. Each part is a UV rectangle measured in metres, so patterns are written in real units.

A painter gets (u, v) in metres plus the visible extent `e` and returns albedo (sRGB 0..1), height (m), roughness, metal."""
import numpy as np
from scipy.ndimage import gaussian_filter, zoom


class Rng:
    def __init__(self, seed):
        self.g = np.random.default_rng(seed)

    def noise(self, shape, px, aspect=1.0, octaves=3, gain=0.5):
        """Smooth value noise, zero mean, about unit range; `px` = feature size in pixels."""
        out = np.zeros(shape); a = 1.0; tot = 0
        for _ in range(octaves):
            gy, gx = max(2, int(shape[0] / max(px / aspect, 1)) + 3), max(2, int(shape[1] / max(px * aspect, 1)) + 3)
            g = self.g.uniform(-1, 1, (min(gy, shape[0] + 3), min(gx, shape[1] + 3)))
            z = zoom(g, (shape[0] / (g.shape[0] - 1) * 1.02 + 0.02, shape[1] / (g.shape[1] - 1) * 1.02 + 0.02), order=3 if g.shape[0] > 3 and g.shape[1] > 3 else 1, mode="nearest", grid_mode=False)
            z = z[:shape[0], :shape[1]]
            z = np.pad(z, ((0, shape[0] - z.shape[0]), (0, shape[1] - z.shape[1])), mode="edge")
            out += a * z; tot += a; a *= gain; px = max(px / 2, 1)
        return out / tot


def ss(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def mix(a, b, m):
    return a + (b - a) * m[..., None]


def col(*c):
    return np.array(c, float)


STEEL, BRASS = col(.70, .725, .755), col(.80, .60, .28)
CRIMSON, GOLD = col(.62, .055, .085), col(.80, .58, .24)
LEATHER, LEATHER_D = col(.36, .215, .125), col(.215, .125, .08)


def edge_dist(u, v, e, ends=(True, True)):
    d = np.full(u.shape, 9.0)
    d = np.minimum(d, v - e["v0"]); d = np.minimum(d, e["v1"] - v)
    if not e["closed"]:
        d = np.minimum(d, u - e["u0"]); d = np.minimum(d, e["u1"] - u)
    return d


def steel(u, v, e, R, ppm, trim=0.0, rivets=0.0, only=None):
    s = u.shape
    brush = R.noise(s, 3, aspect=9, octaves=2); big = R.noise(s, 0.05 * ppm); mid = R.noise(s, 0.012 * ppm)
    a = np.ones(s + (3,)) * STEEL * (1 + 0.05 * big + 0.05 * brush)[..., None]
    a = mix(a, STEEL * [.62, .60, .60], ss(.0, 1.1, big + .4 * mid) * .38)
    h = 0.0006 * big + 0.00025 * mid + 0.00003 * brush
    ro = 0.36 + 0.07 * mid + 0.05 * brush + 0.10 * ss(.0, 1.0, big + .4 * mid)
    me = np.full(s, .92)
    # hammer scratches
    d = edge_dist(u, v, e) if only is None else (e["v1"] - v if only == "end" else v - e["v0"])
    if trim:
        m = ss(trim + .0008, trim - .0008, d)
        b = BRASS * (1 + 0.06 * big + 0.05 * brush)[..., None]
        a = mix(a, b, m); ro = ro * (1 - m) + (0.34 + 0.06 * mid) * m
        h = h + 0.0016 * m * np.clip(1 - ((d - trim / 2) / (trim / 2)) ** 2, 0, 1) ** .5
        g = np.exp(-((d - trim - .0012) / .0012) ** 2)
        a = a * (1 - .55 * g[..., None]); h -= .0008 * g
    if rivets:
        off = trim + rivets * .16 if trim else .010
        n = max(1, round((e["u1"] - e["u0"]) / rivets)); w = (e["u1"] - e["u0"]) / n
        uu = (u - e["u0"]) % w - w / 2
        for vv in (v - e["v0"] - off, e["v1"] - v - off):
            r = np.hypot(uu, vv) / .0045
            m = ss(1.1, .85, r)
            a = mix(a, BRASS * 1.05, m); h = np.where(r < 1, h + .0022 * np.sqrt(np.clip(1 - r * r, 0, 1)), h)
            a = a * (1 - .5 * np.exp(-((r - 1.25) / .22) ** 2))[..., None]
    return a, h, ro, me


def mail(u, v, e, R, ppm):
    p = .0105                                         # ring pitch
    s = u.shape
    def rings(uu, vv, tilt):
        x = (uu / p) % 1 - .5; y = (vv / (p * .82)) % 1 - .5
        r = np.hypot(x, y * .9); ring = np.exp(-((r - .40) / .105) ** 2)
        return ring, ring * (1 + tilt * x)
    r1, h1 = rings(u, v, .9); r2, h2 = rings(u + p / 2, v + p * .41, -.9)
    m = np.maximum(h1, h2); big = R.noise(s, .06 * ppm); n = R.noise(s, 3)
    a = mix(np.ones(s + (3,)) * col(.105, .105, .115), STEEL * .80 * np.ones(s + (3,)), np.clip(m, 0, 1) ** 1.3)
    a *= (1 + .12 * big + .06 * n)[..., None]
    return a, .0017 * m, .62 - .22 * np.clip(m, 0, 1), .15 + .70 * np.clip(m, 0, 1)


def leather(u, v, e, R, ppm, base=LEATHER, stitch=True):
    s = u.shape
    big = R.noise(s, .05 * ppm); grain = R.noise(s, .0035 * ppm, octaves=2); cr = R.noise(s, .02 * ppm, octaves=4)
    a = np.ones(s + (3,)) * base * (1 + .16 * big + .10 * grain)[..., None]
    c = np.exp(-(cr / .035) ** 2); a *= (1 - .22 * c)[..., None]
    h = .00025 * grain - .0004 * c
    d = edge_dist(u, v, e)
    wear = ss(.006, .0, d); a = mix(a, base * 1.55, wear * .55)
    if stitch:
        k = np.exp(-((d - .0065) / .0011) ** 2); dash = ss(.35, .5, np.abs(((u + v) / .008) % 1 - .5) * 2)
        a = mix(a, col(.62, .50, .34), k * dash * .8); h += .0006 * k * dash - .0007 * k * (1 - dash)
    return a, h, .66 + .1 * grain - .08 * wear, np.zeros(s)


def cloth(u, v, e, R, ppm, base=CRIMSON, hem=0.0, weave=.0022, strength=1.0):
    s = u.shape
    big = R.noise(s, .09 * ppm); n = R.noise(s, 4)
    w = np.sin(2 * np.pi * u / weave) * np.sin(2 * np.pi * v / weave)
    fold = R.noise(s, .035 * ppm, aspect=.35)
    a = np.ones(s + (3,)) * base * (1 + .14 * big + .05 * n + .10 * fold + .05 * w * strength)[..., None]
    h = .00018 * w * strength + .0010 * fold; ro = np.full(s, .86); me = np.zeros(s)
    if hem:
        d = edge_dist(u, v, dict(e, v0=-9)); m = ss(hem + .001, hem - .001, d) * ss(.003, .0045, d)
        tw = .5 + .5 * np.sin(2 * np.pi * (u + v) / .006)
        a = mix(a, GOLD * (.75 + .35 * tw)[..., None], m); h += .0009 * m * (.6 + .4 * tw); ro = ro - .3 * m; me = .55 * m
        k = np.exp(-((d - hem - .006) / .0012) ** 2); a = mix(a, GOLD * .9, k * .85); h += .0004 * k
    return a, h, ro, me


def gambeson(u, v, e, R, ppm):
    a, h, ro, me = cloth(u, v, e, R, ppm, base=col(.33, .285, .225), weave=.003)
    q = .034
    x = np.abs(((u + v) / q) % 1 - .5) * 2; y = np.abs(((u - v) / q) % 1 - .5) * 2
    puff = (1 - x ** 4) * (1 - y ** 4); seam = np.maximum(x, y)
    a = a * (.72 + .33 * puff)[..., None]; a *= (1 - .35 * ss(.93, 1, seam))[..., None]
    return a, h + .0042 * puff, ro, me


def plume(u, v, e, R, ppm):
    # loft runs along v (front to back), hairs run across it (u)
    s = u.shape
    hair = R.noise(s, 4, aspect=8, octaves=2); tuft = R.noise(s, .012 * ppm, aspect=5)
    a = np.ones(s + (3,)) * col(.66, .05, .075) * (1 + .30 * hair + .25 * tuft)[..., None]
    w = e["u1"] - e["u0"]; k = np.abs((u - e["u0"]) / w * 2 - 1)     # 1 at the base, 0 at the tip
    a *= (1.12 - .62 * k ** 2)[..., None]
    return a, .0009 * hair + .0016 * tuft, np.full(s, .72), np.zeros(s)


def beard(u, v, e, R, ppm):
    s = u.shape
    wob = u + .0016 * np.sin(v * 140) + .0012 * R.noise(s, .01 * ppm)
    f = np.sin(2 * np.pi * wob / .0052) * .5 + .5; f2 = np.sin(2 * np.pi * wob / .0019 + 3 * R.noise(s, .01 * ppm)) * .5 + .5
    n = R.noise(s, 3, aspect=.12, octaves=2)
    a = np.ones(s + (3,)) * col(.36, .205, .105) * (.62 + .42 * f + .18 * f2 + .20 * n)[..., None]
    return a, .0016 * f + .0006 * f2, np.full(s, .74), np.zeros(s)


def tile(mat, part, shape, ppm, seed):
    h, w = shape
    u = (np.arange(w) + .5) / ppm; v = (np.arange(h) + .5) / ppm
    u, v = np.meshgrid(u, v); R = Rng(seed); e = part.edge
    if mat == "steel": return steel(u, v, e, R, ppm, trim=.012)
    if mat == "steel_trim": return steel(u, v, e, R, ppm, trim=.0105)
    if mat == "steel_rivet": return steel(u, v, e, R, ppm, rivets=.055)
    if mat == "helm": return steel(u, v, e, R, ppm, trim=.015, only="end")
    if mat == "brass":
        a, hh, ro, me = steel(u, v, e, R, ppm); return a / STEEL * BRASS, hh, ro - .02, me
    if mat == "mail": return mail(u, v, e, R, ppm)
    if mat == "leather": return leather(u, v, e, R, ppm, stitch=part.edge["v0"] > 0)
    if mat == "belt": return leather(u, v, e, R, ppm, base=LEATHER_D)
    if mat == "sole": return leather(u, v, e, R, ppm, base=col(.12, .085, .065), stitch=False)
    if mat == "gambeson": return gambeson(u, v, e, R, ppm)
    if mat == "wool": return cloth(u, v, e, R, ppm, base=col(.205, .20, .215), weave=.003, strength=1.6)
    if mat == "tabard": return cloth(u, v, e, R, ppm, hem=.012)
    if mat == "scarf": return cloth(u, v, e, R, ppm, base=CRIMSON * .97, weave=.003, strength=1.8)
    if mat == "plume": return plume(u, v, e, R, ppm)
    if mat == "beard": return beard(u, v, e, R, ppm)
    raise KeyError(mat)


def pack(sizes, atlas, gap):
    """Shelf packing of rectangles; returns (scale px per metre, [(x, y, w, h, rotated)])."""
    def attempt(ppm):
        it = []
        for i, (w, h) in enumerate(sizes):
            W, H = int(np.ceil(w * ppm)), int(np.ceil(h * ppm)); rot = H > W
            it.append((i, max(W, H), min(W, H), rot))
        it.sort(key=lambda t: (-t[2], t[0]))
        free = [(gap, gap, atlas - 2 * gap, atlas - 2 * gap)]; out = [None] * len(sizes)
        for i, W, H, rot in it:                                       # guillotine, best short side fit
            best = None
            for k, (x, y, fw, fh) in enumerate(free):
                for r2, (a, b) in enumerate(((W, H), (H, W))):
                    if a + gap <= fw and b + gap <= fh:
                        sc = min(fw - a, fh - b)
                        if best is None or sc < best[0]:
                            best = (sc, k, r2, a, b)
            if best is None:
                return None
            _, k, r2, a, b = best; x, y, fw, fh = free.pop(k)
            out[i] = (x, y, a, b, rot ^ bool(r2)); a += gap; b += gap
            if fw - a < fh - b:
                free += [(x + a, y, fw - a, b), (x, y + b, fw, fh - b)]
            else:
                free += [(x + a, y, fw - a, fh), (x, y + b, a, fh - b)]
        return out
    lo, hi = 100, 4000; res = None
    while hi - lo > 4:
        m = (lo + hi) / 2; o = attempt(m)
        if o: res = (m, o); lo = m
        else: hi = m
    return res


def normal_from_height(h, ppm):
    """OpenGL (+Y up) normal in tile space where v runs along image rows (glTF: v down)."""
    gy, gx = np.gradient(h * ppm)
    n = np.stack([-gx, gy, np.ones_like(h)], -1)
    return n / np.linalg.norm(n, axis=-1, keepdims=True)
