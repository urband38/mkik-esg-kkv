"""A kiírás szándékos buktatóinak felismerése és kezelése (anomáliakódok)."""
from __future__ import annotations

import statistics
from collections import defaultdict

from .modell import Eredmeny

EV = "2025"

LEIRASOK = {
    "HIANYZO_SZAMLA": "Egy időszak számlája hiányzik.",
    "HELYESBITO_SZAMLA": "Helyesbítő számla – az eredetit váltja, nem adódik hozzá.",
    "IDOSZAK_ATNYULIK": "A számla időszaka átnyúlik a tárgyéven, csak a 2025-re eső rész számít.",
    "KIUGRO_ERTEK": "Szokatlanul magas vagy alacsony havi érték.",
    "SZKENNELT_DOKUMENTUM": "Szkennelt dokumentum, OCR-rel olvasva.",
    "NEM_UZEMANYAG_TETEL": "Nem üzemanyag tétel az üzemanyag-kimutatáson (kihagyva).",
    "FLOTTA_VALTOZAS": "Jármű került ki vagy be év közben.",
    "MERTEKEGYSEG_MJ": "Gáz MJ-ban számlázva – MWh-ra váltva.",
    "MERTEKEGYSEG_GJ": "Távhő GJ-ban számlázva – MWh-ra váltva.",
    "MERTEKEGYSEG_TONNA": "Hulladék tonnában megadva.",
    "MERTEKEGYSEG_DARAB_KG": "PB-gáz palackszámban számlázva – kg-ra, majd MWh-ra váltva.",
    "MINIMALBER_ALATT": "Van munkavállaló, akinek az alapbére a minimálbér alatt van.",
}


def _honap(datum: str | None) -> int | None:
    return int(datum[5:7]) if datum and len(datum) >= 7 else None


def ellenoriz_tetelek(e: Eredmeny) -> None:
    csoport = defaultdict(list)
    for t in e.tetelek:
        csoport[t.tipus].append(t)
        egy = t.egyseg.lower()
        if t.tipus == "foldgaz" and egy == "mj":
            e.anomalia("MERTEKEGYSEG_MJ", LEIRASOK["MERTEKEGYSEG_MJ"], t.forras.fajl if t.forras else "")
        if t.tipus == "tavho" and egy == "gj":
            e.anomalia("MERTEKEGYSEG_GJ", LEIRASOK["MERTEKEGYSEG_GJ"], t.forras.fajl if t.forras else "")
        if t.tipus == "lpg" and egy == "db":
            e.anomalia("MERTEKEGYSEG_DARAB_KG", LEIRASOK["MERTEKEGYSEG_DARAB_KG"], t.forras.fajl if t.forras else "")
        if t.idoszak_tol and t.idoszak_ig and (t.idoszak_tol[:4] != EV or t.idoszak_ig[:4] != EV):
            e.anomalia("IDOSZAK_ATNYULIK", LEIRASOK["IDOSZAK_ATNYULIK"], t.forras.fajl if t.forras else "")

    for tipus, tetelek in csoport.items():
        # Helyesbítő számla: ugyanarra az időszakra az utolsó (helyesbítő) érvényes.
        idoszakonkent = defaultdict(list)
        for t in tetelek:
            idoszakonkent[(t.idoszak_tol, t.idoszak_ig)].append(t)
        for (_tol, _ig), lista in idoszakonkent.items():
            if len(lista) > 1 and any(t.meta.get("helyesbito") for t in lista):
                for t in lista:
                    if not t.meta.get("helyesbito"):
                        t.meta["kihagy"] = True
                e.anomalia("HELYESBITO_SZAMLA", LEIRASOK["HELYESBITO_SZAMLA"],
                           next(t.forras.fajl for t in lista if t.meta.get("helyesbito") and t.forras))

        # Hiányzó havi számla
        honapok = {_honap(t.idoszak_tol) for t in tetelek if t.idoszak_tol and t.idoszak_tol[:4] == EV}
        honapok.discard(None)
        if len(honapok) >= 6 and len(honapok) < 12:
            hiany = sorted(set(range(1, 13)) - honapok)
            e.anomalia("HIANYZO_SZAMLA", f"{tipus}: hiányzó hónap(ok): {hiany}", tipus)

        # Kiugró érték
        ertekek = [t.mennyiseg for t in tetelek if not t.meta.get("kihagy")]
        if len(ertekek) >= 6:
            med = statistics.median(ertekek)
            for t in tetelek:
                if med and (t.mennyiseg > 3 * med or t.mennyiseg < med / 3):
                    e.anomalia("KIUGRO_ERTEK", f"{tipus}: {t.mennyiseg} {t.egyseg} (medián {med})",
                               t.forras.fajl if t.forras else "")
