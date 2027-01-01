"""Kis FITS-olvasó és -író. Csak azt tudja, ami ide kell: egyszerű képek, tömörítés nélkül."""
import os
import re

import numpy as np

from . import fajlok

BLOCK = 2880


class FitsError(Exception):
    pass


def _value(raw):
    raw = raw.strip()
    m = re.match(r"'((?:[^']|'')*)'", raw)
    if m:
        return m.group(1).replace("''", "'").strip()
    raw = raw.split("/")[0].strip()
    if raw in ("T", "F"):
        return raw == "T"
    try:
        return int(raw)
    except ValueError:
        try:
            return float(raw.replace("D", "E"))
        except ValueError:
            return raw


def _header(f):
    head, offset = {}, 0
    while True:
        block = f.read(BLOCK)
        if len(block) < BLOCK:
            raise FitsError("csonka fejléc")
        offset += BLOCK
        for i in range(0, BLOCK, 80):
            card = block[i:i + 80].decode("latin-1")
            key = card[:8].strip()
            if key == "END":
                if head.get("SIMPLE") is not True:
                    raise FitsError("nem FITS fájl")
                return head, offset
            if card[8:10] == "= " and key not in head:
                head[key] = _value(card[10:])
            elif key == "HISTORY" and len(head.get(key, "")) < 20000:
                head[key] = head.get(key, "") + card[8:].strip() + "\n"
        if offset > BLOCK * 200:
            raise FitsError("nem találom a fejléc végét")


def read_header(path):
    """A fejléc; csonka fájlnál hibát ad, hogy egy félbemaradt másolat ne számítson képnek."""
    with open(path, "rb") as f:
        head, offset = _header(f)
        need = offset + abs(head.get("BITPIX", 0)) // 8
        for i in range(head.get("NAXIS", 0)):
            need = offset + (need - offset) * head.get(f"NAXIS{i + 1}", 0)
        if os.fstat(f.fileno()).st_size < need:
            raise FitsError("csonka fájl")
        return head


def read(path):
    """(fejléc, tömb). A tömb alakja (H, W) vagy (3, H, W)."""
    with open(path, "rb") as f:
        head, _ = _header(f)
        naxis = head.get("NAXIS", 0)
        shape = tuple(head[f"NAXIS{i}"] for i in range(naxis, 0, -1))
        kind = {8: ">u1", 16: ">i2", 32: ">i4", -32: ">f4", -64: ">f8"}.get(head.get("BITPIX"))
        if kind is None or naxis not in (2, 3):
            raise FitsError("nem támogatott képformátum")
        count = int(np.prod(shape))
        data = np.fromfile(f, dtype=kind, count=count)
    if data.size < count:
        raise FitsError("csonka fájl")
    data = data.reshape(shape)
    zero, scale = head.get("BZERO", 0), head.get("BSCALE", 1)
    if kind == ">i2" and zero == 32768 and scale == 1:
        # előjeles -> előjel nélküli: elég a felső bitet átfordítani
        return head, data.astype("=i2").view(np.uint16) ^ np.uint16(0x8000)
    data = data.astype("=f4" if kind != ">u1" else "=u1")
    if scale != 1 or zero != 0:
        data = data * np.float32(scale) + np.float32(zero)
    return head, data


def _card(key, value, comment=""):
    if isinstance(value, bool):
        text = f"{'T' if value else 'F':>20}"
    elif isinstance(value, (int, np.integer)):
        text = f"{int(value):>20d}"
    elif isinstance(value, (float, np.floating)):
        text = f"{float(value):>20.10G}"
    else:
        clean = str(value).encode("ascii", "replace").decode().replace("'", "''")
        text = f"'{clean:<8}'"
    line = f"{key:<8}= {text}" + (f" / {comment}" if comment else "")
    return line[:80].ljust(80)


def write(path, data, cards=()):
    """float32 kép mentése (H, W) vagy (3, H, W) alakban, félkész fájl nélkül."""
    data = np.asarray(data, dtype=np.float32)
    lines = [_card("SIMPLE", True, "FITS"), _card("BITPIX", -32), _card("NAXIS", data.ndim)]
    lines += [_card(f"NAXIS{i + 1}", n) for i, n in enumerate(data.shape[::-1])]
    lines += [_card(*c) for c in cards]
    lines.append("END".ljust(80))
    head = "".join(lines).encode("ascii")
    head += b" " * (-len(head) % BLOCK)
    tmp = f"{path}.tmp"
    with open(tmp, "wb") as f:
        f.write(head)
        data.astype(">f4").tofile(f)
        f.write(b"\0" * (-(data.size * 4) % BLOCK))
        f.flush()
        os.fsync(f.fileno())
    fajlok.replace(tmp, path)
