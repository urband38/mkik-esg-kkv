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


def ertelmez_sor(sor: str) -> dict | None:
    if not re.search(r"20\d\d\.?\s?\d\d\.?\s?\d\d", sor):
        return None
    m = TERMEK.search(sor)
    if not m:
        return None
    rendszam = re.search(r"[A-Z]{2,4}-\d{2,4}", sor[:m.start()])
    maradek = sor[m.end():]
    q = re.search(r"(\d{1,4})[,.](\d{2})", maradek)
    if not q:
        q6 = re.search(r"\b(\d{3})(\d{2})1?\b", maradek)
        q = q6
    qv = float(q.group(1) + "." + q.group(2)) if q else None
    utana = maradek[q.end():] if q else maradek
    p = re.search(r"(\d{3})[,.](\d{2})", utana)
    pv = float(p.group(1) + "." + p.group(2)) if p else None
    t = re.search(r"(\d{1,3})\s?(\d{3})\D*$", maradek)
    tv = int(t.group(1) + t.group(2)) if t else None
    megbizhato = True
    if qv and pv and tv and abs(qv * pv - tv) <= 0.6 + 0.005 * qv:
        pass
    elif pv and tv and 300 <= pv <= 1000:
        alap = round(tv / pv, 2)
        jeloltek = [round(alap + d / 100, 2) for d in range(-4, 5)]
        jo = [c for c in jeloltek if abs(round(c * pv) - tv) <= 1]
        megbizhato = False
        if jo and qv is not None:
            c = min(jo, key=lambda c: abs(c - qv))
            a, b = f"{qv:.2f}".replace(".", ""), f"{c:.2f}".replace(".", "")
            # csak tipikus OCR-hibát javítunk: kimaradt számjegy (29,99 → 289,99)
            if len(b) == len(a) + 1 and any(b[:i] + b[i + 1:] == a for i in range(len(b))):
                qv, megbizhato = c, True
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
