"""Az MKIK-ESG-2026 formátum 54 mezője.

Ha a versenycsomagban lévő mezok.json eltér ettől, az a mérvadó:
a betolt_mezok() azt tölti be, ha megtalálja.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Mezo:
    kod: str
    nev: str
    egyseg: str
    tipus: str  # "szam" | "egesz" | "logikai"
    tizedes: int | None
    suly: int
    hivatkozas: str


_ALAP = [
    ("E01", "Hálózatból vételezett villamos energia", "MWh", "szam", 3, 3, "VSME B3"),
    ("E02", "Saját napelemes termelés, helyben felhasználva", "MWh", "szam", 3, 3, "VSME B3"),
    ("E03", "Földgáz", "MWh", "szam", 3, 3, "VSME B3"),
    ("E04", "Távhő", "MWh", "szam", 3, 3, "VSME B3"),
    ("E05", "Gázolaj", "MWh", "szam", 3, 3, "VSME B3"),
    ("E06", "Benzin", "MWh", "szam", 3, 3, "VSME B3"),
    ("E07", "LPG / PB-gáz", "MWh", "szam", 3, 3, "VSME B3"),
    ("E08", "Teljes energiafelhasználás", "MWh", "szam", 3, 3, "VSME B3 · kérdőív K03"),
    ("E09", "Ebből megújuló", "MWh", "szam", 3, 3, "VSME B3"),
    ("E10", "Ebből nem megújuló", "MWh", "szam", 3, 3, "VSME B3"),
    ("E11", "Megújuló energia aránya", "%", "szam", 1, 3, "VSME B3 · kérdőív K04"),
    ("G01", "Scope 1 kibocsátás", "tCO2e", "szam", 2, 3, "VSME B3 · kérdőív K05"),
    ("G02", "Scope 2 kibocsátás (helyalapú)", "tCO2e", "szam", 2, 3, "VSME B3 · kérdőív K06"),
    ("G03", "Scope 1 + 2 összesen", "tCO2e", "szam", 2, 3, "VSME B3"),
    ("G04", "ÜHG-intenzitás", "tCO2e / millió Ft árbevétel", "szam", 4, 3, "VSME B3"),
    ("T01", "Telephely összterülete", "m²", "egesz", 0, 1, "VSME B5"),
    ("T02", "Beépített vagy burkolt terület", "m²", "egesz", 0, 1, "VSME B5"),
    ("T03", "Telephely védett terület közelében (1 km-en belül)", "–", "logikai", None, 1, "VSME B5 · kérdőív K11"),
    ("V01", "Vízkivétel", "m³", "egesz", 0, 1, "VSME B6 · kérdőív K07"),
    ("H01", "Keletkezett hulladék összesen", "t", "szam", 3, 1, "VSME B7 · kérdőív K08"),
    ("H02", "Ebből veszélyes", "t", "szam", 3, 1, "VSME B7 · kérdőív K09"),
    ("H03", "Ebből nem veszélyes", "t", "szam", 3, 1, "VSME B7"),
    ("H04", "Újrahasznosításra átadott (R2–R11)", "t", "szam", 3, 1, "VSME B7"),
    ("H05", "Energetikai hasznosításra átadott (R1)", "t", "szam", 3, 1, "VSME B7"),
    ("H06", "Ártalmatlanított (D kódok)", "t", "szam", 3, 1, "VSME B7"),
    ("H07", "Újrahasznosítási arány", "%", "szam", 1, 1, "kérdőív K10"),
    ("M01", "Létszám 2025.12.31-én", "fő", "egesz", 0, 1, "VSME B8 · kérdőív K12"),
    ("M02", "Ebből férfi", "fő", "egesz", 0, 1, "VSME B8"),
    ("M03", "Ebből nő", "fő", "egesz", 0, 1, "VSME B8"),
    ("M04", "A nők aránya", "%", "szam", 1, 1, "kérdőív K13"),
    ("M05", "Határozatlan idejű szerződéssel", "fő", "egesz", 0, 1, "VSME B8"),
    ("M06", "Határozott idejű szerződéssel", "fő", "egesz", 0, 1, "VSME B8"),
    ("M07", "Teljes munkaidős", "fő", "egesz", 0, 1, "VSME B8"),
    ("M08", "Részmunkaidős", "fő", "egesz", 0, 1, "VSME B8"),
    ("M09", "2025-ben kilépők", "fő", "egesz", 0, 1, "VSME B8"),
    ("M10", "Fluktuáció", "%", "szam", 1, 1, "VSME B8"),
    ("S01", "Munkabalesetek száma", "db", "egesz", 0, 1, "VSME B9 · kérdőív K14"),
    ("S02", "Halálos munkabalesetek", "db", "egesz", 0, 1, "VSME B9 · kérdőív K15"),
    ("S03", "Ledolgozott órák", "óra", "egesz", 0, 1, "VSME B9"),
    ("S04", "Baleseti ráta", "eset / 1 000 000 óra", "szam", 2, 1, "VSME B9"),
    ("J01", "Minden munkavállaló legalább minimálbért kap", "–", "logikai", None, 1, "VSME B10"),
    ("J02", "Nemek közötti bérszakadék", "%", "szam", 1, 1, "VSME B10"),
    ("J03", "Kollektív szerződés lefedettsége", "%", "szam", 1, 1, "VSME B10 · kérdőív K17"),
    ("J04", "Átlagos képzési óra – férfiak", "óra/fő", "szam", 1, 1, "VSME B10"),
    ("J05", "Átlagos képzési óra – nők", "óra/fő", "szam", 1, 1, "VSME B10"),
    ("J06", "Átlagos képzési óra – összesen", "óra/fő", "szam", 1, 1, "kérdőív K18"),
    ("C01", "Korrupció/vesztegetés miatti elítélések", "db", "egesz", 0, 1, "VSME B11"),
    ("C02", "Korrupció/vesztegetés miatti bírságok", "Ft", "egesz", 0, 1, "VSME B11"),
    ("P01", "Írásos környezetvédelmi szabályzat", "–", "logikai", None, 1, "VSME B2 · kérdőív K01"),
    ("P02", "ISO 14001 tanúsítás", "–", "logikai", None, 1, "VSME B2 · kérdőív K02"),
    ("P03", "Írásos munkavédelmi szabályzat", "–", "logikai", None, 1, "kérdőív K16"),
    ("P04", "Etikai kódex / korrupcióellenes szabályzat", "–", "logikai", None, 1, "kérdőív K19"),
    ("P05", "Visszaélés-bejelentési rendszer", "–", "logikai", None, 1, "kérdőív K21"),
    ("P06", "Beszállítói magatartási kódex", "–", "logikai", None, 1, "kérdőív K22"),
]

MEZOK: dict[str, Mezo] = {m[0]: Mezo(*m) for m in _ALAP}
assert len(MEZOK) == 54


def kerdoiv_kod(mezo: Mezo) -> str | None:
    """A mezőhöz tartozó kérdőív-azonosító (pl. K03), ha van."""
    for resz in mezo.hivatkozas.split("·"):
        resz = resz.strip()
        if resz.startswith("kérdőív"):
            return resz.split()[-1]
    return None


def betolt_mezok(mezok_json: Path | None) -> dict[str, Mezo]:
    """Ha megvan a versenycsomag mezok.json-ja, ellenőrzi, hogy egyezik-e a kódlista."""
    if mezok_json and mezok_json.exists():
        adat = json.loads(mezok_json.read_text(encoding="utf-8"))
        kodok = set(adat.keys()) if isinstance(adat, dict) else {d.get("mezo") or d.get("kod") for d in adat}
        hianyzo = kodok - set(MEZOK)
        if hianyzo:
            raise ValueError(f"A mezok.json ismeretlen mezőket tartalmaz: {sorted(hianyzo)}")
    return MEZOK
