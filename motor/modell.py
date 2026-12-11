"""Közös adatszerkezetek: minden érték a forrásával és a képletével együtt utazik."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Forras:
    fajl: str                 # relatív út a cég mappájához képest
    hely: str = ""            # oldal, sor, mezőnév ("Elszámolt fogyasztás")
    nyers: str = ""           # a kiolvasott eredeti szöveg/érték


@dataclass
class Tetel:
    """Egy dokumentumból kiolvasott nyers tétel (pl. egy havi számla fogyasztása)."""
    tipus: str                # villamos, foldgaz, tavho, viz, gazolaj, benzin, lpg, napelem, hulladek, ...
    mennyiseg: float
    egyseg: str               # eredeti mértékegység (kWh, MJ, GJ, m3, l, db, kg, t ...)
    idoszak_tol: str | None = None
    idoszak_ig: str | None = None
    forras: Forras | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Ertek:
    """Egy kimeneti mező értéke, visszakövethetően."""
    mezo: str
    ertek: Any
    keplet: str = ""                          # olvasható képlet, pl. "Σ havi kWh / 1000"
    forrasok: list[Forras] = field(default_factory=list)
    anomaliak: list[str] = field(default_factory=list)
    megjegyzes: str = ""
    kezi: bool = False                        # hiánypótló kérdésből (tulajdonosi válasz) jött

    def forras_szoveg(self) -> str:
        if self.kezi:
            return "Tulajdonosi válasz (hiánypótló kérdés)"
        if not self.forrasok:
            return self.keplet or "—"
        reszek = [f"{f.fajl}" + (f" – {f.hely}" if f.hely else "") for f in self.forrasok[:3]]
        if len(self.forrasok) > 3:
            reszek.append(f"+{len(self.forrasok) - 3} további dokumentum")
        return "; ".join(reszek) + (f" | {self.keplet}" if self.keplet else "")


@dataclass
class Anomalia:
    kod: str
    leiras: str
    fajl: str = ""
    mezok: list[str] = field(default_factory=list)


@dataclass
class Eredmeny:
    ceg: str
    ertekek: dict[str, Ertek] = field(default_factory=dict)
    anomaliak: list[Anomalia] = field(default_factory=list)
    tetelek: list[Tetel] = field(default_factory=list)
    hianyzo_kerdesek: list[str] = field(default_factory=list)
    dokumentumok: list[dict] = field(default_factory=list)   # leltár: fájl, felismert típus, OCR, kiolvasott tételek

    def anomalia(self, kod: str, leiras: str, fajl: str = "", mezok: list[str] | None = None) -> None:
        if not any(a.kod == kod and a.fajl == fajl for a in self.anomaliak):
            self.anomaliak.append(Anomalia(kod, leiras, fajl, mezok or []))

    def anomalia_kodok(self) -> list[str]:
        return sorted({a.kod for a in self.anomaliak})
