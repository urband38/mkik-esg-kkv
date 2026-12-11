"""Dokumentumtípus-felismerés és szabályalapú kinyerés.

A típust elsősorban a mappanévből (szamlak/villamos_energia/...) és a fájlnévből
ismerjük fel, másodsorban a szöveg kulcsszavaiból. Ami szabállyal nem olvasható ki,
azt (bekapcsolt nyelvi modell esetén) az llm.py próbálja, egyébként hiánypótló kérdés lesz belőle.
"""
from __future__ import annotations

import re
import unicodedata

from .modell import Eredmeny, Forras, Tetel
from .olvaso import Dokumentum, hu_szam, keres_szam

TIPUS_KULCSSZAVAK = {
    "villamos": ["villamos", "aram", "electric"],
    "napelem": ["napelem", "inverter", "pv", "naperomu"],
    "foldgaz": ["foldgaz", "gazszamla", "/gaz/", "_gaz"],
    "tavho": ["tavho", "tavfutes"],
    "viz": ["viz", "csatorna"],
    "uzemanyag": ["uzemanyag", "tankol", "flotta", "kartya", "shell", "mol_"],
    "lpg": ["lpg", "pb-gaz", "pb_gaz", "propan", "palack"],
    "hulladek": ["hulladek", "ekr", "szallitolevel"],
    "hr": ["berlista", "letszam", "munkavallalo", "hr_", "/hr/", "ber_", "kepzes", "jelenleti"],
    "penzugy": ["beszamolo", "merleg", "eredmenykimutatas", "fokonyv", "arbevetel"],
    "szabalyzat": ["szabalyzat", "kodex", "iso", "tanusitvany", "policy"],
    "jarmu": ["jarmu", "gepjarmu", "forgalmi", "adasvetel"],
}


def ekezet_nelkul(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def felismer_tipus(dok: Dokumentum) -> str:
    ut = ekezet_nelkul(dok.rel)
    for tipus, szavak in TIPUS_KULCSSZAVAK.items():
        if any(sz in ut for sz in szavak):
            return tipus
    szoveg = ekezet_nelkul(dok.szoveg[:3000])
    for tipus, szavak in TIPUS_KULCSSZAVAK.items():
        if any(sz.strip("/_") in szoveg for sz in szavak):
            return tipus
    return "egyeb"


IDOSZAK = re.compile(r"(20\d\d)[.\-/ ]\s?(\d\d)[.\-/ ]\s?(\d\d)\.?\s*[-–]\s*(20\d\d)[.\-/ ]\s?(\d\d)[.\-/ ]\s?(\d\d)")


def idoszak(szoveg: str) -> tuple[str | None, str | None]:
    m = IDOSZAK.search(szoveg)
    if not m:
        return None, None
    return f"{m[1]}-{m[2]}-{m[3]}", f"{m[4]}-{m[5]}-{m[6]}"


def _energiaszamla(dok: Dokumentum, tipus: str, e: Eredmeny) -> None:
    """Közüzemi számla: elszámolt fogyasztás + mértékegység. A konkrét címkéket a mintacégek számlái alapján finomítjuk."""
    egysegek = r"(kWh|MWh|MJ|GJ|m3|m³)"
    talalat = None
    for cimke in [r"elsz[aá]molt\s+fogyaszt[aá]s", r"fogyaszt[aá]s\s+összesen", r"elsz[aá]molt\s+mennyis[eé]g", r"fogyaszt[aá]s"]:
        talalat = keres_szam(dok.szoveg, cimke, egysegek)
        if talalat:
            break
    if not talalat:
        e.hianyzo_kerdesek.append(f"{dok.rel}: nem találtam az elszámolt fogyasztást")
        return
    szam, sor = talalat
    egyseg = re.search(egysegek + r"\b", sor[sor.find(str(int(szam)) if szam == int(szam) else ""):]) or re.search(egysegek, sor)
    egy = egyseg.group(1) if egyseg else "kWh"
    tol, ig = idoszak(dok.szoveg)
    helyesbito = bool(re.search(r"(?i)helyesb[ií]t|sztorn|korrekci", dok.szoveg))
    e.tetelek.append(Tetel(tipus, szam, egy, tol, ig, Forras(dok.rel, "Elszámolt fogyasztás", sor),
                           {"helyesbito": helyesbito, "szkennelt": dok.szkennelt}))


def kinyer(dok: Dokumentum, e: Eredmeny) -> str:
    tipus = felismer_tipus(dok)
    if dok.szkennelt:
        e.anomalia("SZKENNELT_DOKUMENTUM", "Csak képként létezik, OCR-rel olvastuk ki – ellenőrizze az értéket.", dok.rel)
    if tipus in {"villamos", "foldgaz", "tavho"} and dok.ut.suffix.lower() in {".pdf", ".png", ".jpg", ".jpeg"}:
        _energiaszamla(dok, tipus, e)
    return tipus
