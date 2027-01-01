"""Képek egymáshoz illesztése csillagok alapján, elforgatással együtt."""
import cv2
import numpy as np


def apply(H, pts):
    p = np.asarray(pts, np.float64)
    q = np.c_[p[:, :2], np.ones(len(p))] @ np.asarray(H, np.float64).T
    return q[:, :2] / q[:, 2:3]


def _pairs(pts):
    i, j = np.triu_indices(len(pts), 1)
    d = pts[j] - pts[i]
    return i, j, np.hypot(d[:, 0], d[:, 1]), np.arctan2(d[:, 1], d[:, 0])


def vote(cat, stars, tol=1.5):
    """Kezdeti illesztés becslés nélkül: azonos hosszúságú csillagpárok szavaznak a forgatásra és eltolásra."""
    a, b = np.asarray(stars[:45, :2], np.float64), np.asarray(cat[:260, :2], np.float64)
    if len(a) < 6 or len(b) < 6:
        return []
    ia, ja, la, ta = _pairs(a)
    ib, jb, lb, tb = _pairs(b)
    good = la > 60
    ia, ja, la, ta = ia[good], ja[good], la[good], ta[good]
    order = np.argsort(lb)
    lb, ib, jb, tb = lb[order], ib[order], jb[order], tb[order]
    lo, hi = np.searchsorted(lb, la - tol), np.searchsorted(lb, la + tol)
    cnt = hi - lo
    if cnt.sum() == 0:
        return []
    k = np.repeat(np.arange(len(la)), cnt)
    m = np.arange(cnt.sum()) - np.repeat(np.cumsum(cnt) - cnt, cnt) + np.repeat(lo, cnt)
    rot = np.r_[tb[m] - ta[k], tb[m] - ta[k] + np.pi]
    src = np.r_[a[ia[k]], a[ia[k]]]
    dst = np.r_[b[ib[m]], b[jb[m]]]
    rot = np.mod(rot, 2 * np.pi)
    c, s = np.cos(rot), np.sin(rot)
    tx = dst[:, 0] - (c * src[:, 0] - s * src[:, 1])
    ty = dst[:, 1] - (s * src[:, 0] + c * src[:, 1])
    best = []
    for shift in (0.0, 0.5):  # két eltolt rács, hogy a cellahatár ne vágja ketté a szavazatokat
        br = np.floor(rot / np.radians(0.6) + shift).astype(np.int64)
        bx, by = np.floor(tx / 14 + shift).astype(np.int64), np.floor(ty / 14 + shift).astype(np.int64)
        key = (br * 4001 + bx + 2000) * 8001 + by + 4000
        uniq, inv, num = np.unique(key, return_inverse=True, return_counts=True)
        for u in np.argsort(-num)[:4]:
            sel = inv == u
            r = np.arctan2(s[sel].mean(), c[sel].mean())
            H = np.eye(3)
            H[:2] = [[np.cos(r), -np.sin(r), np.median(tx[sel])], [np.sin(r), np.cos(r), np.median(ty[sel])]]
            best.append((int(num[u]), H))
    best.sort(key=lambda t: -t[0])
    return [H for _, H in best]


def nearest(cat, pts, radius):
    """Kölcsönösen legközelebbi párok: (katalógus index, csillag index)."""
    if not len(cat) or not len(pts):
        return np.zeros(0, int), np.zeros(0, int)
    d = ((cat[:, None, :2] - pts[None, :, :2]) ** 2).sum(2)
    j = d.argmin(1)
    i = np.arange(len(cat))
    ok = (d[i, j] < radius ** 2) & (d.argmin(0)[j] == i)
    return i[ok], j[ok]


def refine(cat, stars, H, radii=(12.0, 4.0, 2.0)):
    """A becslés finomítása az összes közös csillaggal. Visszaad: (H, párok, hiba) vagy None."""
    cat64 = np.asarray(cat, np.float64)
    for step, r in enumerate(radii):
        i, j = nearest(cat64, apply(H, stars), r)
        if len(i) < 8:
            return None
        src, dst = stars[j, :2].astype(np.float32), cat64[i, :2].astype(np.float32)
        if step == 0 or len(i) < 30:
            M, inl = cv2.estimateAffinePartial2D(src, dst, method=cv2.RANSAC, ransacReprojThreshold=2.0)
            if M is None:
                return None
            H = np.vstack([M, [0, 0, 1]])
        else:
            M, inl = cv2.findHomography(src, dst, cv2.RANSAC, 1.2)
            if M is None:
                return None
            H = M
    i, j = nearest(cat64, apply(H, stars), 1.5)
    if len(i) < 8:
        return None
    err = apply(H, stars[j]) - cat64[i, :2]
    scale = np.sqrt(abs(np.linalg.det(H[:2, :2])))
    if not 0.97 < scale < 1.03 or abs(H[2, 0]) > 1e-4 or abs(H[2, 1]) > 1e-4:
        return None
    return H, (i, j), float(np.sqrt((err ** 2).sum(1).mean()))


def solve(cat, stars, guess=None):
    need = max(10, min(25, int(0.2 * len(stars))))
    if guess is not None:
        got = refine(cat, stars, guess)
        if got and len(got[1][0]) >= need:
            return got
    best = None
    for H in vote(cat, stars):
        got = refine(cat, stars, H)
        if got and (best is None or len(got[1][0]) > len(best[1][0])):
            best = got
            if len(got[1][0]) >= 2 * need:
                break
    return best if best and len(best[1][0]) >= need else None
