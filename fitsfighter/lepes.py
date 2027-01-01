"""Mi történik éppen: a hosszú számítások ide írják, hol tartanak, a szerkesztő innen olvassa ki."""
import threading
from contextlib import contextmanager

_mine, _lock, _now, _count = threading.local(), threading.Lock(), {}, {}


@contextmanager
def watch(name):
    """Amíg tart, az ebből a szálból jövő lépések a megadott projekt alatt látszanak."""
    with _lock:
        _count[name] = _count.get(name, 0) + 1
    _mine.name, _mine.part = name, None
    try:
        yield
    finally:
        _mine.name = None
        with _lock:
            _count[name] -= 1
            if not _count[name]:
                del _count[name]
                _now.pop(name, None)


def tell(text, done=0, total=0):
    name = getattr(_mine, "name", None)
    if name:
        with _lock:
            _now[name] = dict(lepes=text, kesz=done, ossz=total, resz=_mine.part)


def part(i, n):
    """Nagy képnél: hányadik sáv készül."""
    _mine.part = [i, n] if n > 1 else None


def now(name):
    with _lock:
        return dict(_now.get(name) or {})
