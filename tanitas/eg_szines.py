"""Színes égboltkép-kivágások a csillagleszedő háló tanításához: galaxisok az SDSS i, r, g képeiből, ködök az IPHAS Hα, r, i képeiből.
python eg_szines.py kimenet. Ugyanazok az égi helyek, mint az eg_letolt.py-ban; a mérésre szánt galaxisok nincsenek köztük."""
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from eg_letolt import GALAXIES, NEBULAE, STEPS, cut, ned

BANDS = dict(g=[f"CDS/P/SDSS9/{b}" for b in "irg"], k=[f"CDS/P/IPHAS/DR2/{b}" for b in ("halpha", "r", "i")])


def job(a):
    kind, name, out = a
    path = os.path.join(out, f"{kind}-{name}")
    if os.path.exists(path + ".npy"):
        return True
    err = "nincs kép"
    for _ in range(3):
        try:
            if kind == "g":
                ra, dec = ned(name)
            else:
                (ra, dec), (a, b) = NEBULAE[name[:-2]], STEPS[int(name[-1])]
                ra, dec = ra + a / np.cos(np.radians(dec)), dec + b
            got = []
            for i, hips in enumerate(BANDS[kind]):
                if not cut(hips, ra, dec, f"{path}.{i}"):
                    return False
                got.append(np.load(f"{path}.{i}.npy"))
                os.remove(f"{path}.{i}.npy")
            np.save(path + ".npy", np.stack(got, 2))
            return True
        except (OSError, ValueError, KeyError, TypeError) as e:
            err = f"{type(e).__name__}: {e}"
    print(name, err[:120], flush=True)
    return False


if __name__ == "__main__":
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    jobs = [("g", n, out) for n in GALAXIES] + [("k", f"{n}_{i}", out) for n in NEBULAE for i in range(len(STEPS)) if i < 3 or n not in ("m27", "ngc1931", "buborek")]
    with ThreadPoolExecutor(6) as ex:
        ok = list(ex.map(job, jobs))
    n = sum(q[0] == "g" for q in jobs)
    print(sum(ok[:n]), "galaxis,", sum(ok[n:]), "köd,", round(sum(os.path.getsize(os.path.join(out, f)) for f in os.listdir(out)) / 1e6), "MB")
