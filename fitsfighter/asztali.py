"""Az asztali program így indítja a weboldalt és a feldolgozót: python -m fitsfighter.asztali web|feldolgozo
Leállítás: az indító ablak lezárja a bemenetet. Ez akkor is megtörténik, ha az ablak összeomlik, így nem marad árva folyamat."""
import os
import signal
import sys
import threading


def watch(grace):
    """Ha a bemenet lezárul, szól a főszálnak; ha az nem áll le időben, kilép."""
    try:
        while os.read(0, 4096):
            pass
    except OSError:
        pass
    signal.raise_signal(signal.SIGINT)
    timer = threading.Timer(grace, os._exit, (0,))
    timer.daemon = True
    timer.start()


def prepare(env, have, base):
    """A géphez igazodó beállítások. have: a gép memóriája GB-ban; base: a csomag mappája, benne a csillagkatalógus."""
    if have:  # a gép memóriájának a fele, hogy mellette más is elférjen
        env.setdefault("FF_MEMORY_GB", f"{max(2.5, min(24, have / 2)):.1f}")
    stars = os.path.join(base, "katalogus", "tycho2.npy")
    if os.path.isfile(stars):
        env.setdefault("FF_CATALOG", stars)


def main():
    what = sys.argv[1]
    from .hibajelentes import memory
    prepare(os.environ, memory(), os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    try:
        import certifi
        os.environ.setdefault("SSL_CERT_FILE", certifi.where())  # a becsomagolt Python nem találja a gép tanúsítványait
    except ImportError:
        pass
    threading.Thread(target=watch, args=(8 if what == "web" else 20,), daemon=True).start()
    if what == "web":
        from . import web as part
    else:
        from . import worker as part
    part.main()


if __name__ == "__main__":
    main()
