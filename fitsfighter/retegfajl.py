"""A kész kép két rétegben, külső képszerkesztőhöz: az objektum csillagok nélkül, és a csillagok fekete alapon.
A csillagréteg képernyős (Screen) módban az objektumra téve a kész képet adja vissza. Csak ott tér el egy kicsit,
ahol a csillag korongjában a nyers zaj sötétebb az objektumnál: ez a zaj nem kerül át egyik rétegre sem."""
import struct
import zlib

import cv2
import numpy as np

from . import fajlok


def split_look(plain, final):
    """(objektum, csillagok) 0..1 között; plain: a kész kép csillagok nélkül, final: csillagokkal."""
    stars = 1 - (1 - final) / np.maximum(1 - plain, 1e-3)
    return plain, np.clip(stars, 0, 1)


def to16(img):
    return (np.clip(img, 0, 1) * 65535 + .5).astype(np.uint16)


def write_tiff(path, img16):
    tmp = path[:-4] + ".tmp.tif"
    if not cv2.imwrite(tmp, img16[:, :, ::-1]):
        raise OSError("A TIFF írása nem sikerült")
    fajlok.replace(tmp, path)


def _record(name, blend, h, w, sizes):
    pascal = name.encode("ascii", "replace")
    pascal = bytes([len(pascal)]) + pascal
    pascal += b"\0" * (-len(pascal) % 4)
    uni = struct.pack(">I", len(name)) + name.encode("utf-16-be")
    uni += b"\0" * (-len(uni) % 4)
    extra = struct.pack(">II", 0, 0) + pascal + b"8BIMluni" + struct.pack(">I", len(uni)) + uni
    out = struct.pack(">4iH", 0, 0, h, w, 3)
    for i, n in enumerate(sizes):
        out += struct.pack(">hI", i, n)
    return out + b"8BIM" + blend + struct.pack(">4BI", 255, 0, 0, 0, len(extra)) + extra


def write_psd(path, merged, layers):
    """16 bites RGB PSD. merged: az összeolvasztott kép, layers: [(név, keverési kód, kép)] alulról fölfelé."""
    h, w = merged.shape[:2]
    head, data = b"", []
    for name, blend, img in layers:
        ch = [struct.pack(">H", 2) + zlib.compress(img[:, :, c].astype(">u2").tobytes(), 1) for c in range(3)]
        head += _record(name, blend, h, w, [len(x) for x in ch])
        data += ch
    size = 2 + len(head) + sum(map(len, data))
    pad = -size % 4
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(b"8BPS" + struct.pack(">H6xHIIHH", 1, 3, h, w, 16, 3))
        f.write(struct.pack(">II", 0, 0))  # színtábla és erőforrások: nincs
        # 16 bites képnél a rétegek az Lr16 blokkban vannak
        f.write(struct.pack(">I", 4 + 4 + 12 + size + pad))
        f.write(struct.pack(">II", 0, 0) + b"8BIMLr16" + struct.pack(">I", size + pad))
        f.write(struct.pack(">h", len(layers)) + head)
        for x in data:
            f.write(x)
        f.write(b"\0" * pad)
        f.write(struct.pack(">H", 0))
        for c in range(3):
            f.write(merged[:, :, c].astype(">u2").tobytes())
    fajlok.replace(tmp, path)
