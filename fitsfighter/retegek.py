"""A kép szétválasztása csillagokra és csillagtalan rétegre, és a fényes magok tömörítése (HDR)."""
import cv2
import numpy as np

WEIGHTS = np.float32([0.3, 0.5, 0.2])


def _ellipse(d):
    d = int(d) | 1
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (d, d))


def _open(a, d):
    """Morfológiai nyitás; nagy mérethez kicsinyítve, hogy gyors maradjon."""
    if d <= 21:
        return cv2.morphologyEx(a, cv2.MORPH_OPEN, _ellipse(d))
    h, w = a.shape
    k = 2 if d <= 45 else 4
    s = cv2.resize(cv2.erode(a, np.ones((k, k), np.uint8)), (w // k, h // k), interpolation=cv2.INTER_AREA)
    s = cv2.morphologyEx(s, cv2.MORPH_OPEN, _ellipse(d / k))
    return np.minimum(cv2.resize(s, (w, h), interpolation=cv2.INTER_LINEAR), a)


def find_stars(lum, noise, fwhm, top=None):
    """Pontszerű források: (x, y, sugár). A csomók, ködfoltok és galaxismagok kiterjedtek, ezért kimaradnak."""
    sm = cv2.GaussianBlur(lum, (0, 0), max(0.6, fwhm / 2.355 * 0.6))
    sig = noise * 0.35
    near, far = sm - _open(sm, 2.6 * fwhm), sm - _open(sm, 8 * fwhm)
    peak = (sm >= cv2.dilate(sm, _ellipse(1.3 * fwhm))) & (far > 9 * sig)
    # pontszerűség: egy csillag fényének java elfér egy kis körben
    # (mérve: valódi csillagoknál 0,9 fölött, galaxismagoknál 0,6 körül)
    compact = near > 0.82 * far
    # telített, nagy csillag: a közepe lapos, ezért a kis kör nem elég, viszont magányosan áll ki a háttérből
    huge = (far > 0.93 * np.maximum(sm, 1e-12)) & (sm > 0.5 * top) if top else np.zeros(lum.shape, bool)
    ys, xs = np.nonzero(peak & (compact | huge))
    if not len(ys):
        return np.zeros((0, 3))
    amp = far[ys, xs] * 1.35
    beta = 3.0
    alpha = fwhm / (2 * np.sqrt(2 ** (1 / beta) - 1))
    r = alpha * np.sqrt(np.maximum((amp / (0.8 * noise)) ** (1 / beta) - 1, 0.6))
    return np.stack([xs, ys, np.clip(r, 1.15 * fwhm, 16 * fwhm)], 1)


def star_mask(shape, stars):
    m = np.zeros(shape, np.uint8)
    for x, y, r in stars:
        cv2.circle(m, (int(x), int(y)), int(np.ceil(r)), 1, -1)
    return m


def fill(img, mask):
    """A lyukak kitöltése a környezetből, durvától a finom felé haladva."""
    ok = (1 - mask).astype(np.float32)
    nums, dens = [img * ok[:, :, None]], [ok]
    while min(dens[-1].shape) > 8 and dens[-1].min() < 0.02:
        nums.append(cv2.pyrDown(nums[-1]))
        dens.append(cv2.pyrDown(dens[-1]))
    out = nums[-1] / np.maximum(dens[-1], 1e-3)[:, :, None]
    for n, d in zip(nums[-2::-1], dens[-2::-1]):
        up = cv2.pyrUp(out, dstsize=(d.shape[1], d.shape[0]))
        t = np.clip(d * 1.5, 0, 1)[:, :, None]
        out = up * (1 - t) + n / np.maximum(d, 1e-3)[:, :, None] * t
    soft = cv2.GaussianBlur(mask.astype(np.float32), (0, 0), 0.8)
    soft = np.maximum(soft, mask)[:, :, None]
    return img * (1 - soft) + out * soft


def _grain(shape, top):
    """Szemcse, amely csak a képen elfoglalt helytől függ, így a sávokban számolt kép is ugyanaz."""
    g = np.random.default_rng(7).normal(0, 1, (512, 512, 3)).astype(np.float32)
    g = cv2.GaussianBlur(np.tile(g, (2, 2, 1)), (0, 0), 0.7)[128:640, 128:640]
    g /= g.std()
    rows = (np.arange(shape[0]) + top) % 512
    return np.tile(g[rows], (1, shape[1] // 512 + 1, 1))[:, :shape[1]]


def _profile(img, valid, x, y, r):
    """Egy csillag fényudvarának lefutása a maszk szélétől az ötszöröséig: (sugarak, értékek csatornánként, darabszámok,
    a negyedek közti eltérés, vagyis mennyire egyenetlen a környék).
    Negyedenként mér, és a két sötétebb negyed átlagát veszi: a fényudvar körben ott van, egy galaxiskar nem."""
    h, w = valid.shape
    big = int(np.ceil(5 * r))
    a, b, c, d = max(0, y - big), min(h, y + big + 1), max(0, x - big), min(w, x + big + 1)
    dy, dx = np.mgrid[a - y:b - y, c - x:d - x].astype(np.float32)
    dist = np.hypot(dx, dy)
    edges = r * np.geomspace(1.0, 5.0, 12)
    ring = np.digitize(dist, edges)
    use = valid[a:b, c:d] & (ring > 0) & (ring < len(edges))
    cell = (ring[use] - 1) * 4 + (dx[use] > 0) * 2 + (dy[use] > 0)
    cut = img[a:b, c:d][use]
    order = np.argsort(cell, kind="stable")
    cell, cut = cell[order], cut[order]
    lum = cut @ WEIGHTS
    t, v, n, gap = [], [], [], []
    marks = np.searchsorted(cell, np.arange(4 * (len(edges) - 1) + 1))
    for k in range(len(edges) - 1):
        parts = [(marks[4 * k + q], marks[4 * k + q + 1]) for q in range(4)]
        parts = [(i, j) for i, j in parts if j - i >= 8]
        if len(parts) < 2:
            continue
        mids = [float(np.median(lum[i:j])) for i, j in parts]
        gap.append(max(mids) - min(mids))
        parts = [parts[q] for q in np.argsort(mids)[:2]]
        t.append(np.sqrt(edges[k] * edges[k + 1]))
        v.append(np.mean([np.median(cut[i:j], 0) for i, j in parts], 0))
        n.append(sum(j - i for i, j in parts))
    return np.array(t), np.array(v), np.array(n), float(np.median(gap)) if gap else 0.0


def remove_halos(img, stars, noise):
    """A fényes csillagok fényudvarának levonása. Az udvar messzebb ér, mint a kivágott korong, és nélküle gyűrű maradna.
    A lefutás hatványfüggvény; a háttér szintjét és lejtését külön illeszti, így a köd a csillag mögött megmarad.
    Visszaad: (kép, a csillagok a megnövelt sugarukkal)."""
    out, stars = img.copy(), stars.copy()
    if not len(stars):
        return out, stars
    free = star_mask(img.shape[:2], stars) == 0
    # csak az jön szóba, aminek a maszkja szélén még a zaj fölött van a fénye
    for i in np.argsort(-stars[:, 2]):
        x, y, r = int(stars[i, 0]), int(stars[i, 1]), stars[i, 2]
        t, v, n, gap = _profile(out, free, x, y, r)
        if len(t) < 7 or (v[0] - v[-1]) @ WEIGHTS < 0.5 * noise:
            continue
        lum, best = v @ WEIGHTS, None
        wt = 1 / np.hypot(noise * 1.5 / np.sqrt(n), 0.08 * np.maximum(lum - lum.min(), 0) + 0.03 * noise)
        for g in (2, 2.5, 3, 3.5, 4, 5):
            A = np.stack([np.ones(len(t)), t / r, (t / r) ** -g - 5.0 ** -g], 1)
            k = np.linalg.lstsq(A * wt[:, None], v * wt[:, None], rcond=None)[0]
            err = float((((A @ k - v) @ WEIGHTS * wt) ** 2).sum())
            if best is None or err < best[0]:
                best = err, g, np.maximum(k[2], 0)
        _, g, amp = best
        a0 = min(float(amp @ WEIGHTS), float(lum[0] - lum[len(lum) // 2:].min()))
        if a0 < max(0.4 * noise, 0.8 * gap):  # galaxison, ködben a környék egyenetlensége is udvarnak látszana
            continue
        big = int(np.ceil(5 * r))
        a, b, c, d = max(0, y - big), min(img.shape[0], y + big + 1), max(0, x - big), min(img.shape[1], x + big + 1)
        dy, dx = np.mgrid[a - y:b - y, c - x:d - x].astype(np.float32)
        q = np.hypot(dx, dy) / r
        # az udvar színe a csillagé, legfeljebb egy kicsit térhet el tőle
        own = np.median(img[a:b, c:d][(q > .6) & (q < .95)], 0) - v[len(v) // 2:].mean(0)
        own = np.maximum(own / max(float(own @ WEIGHTS), 1e-6), 0.1)
        amp = np.clip(amp / max(float(amp @ WEIGHTS), 1e-6), .7 * own, 1.4 * own)
        amp *= a0 / float(amp @ WEIGHTS)
        q = np.maximum(q, 0.9)
        out[a:b, c:d] -= (np.maximum(q ** -g - 5.0 ** -g, 0)[:, :, None] * amp).astype(np.float32)
        # ahol az udvar még erős, ott az egyenetlensége is látszana: odáig inkább kitöltés
        stars[i, 2] = r * np.clip((a0 / (5 * noise)) ** (1 / g), 1, 2)
    return out, stars


def split(img, meta, top=0):
    """(csillagtalan kép, maszk). A kettő különbsége a csillagréteg, tehát összeadva az eredeti jön vissza."""
    lum = img @ WEIGHTS
    noise = meta["zaj"] * 0.62
    clean, stars = remove_halos(img, find_stars(lum, noise, meta["fwhm"], meta["top"]), noise)
    mask = star_mask(lum.shape, stars)
    base = fill(clean, mask)
    # a csillag helyén a háttér ne legyen fényesebb az eredetinél, és legyen rajta a környezettel egyező szemcse
    base = np.where(mask[:, :, None] > 0, np.minimum(base, img + 1.5 * meta["zaj"]), base)
    base += _grain(img.shape, top) * np.float32(meta["zaj"] * 0.75) * mask[:, :, None]
    return base.astype(np.float32), mask


def star_layer(full, base):
    """A csillagok rétege a nyújtott képen: képernyős összeadással (1-(1-a)(1-b)) adja vissza az eredetit."""
    return np.minimum((full - base) / np.maximum(1 - base, 1e-3), 1)


def screen(base, stars):
    return 1 - (1 - base) * (1 - stars)


def shrink(layer, fwhm):
    """Visszafogott csillagok: kisebb átmérő, kisebb fényudvar; a legfényesebbek magja megmarad."""
    layer = np.maximum(layer, 0)
    t = layer.max(2)
    k = _ellipse(max(3, round(fwhm * 0.9)))
    small = cv2.GaussianBlur(cv2.erode(t, k), (0, 0), max(0.5, fwhm / 5))
    small = np.minimum(small * 1.15, t)
    return layer * (small / np.maximum(t, 1e-4))[:, :, None]


def star_colors(img, base, layer, meta):
    """A csillagok saját színükkel: a kiégett magot a csillag még nem telített részének színe tölti ki."""
    s = np.maximum(img - base, 0)
    lum = s @ WEIGHTS
    w = ((img.max(2) < 0.45 * meta["top"]) & (lum > 3 * meta["zaj"])).astype(np.float32)
    sig = max(1.5, meta["fwhm"] * 1.1)
    num = cv2.GaussianBlur(s * w[:, :, None], (0, 0), sig)
    den = cv2.GaussianBlur(lum * w, (0, 0), sig)
    c = np.where(den[:, :, None] > 1e-9, num / np.maximum(den, 1e-9)[:, :, None], 1)
    c = np.clip(c, 0.35, 2.6) ** 0.8
    c /= np.maximum(c @ WEIGHTS, 1e-3)[:, :, None]
    y = np.maximum(layer, 0) @ WEIGHTS
    out = y[:, :, None] * c
    # a túl erős csatorna helyett inkább halványítson, hogy a szín megmaradjon
    return out / np.maximum(out.max(2, keepdims=True), 1)


# ---- HDR ----

def _guided(a, r, eps):
    """Éltartó simítás."""
    box = lambda q: cv2.blur(q, (2 * r + 1, 2 * r + 1), borderType=cv2.BORDER_REFLECT_101)
    m = box(a)
    v = box(a * a) - m * m
    k = v / (v + eps)
    return box(k) * a + box(m - k * m)


def hdr_map(base, meta, level):
    """A fényes részek lassan változó fényessége logaritmusban, kis felbontáson. level: innentől tömörít (lineáris érték)."""
    lum = np.maximum(base @ WEIGHTS, 0) + 3 * meta["zaj"]
    ln = np.log(cv2.GaussianBlur(lum, (0, 0), 1.0))
    # a megmaradt csillagok és apró csomók ne számítsanak bele: körülöttük különben gyűrű lenne
    side = max(7, round(max(ln.shape) / 90))
    ln = cv2.GaussianBlur(cv2.morphologyEx(ln, cv2.MORPH_OPEN, _ellipse(side)), (0, 0), side / 4)
    r = max(6, round(max(ln.shape) / 45))
    b0 = float(np.log(level + 3 * meta["zaj"]))
    return _guided(ln, r, 0.12), b0


def hdr_gain(base, smooth, b0, meta, keep=0.32, detail=0.9):
    """Pixelenkénti szorzó: a mag fényessége közelebb kerül a környezetéhez, a benne lévő részlet erősödik."""
    ln = np.log(np.maximum(base @ WEIGHTS, 0) + 3 * meta["zaj"])
    over = np.maximum(smooth - b0, 0)
    t = np.clip(over / 0.7, 0, 1)
    fine = np.clip(cv2.GaussianBlur(ln, (0, 0), 0.8) - smooth, -0.8, 0.8)
    return np.exp(-(1 - keep) * over + detail * fine * t * t * (3 - 2 * t)).astype(np.float32)


# ---- sima háttér ----

def _sky(v):
    """A háttér szintje és szórása: a hisztogram csúcsa, és a csúcs alatti pixelek szórása."""
    lo, hi = np.percentile(v, (.5, 60))
    h, e = np.histogram(v, 200, (lo, hi + 1e-9))
    h = cv2.GaussianBlur(h.astype(np.float32)[None], (0, 0), 6)[0]
    m = e[int(h.argmax())] + (e[1] - e[0]) / 2
    d = v[v < m] - m
    return float(m), float(np.sqrt(np.mean(d * d))) + 1e-9 if len(d) else 1e-9


def _rough(y, soft, limit, n=48):
    """A helyi zaj a jellemzőhöz képest, legalább 1: a kép szélén kevesebb a fény, ott több kell a felismeréshez.
    limit fölött a galaxis vagy a köd szerkezete is ingadozásnak látszana, ezért ott 1."""
    h, w = (q // n for q in y.shape)
    if h < 2 or w < 2:
        return np.ones(y.shape, np.float32)
    tiles = lambda a: a[:h * n, :w * n].reshape(h, n, w, n).swapaxes(1, 2).reshape(h, w, -1)
    t, dark = np.median(np.abs(tiles(y - soft)), -1).astype(np.float32), np.median(tiles(soft), -1) < limit
    t = np.where(dark, t / max(float(np.median(t[dark])) if dark.any() else 1, 1e-9), 1).astype(np.float32)
    return np.maximum(cv2.resize(cv2.GaussianBlur(t, (0, 0), .7), y.shape[::-1], interpolation=cv2.INTER_LINEAR), 1)


def objects(base, empty, noise):
    """Mi tartozik galaxishoz vagy ködhöz, 0..1, kis felbontású csillagtalan képen. Több méretben keres:
    a finom a karok csomóit, a durva a halvány, nagy kiterjedésű részeket veszi észre."""
    y = base @ WEIGHTS
    out = np.zeros(y.shape, np.float32)
    ok = cv2.erode((~empty).astype(np.uint8), np.ones((9, 9), np.uint8)) > 0
    if ok.mean() < .1:
        return out + 1
    soft = cv2.GaussianBlur(y, (0, 0), 2)
    # valódi háttérnél a simított kép szórása a zaj tizede körül van; ha sokkal több, akkor köd tölti ki a képet
    if _sky(cv2.GaussianBlur(y, (0, 0), 10)[ok][::3])[1] > .35 * noise:
        return out + 1
    m, sd = _sky(soft[ok][::3])
    loc = _rough(y, cv2.GaussianBlur(y, (0, 0), 1.3), m + 4 * sd)
    wide = np.full(y.shape, -9, np.float32)
    for s, high in ((1.3, 8), (2.6, 6), (5, 5), (10, 4.5), (20, 4.5)):
        src = y if s < 4 else _open(soft, 2.6 * s)  # a nagy léptékből a csillagok maradéka kiesik
        m, sd = _sky(src[ok][::3])
        # a fényes részek ne szivárogjanak túl a saját szélükön
        g = cv2.GaussianBlur(np.minimum(src, m + 5 * sd), (0, 0), s)
        m, sd = _sky(g[ok][::3])
        q = (g - m) / (sd * loc)
        q[~ok] = 0
        n, lab = cv2.connectedComponents((q > 1.6).astype(np.uint8))
        keep = np.zeros(n, bool)
        keep[np.unique(lab[q > high])] = True
        keep[0] = False
        t = np.clip((q - 1.6) / 2.4, 0, 1) * keep[lab]
        out = np.maximum(out, t * t * (3 - 2 * t))
        if s >= 10:
            wide = np.maximum(wide, q)
    # A nagy tárgyak halvány, elmosódó széle: a közelükben kisebb jel is elég. Távolabb nem, mert ott a háttér
    # foltjai is ekkorák.
    n, lab, stat, _ = cv2.connectedComponentsWithStats((out > .5).astype(np.uint8))
    big = stat[:, cv2.CC_STAT_AREA] > max(400, .002 * y.size)
    big[0] = False
    if big.any():
        reach = .07 * max(y.shape)
        near = np.clip(1.3 - cv2.distanceTransform((~big[lab]).astype(np.uint8), cv2.DIST_L2, 5) / reach, 0, 1)
        t = np.clip((wide - .4) / 1.6, 0, 1)
        out = np.maximum(out, t * t * (3 - 2 * t) * near)
    return cv2.GaussianBlur(out, (0, 0), 1)


def blotches(base, objs, sigma=14):
    """A háttér foltjai (H, W, 3): az üres részek simítva, a galaxis alatt a környezetükből kiegészítve."""
    mask = cv2.dilate((objs > .05).astype(np.uint8), _ellipse(15))
    return cv2.GaussianBlur(fill(base, mask), (0, 0), sigma)
