"""Hiánypótló párbeszéd: egyszerű magyar kérdések azokra az adatokra,
amelyek a dokumentumokból nem olvashatók ki."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Kerdes:
    kulcs: str          # mezőkód vagy segédadat (pl. "ARBEVETEL")
    szoveg: str
    tipus: str          # "szam" | "egesz" | "logikai"
    segitseg: str = ""


KERDESEK = [
    Kerdes("ARBEVETEL", "Mennyi volt a cég 2025-ös nettó árbevétele (millió Ft)?", "szam",
           "A beszámolóban vagy a főkönyvben találja. Ebből számoljuk az ÜHG-intenzitást."),
    Kerdes("T01", "Mekkora a telephely teljes területe (m²)?", "egesz", "A tulajdoni lapon vagy a bérleti szerződésben szerepel."),
    Kerdes("T02", "Ebből mekkora rész beépített vagy burkolt (épület, beton, aszfalt) (m²)?", "egesz"),
    Kerdes("T03", "Van a telephelytől 1 km-en belül védett természeti terület (pl. Natura 2000)?", "logikai",
           "Az ÁNÉR térképen (www.termeszetvedelem.hu) ellenőrizhető."),
    Kerdes("S01", "Hány munkabaleset történt 2025-ben?", "egesz"),
    Kerdes("S02", "Ebből hány volt halálos?", "egesz"),
    Kerdes("J03", "A munkavállalók hány százalékára terjed ki kollektív szerződés?", "szam", "Ha nincs ilyen, írjon 0-t."),
    Kerdes("C01", "Volt-e a cégnek korrupció vagy vesztegetés miatti elítélése? Ha igen, hány?", "egesz"),
    Kerdes("C02", "Fizetett-e a cég korrupció vagy vesztegetés miatti bírságot? Ha igen, összesen hány forintot?", "egesz"),
    Kerdes("P01", "Van a cégnek írásos környezetvédelmi szabályzata?", "logikai"),
    Kerdes("P02", "Rendelkezik a cég ISO 14001 tanúsítással?", "logikai"),
    Kerdes("P03", "Van írásos munkavédelmi szabályzat?", "logikai"),
    Kerdes("P04", "Van etikai kódex vagy korrupcióellenes szabályzat?", "logikai"),
    Kerdes("P05", "Működik visszaélés-bejelentési (panasz-) rendszer?", "logikai"),
    Kerdes("P06", "Van beszállítói magatartási kódex?", "logikai"),
]


def nyitott_kerdesek(meglevo: set[str]) -> list[Kerdes]:
    """Csak azokat kérdezzük, amelyeket a dokumentumokból nem sikerült kitölteni."""
    return [k for k in KERDESEK if k.kulcs not in meglevo]


def ertelmez(kerdes: Kerdes, valasz):
    if valasz in (None, ""):
        return None
    if kerdes.tipus == "logikai":
        if isinstance(valasz, bool):
            return valasz
        return str(valasz).strip().lower() in {"igen", "i", "van", "true", "1", "yes"}
    from .olvaso import hu_szam
    v = hu_szam(str(valasz)) if not isinstance(valasz, (int, float)) else float(valasz)
    return int(round(v)) if kerdes.tipus == "egesz" else v
