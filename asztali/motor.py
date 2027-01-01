"""A Python-motor összerakása egy rendszerre: python motor.py mac|win|linux
A hivatalos önálló Pythonból (python-build-standalone) és a kész csomagokból áll, ezért bármelyik gépen elkészíthető."""
import glob
import os
import shutil
import subprocess
import sys
import tarfile

HERE = os.path.dirname(os.path.abspath(__file__))
CACHE = os.path.expanduser("~/Library/Caches/fitsfighter-epites")
WHAT = {
    "mac": ("aarch64-apple-darwin", "mac-arm64", ["macosx_15_0_arm64", "macosx_14_0_arm64", "macosx_13_0_arm64", "macosx_12_0_arm64", "macosx_11_0_arm64"]),
    "win": ("x86_64-pc-windows-msvc", "win-x64", ["win_amd64"]),
    "linux": ("x86_64-unknown-linux-gnu", "linux-x64", ["manylinux_2_28_x86_64", "manylinux_2_27_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64"]),
}
# a neurális hálók videokártyás futtatója: Windowson bármelyik DirectX 12-es kártyán, Macen az Apple gyorsítóján; Linuxon ugyanez a processzoron
RUNNER = {"mac": "onnxruntime==1.32.0", "win": "onnxruntime-directml==1.24.4", "linux": None}
SKIP = ("test", "tests", "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3", "__pycache__")


def main():
    triple, name, tags = WHAT[sys.argv[1]]
    out = os.path.join(HERE, "motor", name)
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    with tarfile.open(os.path.join(CACHE, "python", triple + ".tar.gz")) as t:
        # a share mappa terminálleírásai a Mac kis- és nagybetűt nem különböztető lemezén összeakadnak, és nem is kellenek
        t.extractall(out, [m for m in t.getmembers() if not m.name.startswith("python/share/")], filter="tar")
    root = os.path.join(out, "python")
    lib = os.path.join(root, "Lib") if name.startswith("win") else os.path.join(root, "lib", "python3.13")
    site = os.path.join(lib, "site-packages")
    for p in glob.glob(os.path.join(site, "*")):
        shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
    cmd = [sys.executable, "-m", "pip", "install", "-q", "--disable-pip-version-check", "--no-compile", "--only-binary=:all:", "--implementation", "cp",
           "--python-version", "3.13", "--target", site, "-r", os.path.join(HERE, "motor.txt"), *filter(None, [RUNNER[sys.argv[1]]])]
    subprocess.run(cmd + [q for t in tags for q in ("--platform", t)], check=True)
    for p in ("sympy", "mpmath", "isympy.py"):  # az ONNX Runtime csak a fejlesztői eszközeihez kéri, a futtatáshoz nem kell
        for q in glob.glob(os.path.join(site, p + "*")):
            shutil.rmtree(q) if os.path.isdir(q) else os.remove(q)
    shutil.rmtree(os.path.join(site, "bin"), ignore_errors=True)  # parancssori indítók: nem kellenek, és az építő gép mappája van bennük
    for base, dirs, _ in os.walk(root):
        for d in [d for d in dirs if d in SKIP and "numpy" not in base]:
            shutil.rmtree(os.path.join(base, d))
            dirs.remove(d)
    for p in ("include", "share", "tcl", os.path.join("lib", "pkgconfig"), "libs"):
        shutil.rmtree(os.path.join(root, p), ignore_errors=True)
    # rajzoló ablak nem kell; az opencv_videoio_ffmpeg viszont igen, azzal készül Windowson az összeadás videója
    for p in {*glob.glob(os.path.join(root, "lib", "*tcl*")), *glob.glob(os.path.join(root, "lib", "*tk*"))}:
        shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    shutil.copytree(os.path.join(HERE, "..", "fitsfighter"), os.path.join(out, "fitsfighter"), ignore=shutil.ignore_patterns("__pycache__", ".DS_Store"))
    stars = os.path.join(HERE, "..", "adat", "tycho2.npy")  # a git nem tárolja; készítése: python -m fitsfighter.katalogus <VizieR-fájlok mappája> adat/tycho2.npy
    if not os.path.isfile(stars):
        sys.exit("Hiányzik a csillagkatalógus: adat/tycho2.npy")
    os.makedirs(os.path.join(out, "katalogus"))
    shutil.copy2(stars, os.path.join(out, "katalogus"))
    shutil.copy2(os.path.join(HERE, "licencek", "tycho2.txt"), os.path.join(out, "katalogus", "LICENSE.txt"))
    if RUNNER[sys.argv[1]]:
        shutil.copy2(os.path.join(HERE, "licencek", "onnxruntime.txt"), os.path.join(site, "onnxruntime", "LICENSE.txt"))
    for dll in glob.glob(os.path.join(site, "**", "DirectML.dll"), recursive=True):
        shutil.copy2(os.path.join(HERE, "licencek", "directml.txt"), os.path.join(os.path.dirname(dll), "DirectML-LICENSE.txt"))
    size = sum(os.path.getsize(os.path.join(b, f)) for b, _, fs in os.walk(out) for f in fs if not os.path.islink(os.path.join(b, f)))
    print(f"{name}: {size / 1e6:.0f} MB")


main()
