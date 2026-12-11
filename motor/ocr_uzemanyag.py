"""Szkennelt üzemanyagkártya-kivonat sorainak tűrő értelmezése (OCR-hibákkal).

Minden tranzakciónál ellenőrizzük: mennyiség × egységár ≈ bruttó összeg. Ha a kiolvasott mennyiség
ennek nem felel meg (pl. „339,141” = 339,14 l, vagy elrontott számjegy), az összeg / egységár
alapján keressük meg azt a két tizedesre kerekített mennyiséget, amelyik pontosan kiadja az összeget.
"""
from __future__ import annotations

import re

TERMEK = re.compile(r"g\S{0,2}z\S{0,2}l|g\S?zola|benz|adb|ad8|ablak|mos[oó]|lpg|aut[oó]g", re.IGNORECASE)


def _termek(szo: str) -> str | None:
    s = szo.lower()
    if s.startswith("g"):
        return "gazolaj"
    if s.startswith("benz"):
        return "benzin"
    if s.startswith(("lpg", "aut")):
        return "lpg_l"
    return None  # AdBlue, mosás, ablakmosó: nem üzemanyag


def _valtozatok(ertek: float, tizedes: int) -> list[tuple[float, int]]:
    """Az érték és egy számjegyében eltérő (cserélt vagy kimaradt) OCR-változatai: (érték, szerkesztések száma)."""
    sz = f"{ertek:.{tizedes}f}".replace(".", "")
    ki = [(ertek, 0)]
    for i in range(len(sz)):
        for d in "0123456789":
            if d != sz[i]:
                ki.append((int(sz[:i] + d + sz[i + 1:]) / 10 ** tizedes, 1))
    for i in range(len(sz) + 1):
        for d in "0123456789":
            ki.append((int(sz[:i] + d + sz[i:]) / 10 ** tizedes, 1))
    return ki


def _elteres(a: int, b: int) -> int:
    x, y = str(a), str(b)
    if len(x) != len(y):
        return 9
    return sum(p != q for p, q in zip(x, y))


def javit(qv: float, pv: float, tv: int) -> float | None:
    """A legkevesebb számjegy-javítással konzisztens (mennyiség × egységár = összeg) olvasat mennyisége.
    Legfeljebb 2 javítást engedünk; döntetlennél az összeg javítását részesítjük előnyben."""
    legjobb = None
    for q, eq in _valtozatok(qv, 2):
        for p, ep in _valtozatok(pv, 2):
            if eq + ep > 2:
                continue
            t = round(q * p)
            et = min(_elteres(t + d, tv) for d in (-1, 0, 1))
            ossz = eq + ep + et
            if ossz <= 2 and (legjobb is None or (ossz, eq) < legjobb[0]):
                legjobb = ((ossz, eq), q)
    return legjobb[1] if legjobb else None


def ertelmez_sor(sor: str) -> dict | None:
    if not re.search(r"20\d\d\.?\s?\d\d\.?\s?\d\d", sor):
        return None
    m = TERMEK.search(sor)
    if not m:
        return None
    rendszam = re.search(r"[A-Z]{2,4}-\d{2,4}", sor[:m.start()])
    maradek = sor[m.end():]
    q = re.search(r"(\d{1,4})[,.](\d{2})", maradek)
    q6 = re.search(r"\b(\d{3})(\d{2})1?\b", maradek)
    if q and q6 and q6.start() < q.start():
        q = q6  # „371431” = 371,43 l – a vessző és az egység elveszett
    if not q:
        q6 = re.search(r"\b(\d{3})(\d{2})1?\b", maradek)
        q = q6
    qv = float(q.group(1) + "." + q.group(2)) if q else None
    utana = maradek[q.end():] if q else maradek
    utana = utana.replace("$", "5").replace("S", "5")
    p = re.search(r"(\d{3})[,.](\d{2})", utana) or re.search(r"\b(\d{3})(\d{2})\b", utana)
    pv = float(p.group(1) + "." + p.group(2)) if p else None
    t = re.search(r"(\d{1,3})\s?(\d{3})\D*$", maradek)
    tv = int(t.group(1) + t.group(2)) if t else None
    megbizhato = True
    if qv and pv and tv and abs(qv * pv - tv) <= 0.6 + 0.005 * qv:
        pass
    elif qv and pv and tv:
        javitott = javit(qv, pv, tv)
        if javitott:
            qv = javitott
        else:
            megbizhato = False
    else:
        megbizhato = False
    if qv is None:
        return None
    return {"termek": _termek(m.group(0)), "termek_nyers": m.group(0), "mennyiseg": qv,
            "rendszam": rendszam.group(0) if rendszam else "?", "megbizhato": megbizhato, "sor": sor.strip()}


def _kulcs(sor: str, r: dict) -> tuple | None:
    d = re.search(r"(20\d\d)\.?\s?(\d\d)\.?\s?(\d\d)", sor)
    rsz = re.search(r"[A-Za-z]{2,4}\W?(\d{3})", sor[d.end():]) if d else None
    if not d:
        return None
    return (d.group(1) + d.group(2) + d.group(3), rsz.group(1) if rsz else "?", r["termek"])


def kepek_tranzakcioi(kepek) -> list[dict]:
    """Szkennelt oldalak OCR-je és tranzakciónkénti értelmezése."""
    import pytesseract
    from PIL import Image
    try:
        lang = "hun+eng" if "hun" in pytesseract.get_languages() else "eng"
    except Exception:
        lang = "eng"
    eredmeny = []
    for kep in kepek:
        for sor in pytesseract.image_to_string(Image.open(kep), lang=lang).splitlines():
            r = ertelmez_sor(sor)
            if r:
                r["kep"] = str(kep)
                eredmeny.append(r)
    return eredmeny
