"""A FITSFighter logója: srégen kettévágott M 51, bal fent a nyers, szürke kép, jobb lent a kidolgozott, színes.
Két rajz készül: a részletes az asztali ikonhoz, és egy vastagabb karú, egyszerű a böngészőfülhöz és a kis ikonokhoz.

python eszkozok/logo.py                          → asztali/ikon/logo.svg és fitsfighter/web/logo.svg
cd asztali && npx electron ../eszkozok/logo.js   → icon.png, icon.ico, icon.icns (ez Macen)"""
import math
import random
from pathlib import Path

ROOT = Path(__file__).parent.parent


def smooth(pts):
    """Zárt görbe a pontokon át: Catmull–Rom-görbe köbös Bézier-szakaszokkal."""
    n, d = len(pts), f"M{pts[0][0]:.0f} {pts[0][1]:.0f}"
    for i in range(n):
        p0, p1, p2, p3 = pts[i - 1], pts[i], pts[(i + 1) % n], pts[(i + 2) % n]
        d += "C" + " ".join(f"{v:.0f}" for v in (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6, p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6, *p2))
    return d + "Z"


class Arm:
    """Logaritmikus spirálkar."""

    def __init__(self, start, turn=390, r0=62, r1=400):
        self.a, self.t, self.r0 = math.radians(start), math.radians(turn), r0
        self.b = math.log(r1 / r0) / self.t

    def at(self, q, off=0):
        r, th = self.r0 * math.exp(self.b * self.t * q) + off, self.a + self.t * q
        return r * math.cos(th), r * math.sin(th)

    def shape(self, width, a=0.0, b=1.0, off=0.0, n=22):
        half = lambda q: width * (.35 + .65 * q ** .9) * math.sin(math.pi * ((q - a) / (b - a)) ** .55) ** .7 if a < q < b else 0
        steps = [a + (b - a) * i / n for i in range(n + 1)]
        return smooth([self.at(q, off * (.3 + .7 * q) + half(q)) for q in steps] + [self.at(q, off * (.3 + .7 * q) - half(q)) for q in steps[::-1]][1:-1])


ARMS = Arm(38), Arm(218)
COLOR = dict(id="c", outer="#2f56c8", mid="#6f9bff", inner="#e6efff", dust="#2a1210", blue="#ffffff", pink="#ff5fa8", glow=("#ffc27a", "#9a6ad8", "#2f56c8"), core=("#fff8e0", "#ffcf70", "#ff8a3c"), mate=("#ffd98f", "#f08a3e"))
GRAY = dict(id="g", outer="#6a6d6c", mid="#858887", inner="#a3a6a5", dust="#4a4d4c", blue="#acafae", pink="#9a9d9c", glow=("#9a9d9c", "#7c7f7e", "#6a6d6c"), core=("#d6d8d7", "#b4b7b6", "#8a8d8c"), mate=("#bfc2c1", "#8e9190"))


def galaxy(c):
    out = f'<circle r="395" fill="url(#{c["id"]}disc)"/>'
    for width, a, b, off, fill, opacity in ((104, 0, 1, 0, c["outer"], .5), (64, .02, .97, 8, c["mid"], .8), (30, .05, .92, 16, c["inner"], .9), (13, .12, .88, -46, c["dust"], .75)):
        out += "".join(f'<path d="{arm.shape(width, a, b, off)}" fill="{fill}" opacity="{opacity}"/>' for arm in ARMS)
    r = random.Random(11)
    for arm in ARMS:  # csillagbölcsők a karokban
        for i in range(13):
            q = .3 + .62 * i / 12 + r.uniform(-.015, .015)
            x, y = arm.at(q, r.uniform(-8, 26))
            out += f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r.uniform(7, 15) * (.6 + .6 * q):.0f}" fill="{c["pink"] if i % 3 == 1 else c["blue"]}"/>'
    return out + f'<circle r="118" fill="url(#{c["id"]}core)"/><ellipse cx="-165" cy="-408" rx="105" ry="88" fill="url(#{c["id"]}mate)"/>'


def fades(c):
    fade = lambda name, stops: f'<radialGradient id="{c["id"]}{name}">' + "".join(f'<stop offset="{at}" stop-color="{k}" stop-opacity="{o}"/>' for at, k, o in stops) + "</radialGradient>"
    (g1, g2, g3), (k1, k2, k3), (t1, t2) = c["glow"], c["core"], c["mate"]
    return fade("disc", ((0, g1, .9), (.35, g2, .5), (.75, g3, .28), (1, g3, 0))) + fade("core", ((0, k1, 1), (.28, k1, 1), (.55, k2, .9), (1, k3, 0))) + fade("mate", ((0, k1, 1), (.25, t1, 1), (.6, t2, .75), (1, t2, 0)))


def split(left, right, line, color, defs=""):
    """Lekerekített négyzet, srégen kettévágva."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024"><defs><clipPath id="sq"><rect width="1024" height="1024" rx="226"/></clipPath><clipPath id="ul"><path d="M0 0H1024L0 1024Z"/></clipPath>'
            f'<clipPath id="lr"><path d="M1024 0V1024H0Z"/></clipPath>{defs}</defs><g clip-path="url(#sq)"><g clip-path="url(#ul)">{left}</g><g clip-path="url(#lr)">{right}</g><path d="M-20 1044L1044 -20" stroke="{color}" stroke-width="{line}"/></g></svg>')


def big():
    r, place = random.Random(2), '<g transform="translate(545 575) rotate(-4) scale(1.02)">'
    grain = "".join(f'<rect x="{r.uniform(0, 1010):.0f}" y="{r.uniform(0, 1010):.0f}" width="{(w := r.choice((7, 9, 11)))}" height="{w}" fill="{r.choice(("#3b3e3d", "#484b4a", "#2c2f2e", "#1b1e1d"))}"/>' for _ in range(900))
    r, stars = random.Random(4), ""
    while stars.count("<") < 26:
        x, y = r.uniform(40, 984), r.uniform(40, 984)
        if math.hypot(x - 540, y - 560) > 430:
            stars += f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{r.uniform(3, 8):.1f}" fill="{r.choice(("#fff", "#bcd2ff", "#ffd9a8"))}"/>'
    return split(f'<rect width="1024" height="1024" fill="#242726"/>{grain}{place}{galaxy(GRAY)}</g>', f'<rect width="1024" height="1024" fill="#05070c"/>{stars}{place}{galaxy(COLOR)}</g>', 20, "#aeb6b4", fades(COLOR) + fades(GRAY))


def small():
    def side(sky, outer, inner, core):
        arms = "".join(f'<path d="{arm.shape(w, a, b, off, 14)}" fill="{f}"/>' for w, a, b, off, f in ((78, 0, 1, 0, outer), (34, .05, .93, 10, inner)) for arm in ARMS)
        return f'<rect width="1024" height="1024" fill="{sky}"/><g transform="translate(520 528) scale(1.12)">{arms}<circle r="112" fill="{core}"/></g>'
    return split(side("#4a4e4c", "#8b908e", "#b5b9b7", "#e2e4e3"), side("#05070c", "#3f6df0", "#cfe0ff", "#ffd27a"), 44, "#dfe4e2")


if __name__ == "__main__":
    for path, text in ((ROOT / "asztali" / "ikon" / "logo.svg", big()), (ROOT / "fitsfighter" / "web" / "logo.svg", small())):
        path.write_text(text + "\n", encoding="utf-8")
        print(path.relative_to(ROOT), len(text))
