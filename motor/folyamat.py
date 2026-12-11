"""A teljes feldolgozás egy cégre: beolvasás → kinyerés → tisztítás → számítás → hiánypótlás."""
from __future__ import annotations

from pathlib import Path

from . import szamitas as sz
from .kerdesek import KERDESEK, ertelmez
from .kinyeres import kinyer
from .modell import Eredmeny, Ertek
from .olvaso import beolvas_mappa

ADATOK = Path(__file__).resolve().parent.parent / "adatok"


def feldolgoz(ceg_mappa: Path, ceg_kod: str, valaszok: dict | None = None,
              tenyezok_ut: Path | None = None) -> Eredmeny:
    e = Eredmeny(ceg=ceg_kod)
    for dok in beolvas_mappa(ceg_mappa):
        elotte = len(e.tetelek)
        if dok.hiba:
            e.hianyzo_kerdesek.append(f"{dok.rel}: a fájl nem olvasható ({dok.hiba}) – ellenőrizze vagy töltse fel újra")
            e.dokumentumok.append({"fajl": dok.rel, "tipus": "olvashatatlan", "szkennelt": False, "tetelek": 0})
            continue
        tipus = kinyer(dok, e)
        e.dokumentumok.append({"fajl": dok.rel, "tipus": tipus, "szkennelt": dok.szkennelt,
                               "tetelek": len(e.tetelek) - elotte})

    sz.helyesbites(e)
    sz.hianyzo_honapok(e)
    sz.kiugro(e)
    sz.flotta_valtozas(e)

    tenyezok = sz.betolt_tenyezok(tenyezok_ut or ADATOK / "emisszios_tenyezok.json")
    sz.energia(e, tenyezok)
    sz.viz_hulladek(e)
    sz.munkaero(e)
    arbevetel = sz.cegadatok(e)

    # Hiánypótló párbeszéd: a tulajdonos válaszai csak azt pótolják, ami a dokumentumokból nem jött ki.
    valaszok = valaszok or {}
    for k in KERDESEK:
        v = ertelmez(k, valaszok.get(k.kulcs))
        if v is None:
            continue
        if k.kulcs == "ARBEVETEL":
            arbevetel = arbevetel or v
        elif k.kulcs not in e.ertekek:
            e.ertekek[k.kulcs] = Ertek(k.kulcs, v, kezi=True)

    sz.intenzitas(e, arbevetel)
    e.hianyzo_kerdesek = [h for h in e.hianyzo_kerdesek]
    return e


def nyitott_kerdesek(e: Eredmeny) -> list:
    """Azok a kérdések, amelyekre a dokumentumokból nem lett válasz."""
    meglevo = set(e.ertekek)
    if "G04" in meglevo:
        meglevo.add("ARBEVETEL")
    return [k for k in KERDESEK if k.kulcs not in meglevo]
