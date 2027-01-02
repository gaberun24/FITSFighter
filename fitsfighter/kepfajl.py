"""Minden képfájl egy közös ajtón át: FITS, fényképezőgépek nyers képei (NEF, CR2, ARW, DNG…) és kész stackek TIFF-ben.

A többi modul mindig ugyanazt kapja: egy FITS-szerű fejlécet és egy tömböt. A nyers kép mindig 16 bites, (H, W) alakú;
a kész stack lebegőpontos, (3, H, W) vagy fekete-fehérnél (H, W). A fényképezőgépek fájljait a LibRaw olvassa (rawpy);
ha nincs telepítve, minden más ugyanúgy működik."""
import os
import re
import struct
from datetime import datetime, timedelta, timezone

import cv2
import numpy as np

from . import fitsio
from .fitsio import FitsError

FITS = (".fit", ".fits", ".fts")
PHOTO = (".nef", ".nrw", ".cr2", ".cr3", ".arw", ".dng", ".raf", ".rw2", ".orf", ".pef")
TIFF = (".tif", ".tiff")
RAWS = FITS + PHOTO  # ezek lehetnek nyers képek
KNOWN = RAWS + TIFF
UNKNOWN = (".xisf", ".ser")  # csillagászati formátum, de még nem olvassuk

# pixelméret mikrométerben (az érzékelő szélessége osztva a kép szélességével); a legtöbb gép ezt nem írja a fájlba
PIXEL = {5.94: "Nikon Z6, Nikon Z6 II, Nikon Z6 III, Nikon Zf, Nikon D780", 5.97: "Nikon Z5, Nikon D600, Nikon D610, Nikon D750, Sony ILCE-7, Sony ILCE-7M2",
         4.35: "Nikon Z7, Nikon Z7 II, Nikon Z8, Nikon Z9, Nikon D850", 4.88: "Nikon D800, Nikon D800E, Nikon D810, Nikon D810A, Sony ILCE-7R, Pentax K-1",
         4.22: "Nikon Z50, Nikon Z30, Nikon Z fc, Nikon D500, Nikon D7500", 3.92: "Nikon D3300, Nikon D3400, Nikon D3500, Nikon D5200, Nikon D5300, Nikon D5500, Nikon D5600,"
         " Nikon D7100, Nikon D7200, Sony ILCE-6000, Sony ILCE-6300, Sony ILCE-6400, Sony ILCE-6500, Sony ILCE-6600, Sony ILCE-5100", 4.79: "Nikon D5100, Nikon D7000",
         5.5: "Nikon D90, Nikon D300", 8.46: "Nikon D700, Nikon D3", 5.93: "Sony ILCE-7M3, Sony ILCE-7C", 5.12: "Sony ILCE-7M4", 4.51: "Sony ILCE-7RM2, Sony ILCE-7RM3",
         3.76: "Sony ILCE-7RM4, Sony ILCE-7RM5", 8.4: "Sony ILCE-7S, Sony ILCE-7SM2, Sony ILCE-7SM3", 4.3: "Canon EOS 550D, Canon EOS 600D, Canon EOS 650D, Canon EOS 700D,"
         " Canon EOS 60D, Canon EOS 60Da, Canon EOS 7D, Canon EOS 100D, Canon EOS 1200D, Canon EOS 1300D, Canon EOS 4000D", 5.2: "Canon EOS 450D, Canon EOS 1100D", 5.71: "Canon EOS 1000D",
         4.69: "Canon EOS 500D", 3.72: "Canon EOS 750D, Canon EOS 760D, Canon EOS 77D, Canon EOS 80D, Canon EOS 800D, Canon EOS 200D, Canon EOS 250D, Canon EOS 2000D, Canon EOS R10",
         3.2: "Canon EOS 90D, Canon EOS R7", 6.41: "Canon EOS 5D Mark II", 6.25: "Canon EOS 5D Mark III", 5.36: "Canon EOS 5D Mark IV, Canon EOS R, Canon EOS Ra", 6.54: "Canon EOS 6D",
         5.75: "Canon EOS 6D Mark II, Canon EOS RP", 6.56: "Canon EOS R6", 4.39: "Canon EOS R5", 5.98: "Canon EOS R6m2, Canon EOS R8"}
PIXEL = {name.strip(): um for um, names in PIXEL.items() for name in names.split(",")}


def _raw():
    try:
        import rawpy
    except ImportError:
        raise FitsError("a fényképezőgépek nyers képeinek olvasója nincs telepítve") from None
    return rawpy


def raws():
    """A nyers képek kiterjesztései, amelyeket ezen a gépen el tudunk olvasni."""
    try:
        _raw()
        return RAWS
    except FitsError:
        return FITS


# ---- közös ajtó ----

def read_header(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in PHOTO:
        with _open(path) as r:
            return _photo(path, r)
    return _tiff(path) if ext in TIFF else _tidy(fitsio.read_header(path))


def read(path):
    """(fejléc, tömb)."""
    ext = os.path.splitext(path)[1].lower()
    if ext in PHOTO:
        with _open(path) as r:
            try:
                return _photo(path, r), r.raw_image_visible.copy()
            except _raw().LibRawError as e:
                raise FitsError("ezt a nyers képet nem tudom kiolvasni") from e
    if ext in TIFF:
        return _tiff(path), _pixels(path)
    h, a = fitsio.read(path)
    h = _tidy(h)
    if a.ndim == 3 and len(a) == 1:
        a = a[0]
    return h, a if a.ndim == 3 or a.dtype == np.uint16 or is_stack(h) else to16(a)


def is_stack(h):
    """Kész stack-e: három színréteg, vagy több képből összerakott fekete-fehér kép."""
    if h.get("NAXIS") == 3:
        return h.get("NAXIS3") == 3
    many = [h.get(k) for k in ("STACKCNT", "NCOMBINE")]
    return not h.get("BAYERPAT") and any(isinstance(n, (int, float)) and n > 1 for n in many)


def is_raw(h):
    return h.get("NAXIS") == 2 and h.get("BITPIX") in (8, 16, 32, -32, -64) and not is_stack(h)


def stretched(h):
    """Nyújtott-e már a kép; a Siril naplózza, a képszerkesztők pedig a nevüket hagyják a fájlban."""
    return bool(re.search(r"\bGHS\b|histogram transf|asinh|autostretch|statistical stretch|midtones", str(h.get("HISTORY") or ""), re.I)
                or re.search(r"photoshop|lightroom|gimp|affinity|luminar", str(h.get("SOFTWARE") or ""), re.I))


def to16(a):
    """8 és 32 bites nyers kép 16 bitre. A 0 és 1 közé osztott képet (Siril, PixInsight) a teljes tartományra nyújtja;
    a sötétkép levonása után negatívvá vált pixelek miatt az egész képet megemeli, hogy a háttér zaja ne csonkuljon."""
    if a.dtype == np.uint8:
        return a.astype(np.uint16)
    a = np.nan_to_num(a.astype(np.float32), nan=0, posinf=0, neginf=0)
    if float(a.max()) <= 1.5:
        a = a * np.float32(65535)
    low = float(a.min())
    if low < 0:
        a = a + min(-low, 3000.0)
    return np.clip(a + .5, 0, 65535).astype(np.uint16)


def _tidy(h):
    """Más programok eltérő fejlécszavai a megszokott alakra."""
    if h.get("NAXIS") == 3 and h.get("NAXIS3") == 1:
        h["NAXIS"] = 2
    num = lambda k: isinstance(h.get(k), (int, float)) and not isinstance(h.get(k), bool)
    if not (num("RA") and num("DEC")):
        ra, dec = degrees(h.get("OBJCTRA"), 15), degrees(h.get("OBJCTDEC"))
        if ra is not None and dec is not None:
            h["RA"], h["DEC"] = ra, dec
    if not num("XPIXSZ") and num("PIXSIZE1"):
        h["XPIXSZ"] = h["PIXSIZE1"]
    if str(h.get("INSTRUME", "")).lower().startswith("stellina"):  # ezredmásodpercben írja a záridőt, és saját szavakat használ
        if num("EXPOSURE") and not num("EXPTIME"):
            h["EXPTIME"] = h["EXPOSURE"] / 1000
        for own, usual in (("PIXSZ", "XPIXSZ"), ("FOCAL", "FOCALLEN"), ("TEMP", "CCD-TEMP")):
            if num(own) and not num(usual):
                h[usual] = h[own]
    return h


def degrees(text, unit=1):
    """'5 35 17.9' vagy '-05:23:28' fokban; unit=15, ha óra. None, ha nem ilyen."""
    m = re.fullmatch(r"\s*([+-]?)\s*(\d+)[\s:hd°]+(\d+)(?:[\s:m'′]+(\d+(?:\.\d+)?))?\s*[s\"″]?\s*", str(text or ""))
    if not m:
        return None
    v = (int(m[2]) + int(m[3]) / 60 + float(m[4] or 0) / 3600) * unit
    return -v if m[1] == "-" else v


# ---- TIFF-címkék (a NEF, a CR2, az ARW és a DNG is ilyen felépítésű) ----

SIZE = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4}


def _tags(read_at, base=0):
    """Az első képkönyvtár és a benne hivatkozott fényképezési adatok címkéi. read_at(hely, hossz) -> bájtok."""
    head = read_at(base, 8)
    e = {b"II": "<", b"MM": ">"}.get(head[:2])
    if not e:
        raise FitsError("nem TIFF felépítésű fájl")

    def folder(at):
        n, = struct.unpack(e + "H", read_at(base + at, 2))
        block, out = read_at(base + at + 2, 12 * n), {}
        for i in range(n):
            tag, kind, count = struct.unpack_from(e + "HHI", block, 12 * i)
            size = SIZE.get(kind, 0) * count
            if not size or size > 2_000_000:
                continue
            raw = block[12 * i + 8:12 * i + 12] if size <= 4 else read_at(base + struct.unpack_from(e + "I", block, 12 * i + 8)[0], size)
            raw = raw[:size]
            if len(raw) < size:
                continue
            if kind == 2:
                out[tag] = raw.split(b"\0")[0].decode("latin-1").strip()
            elif kind in (3, 4, 13):
                out[tag] = struct.unpack(f"{e}{count}{'H' if kind == 3 else 'I'}", raw)[0 if count == 1 else slice(None)]
            elif kind == 5 and count == 1:
                a, b = struct.unpack(e + "II", raw)
                out[tag] = a / b if b else None
        return out

    top = folder(struct.unpack(e + "I", head[4:8])[0])
    if isinstance(top.get(34665), int):
        top = {**folder(top[34665]), **top}
    return top


def _exif(path):
    """A gép és a felvétel adatai. A CR3 és a RAF más dobozba csomagolja ugyanezeket a címkéket."""
    with open(path, "rb") as f:
        head = f.read(1 << 18)
    look = lambda at, n: head[at:at + n]
    out = {}
    try:
        if head[:2] in (b"II", b"MM"):
            return _tags(look)
        if (i := head.find(b"Exif\0\0")) >= 0:
            return _tags(look, i + 6)
        for box in (b"CMT2", b"CMT1"):
            if (i := head.find(box)) >= 0:
                out.update(_tags(look, i + 4))
    except (struct.error, FitsError):
        pass
    return out


# ---- fényképezőgépek nyers képei ----

def _open(path):
    lib = _raw()
    if not os.path.isfile(path):
        raise FileNotFoundError(path)
    try:
        return lib.imread(path)
    except lib.LibRawError as e:
        raise FitsError("ezt a nyers képet nem tudom kiolvasni") from e


def camera(make, model):
    """'NIKON CORPORATION', 'NIKON Z 6_2' -> 'Nikon Z6 II'."""
    brand = (make or "").split()[0].capitalize() if (make or "").split() else ""
    model = " ".join((model or "").split())
    if brand and model.lower().startswith(brand.lower()):
        model = model[len(brand):].strip()
    model = re.sub(r"^Z (\d+)(?:_(\d))?$", lambda m: f"Z{m[1]}" + (" " + "I" * int(m[2]) if m[2] else ""), model)
    return f"{brand} {model}".strip() or "Fényképezőgép"


_patterns = {}


def _pattern(r, s):
    """'RGGB' és társai; None, ha a gép fekete-fehér."""
    if r.raw_type != _raw().RawType.Flat:
        raise FitsError("ebben a fájlban már nem nyers adat van")
    if r.raw_pattern is None:
        return None
    names = r.color_desc.decode()
    if r.raw_pattern.shape == (2, 2):
        bayer = "".join(names[r.raw_color(s.top_margin + y, s.left_margin + q)] for y in (0, 1) for q in (0, 1))
        if sorted(bayer) == list("BGGR"):
            return bayer
    raise FitsError("ennek a kamerának a színmintáját még nem ismerem")


def _photo(path, r):
    """FITS-szerű fejléc egy fényképezőgép nyers képéhez."""
    s, x = r.sizes, _exif(path)
    name = camera(x.get(271), x.get(272))
    kind = name, os.path.splitext(path)[1].lower(), s.width, s.height
    if kind not in _patterns:  # ehhez az egész fájlt be kell olvasni, ezért géptípusonként és képméretenként csak egyszer
        _patterns[kind] = _pattern(r, s)
    bayer = _patterns[kind]
    h = {"SIMPLE": True, "BITPIX": 16, "NAXIS": 2, "NAXIS1": s.width, "NAXIS2": s.height, "INSTRUME": name, "FENYKEP": os.path.basename(path)}
    if bayer:
        h["BAYERPAT"] = bayer
    exp = x.get(0x829A) or r.other.shutter_speed
    if exp and exp > 0:
        h["EXPTIME"] = float(exp)
    iso = x.get(0x8827)
    iso = iso if isinstance(iso, int) and 0 < iso < 65535 else r.other.iso_speed
    if iso > 0:
        h["ISOSPEED"] = float(iso)
    if when := _moment(x, None if 0x9003 in x else r.other.timestamp):
        h["DATE-OBS"] = when
    focal = x[0x920A] if 0x920A in x else r.other.focal_length
    if focal and focal > 1:  # távcső az objektív helyén: 0 mm
        h["FOCALLEN"] = float(focal)
    if lens := re.sub(r"^[\s\-]+$", "", str(x.get(0xA434) or "")):
        h["TELESCOP"] = lens
    um = PIXEL.get(name)
    if not um and x.get(0xA20E):
        um = {2: 25400, 3: 10000, 4: 1000}.get(x.get(0xA210, 2), 0) / x[0xA20E]
    if um and 1.5 < um < 15:
        h["XPIXSZ"] = um
    return h


def _moment(x, fallback):
    """A felvétel ideje világidőben. Ha a gép nem írta be az időzónáját, a számítógépét veszi."""
    try:
        t = datetime.strptime(x[0x9003], "%Y:%m:%d %H:%M:%S")
    except (KeyError, ValueError, TypeError):
        t = fallback.replace(tzinfo=None) if fallback and fallback.year > 1990 else None
        if t is None:
            return None
    sub = re.sub(r"\D", "", str(x.get(0x9291) or ""))
    t += timedelta(seconds=float(f"0.{sub or 0}"))
    m = re.fullmatch(r"([+-])(\d\d):(\d\d)", str(x.get(0x9011) or x.get(0x9010) or ""))
    if m:
        t -= (1 if m[1] == "+" else -1) * timedelta(hours=int(m[2]), minutes=int(m[3]))
    else:
        t = t.astimezone(timezone.utc).replace(tzinfo=None)
    return t.isoformat(timespec="milliseconds")


# ---- kész stackek TIFF-ben ----

def _tiff(path):
    """A Siril a TIFF leírásába a teljes FITS-fejlécet beleírja; ha nincs, a fájlnévből derül ki, ami kiderül."""
    with open(path, "rb") as f:
        size = os.fstat(f.fileno()).st_size

        def at(pos, n):
            f.seek(pos)
            return f.read(n) if pos < size else b""
        try:
            x = _tags(at)
        except struct.error:
            raise FitsError("sérült TIFF") from None
    h, text = {}, str(x.get(270) or "")
    if text.startswith("SIMPLE"):
        for line in text.split("\n"):
            key = line[:8].strip()
            if line[8:10] == "= " and key not in h:
                h[key] = fitsio._value(line[10:])
            elif key == "HISTORY":
                h["HISTORY"] = h.get("HISTORY", "") + line[8:].strip() + "\n"
    bits = x.get(258, 8)
    bits = bits if isinstance(bits, int) else bits[0]
    kind = x.get(339, 1)
    kind = kind if isinstance(kind, int) else kind[0]
    if bits < 16:
        raise FitsError("8 bites kép, ebből már nem lehet jól dolgozni")
    many = x.get(277, 1) >= 3
    h.update(SIMPLE=True, BITPIX=-bits if kind == 3 else bits, NAXIS=3 if many else 2, NAXIS1=x.get(256), NAXIS2=x.get(257), SOFTWARE=str(x.get(305) or ""))
    if many:
        h["NAXIS3"] = 3
    else:
        h.pop("BAYERPAT", None)
        h["STACKCNT"] = max(2, h.get("STACKCNT") or 0)  # TIFF-ben nyers képet nem várunk
    return _tidy({**from_name(path), **h})


def from_name(path):
    """Célpont, dátum és összes fény a fájl nevéből, ha benne van: 'M 33, 2024-01-10, 34x180L'."""
    name, out = os.path.splitext(os.path.basename(path))[0].replace("_", " "), {}
    if m := re.search(r"\b(M|NGC|IC|Sh2)[ -]?(\d{1,4})\b", name, re.I):
        out["OBJECT"] = f"{m[1].upper() if m[1].lower() != 'sh2' else 'Sh2'} {int(m[2])}"
    if m := re.search(r"\b(20\d\d)-?([01]\d)-?([0-3]\d)\b", name):
        out["DATE-OBS"] = f"{m[1]}-{m[2]}-{m[3]}T21:00:00"
    if m := re.search(r"\b(\d{1,4}) ?[x×] ?(\d{1,4}(?:\.\d+)?)", name):
        out.update(STACKCNT=int(m[1]), EXPTIME=float(m[2]), LIVETIME=int(m[1]) * float(m[2]))
    return out


def _pixels(path):
    a = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_UNCHANGED)
    if a is None:
        raise FitsError("ezt a TIFF-et nem tudom kiolvasni")
    a = a.astype(np.float32) / (np.float32(65535) if a.dtype == np.uint16 else np.float32(1))
    return a if a.ndim == 2 else np.ascontiguousarray(np.moveaxis(a[:, :, 2::-1], 2, 0))
