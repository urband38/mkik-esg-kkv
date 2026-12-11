"""Mutatószámítás a modszertan.md és a kiadott emissziós tényezők szerint.

A tényezők (fűtőértékek, emissziós tényezők) NEM a kódban vannak:
a tenyezok.json-ból (a versenycsomag tényezőiből előállítva) töltődnek be.
Közbenső értéket nem kerekítünk.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from .modell import Eredmeny, Ertek, Forras, Tetel

# Fix fizikai átváltások MWh-ra (ezek nem "tényezők", hanem mértékegység-definíciók)
MWH_ATVALTAS = {"kwh": 1 / 1000, "mwh": 1.0, "mj": 1 / 3600, "gj": 1 / 3.6, "wh": 1e-6}

# Energiahordozó → kimeneti mező
ENERGIA_MEZO = {
    "villamos": "E01", "napelem": "E02", "foldgaz": "E03", "tavho": "E04",
    "gazolaj": "E05", "benzin": "E06", "lpg": "E07",
}


class Tenyezok:
    """A tenyezok.json szerkezete (a versenycsomag tényezőiből töltjük ki):
    {
      "mwh_per_egyseg": {"foldgaz:m3": ..., "gazolaj:l": ..., "benzin:l": ..., "lpg:kg": ..., "lpg:db": ...},
      "emisszio_t_per_mwh": {"villamos": ..., "foldgaz": ..., "tavho": ..., "gazolaj": ..., "benzin": ..., "lpg": ...},
      "megujulo_arany": {"villamos": ..., "napelem": 1.0, "tavho": ...},
      "scope1": ["foldgaz", "gazolaj", "benzin", "lpg"],
      "scope2": ["villamos", "tavho"],
      "lpg_palack_kg": ...
    }
    """

    def __init__(self, adat: dict):
        self.adat = adat

    @classmethod
    def betolt(cls, ut: Path) -> "Tenyezok":
        return cls(json.loads(ut.read_text(encoding="utf-8")))

    def mwh(self, t: Tetel) -> tuple[float, str]:
        e = t.egyseg.lower().replace("³", "3").strip()
        if e in MWH_ATVALTAS:
            return t.mennyiseg * MWH_ATVALTAS[e], f"{t.mennyiseg} {t.egyseg} × {MWH_ATVALTAS[e]:.6g}"
        kulcs = f"{t.tipus}:{e}"
        szorzo = self.adat["mwh_per_egyseg"].get(kulcs)
        if szorzo is None:
            raise KeyError(f"Nincs átváltási tényező: {kulcs}")
        return t.mennyiseg * szorzo, f"{t.mennyiseg} {t.egyseg} × {szorzo} MWh/{t.egyseg}"


def _ertek(e: Eredmeny, mezo: str, ertek, keplet: str, forrasok=None) -> None:
    regi = e.ertekek.get(mezo)
    if regi and regi.kezi:
        return  # a tulajdonos válasza / kézi javítás felülírja a számítottat
    e.ertekek[mezo] = Ertek(mezo, ertek, keplet, forrasok or [])


def _osszeg(e: Eredmeny, mezok: list[str]) -> float:
    return sum(float(e.ertekek[m].ertek or 0) for m in mezok if m in e.ertekek)


def energia_es_kibocsatas(e: Eredmeny, tenyezok: Tenyezok, arbevetel_ft: float | None) -> None:
    mwh = defaultdict(float)
    forrasok: dict[str, list[Forras]] = defaultdict(list)
    for t in e.tetelek:
        if t.tipus not in ENERGIA_MEZO or t.meta.get("kihagy"):
            continue
        v, _ = tenyezok.mwh(t)
        mwh[t.tipus] += v
        if t.forras:
            forrasok[t.tipus].append(t.forras)

    for tipus, mezo in ENERGIA_MEZO.items():
        _ertek(e, mezo, mwh.get(tipus, 0.0), "Σ tételek MWh-ban (átváltás: modszertan)", forrasok.get(tipus))

    _ertek(e, "E08", _osszeg(e, list(ENERGIA_MEZO.values())), "E01+E02+…+E07")
    arany = tenyezok.adat.get("megujulo_arany", {})
    megujulo = sum(float(e.ertekek[ENERGIA_MEZO[t]].ertek) * a for t, a in arany.items() if t in ENERGIA_MEZO)
    _ertek(e, "E09", megujulo, "Σ energiahordozó × megújuló arány")
    _ertek(e, "E10", float(e.ertekek["E08"].ertek) - megujulo, "E08 − E09")
    e08 = float(e.ertekek["E08"].ertek)
    _ertek(e, "E11", megujulo / e08 * 100 if e08 else 0.0, "E09 / E08 × 100")

    ef = tenyezok.adat["emisszio_t_per_mwh"]
    s1 = sum(float(e.ertekek[ENERGIA_MEZO[t]].ertek) * ef.get(t, 0) for t in tenyezok.adat["scope1"])
    s2 = sum(float(e.ertekek[ENERGIA_MEZO[t]].ertek) * ef.get(t, 0) for t in tenyezok.adat["scope2"])
    _ertek(e, "G01", s1, "Σ (Scope 1 tüzelőanyag MWh × emissziós tényező)")
    _ertek(e, "G02", s2, "Σ (vásárolt villamos energia és távhő MWh × helyalapú tényező)")
    _ertek(e, "G03", s1 + s2, "G01 + G02")
    if arbevetel_ft:
        _ertek(e, "G04", (s1 + s2) / (arbevetel_ft / 1e6), "G03 / (árbevétel Ft / 1 000 000)")


def szarmaztatott(e: Eredmeny) -> None:
    """Arányszámok és összegek a nyers mezőkből. A pontos definíciókat a modszertan.md szerint ellenőrizni!"""
    g = lambda m: float(e.ertekek[m].ertek) if m in e.ertekek and e.ertekek[m].ertek is not None else None

    if g("H01") is not None and g("H02") is not None:
        _ertek(e, "H03", g("H01") - g("H02"), "H01 − H02")
    if g("H01"):
        _ertek(e, "H07", (g("H04") or 0) / g("H01") * 100, "H04 / H01 × 100")
    if g("M01"):
        _ertek(e, "M04", (g("M03") or 0) / g("M01") * 100, "M03 / M01 × 100")
    if g("S03"):
        _ertek(e, "S04", (g("S01") or 0) / g("S03") * 1_000_000, "S01 / S03 × 1 000 000")
