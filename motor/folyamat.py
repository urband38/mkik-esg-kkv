"""A teljes feldolgozás egy cégre: beolvasás → kinyerés → anomáliák → számítás → hiánypótlás."""
from __future__ import annotations

from pathlib import Path

from .anomaliak import ellenoriz_tetelek
from .kerdesek import KERDESEK, ertelmez
from .kinyeres import kinyer
from .modell import Eredmeny, Ertek
from .olvaso import beolvas_mappa
from .szamitas import Tenyezok, energia_es_kibocsatas, szarmaztatott

TAMOGATO = Path(__file__).resolve().parent.parent / "adatok"


def feldolgoz(ceg_mappa: Path, ceg_kod: str, valaszok: dict | None = None,
              tenyezok_ut: Path | None = None) -> Eredmeny:
    e = Eredmeny(ceg=ceg_kod)
    doks = beolvas_mappa(ceg_mappa)
    for dok in doks:
        kinyer(dok, e)

    ellenoriz_tetelek(e)

    # Tulajdonosi válaszok (hiánypótló párbeszéd) – a dokumentumból kiolvasott értéket nem írják felül,
    # csak azt pótolják, ami hiányzik.
    valaszok = valaszok or {}
    seged = {}
    for k in KERDESEK:
        v = ertelmez(k, valaszok.get(k.kulcs))
        if v is None:
            continue
        if k.kulcs.isupper() and len(k.kulcs) == 3 and k.kulcs not in e.ertekek:
            e.ertekek[k.kulcs] = Ertek(k.kulcs, v, kezi=True)
        else:
            seged[k.kulcs] = v

    tenyezok = Tenyezok.betolt(tenyezok_ut or TAMOGATO / "tenyezok.json")
    energia_es_kibocsatas(e, tenyezok, seged.get("ARBEVETEL"))
    szarmaztatott(e)
    return e
