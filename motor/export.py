"""MKIK-ESG-2026 gépi kimenet (JSON és CSV) és formátumellenőrzés."""
from __future__ import annotations

import json
import math
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from .mezok import MEZOK
from .modell import Eredmeny

FORMATUM = "MKIK-ESG-2026"


def _tipusos(kod: str, ertek):
    m = MEZOK[kod]
    if ertek is None or (isinstance(ertek, float) and math.isnan(ertek)):
        return None
    if m.tipus == "logikai":
        if isinstance(ertek, str):
            return ertek.strip().lower() in {"igen", "true", "1", "i", "yes"}
        return bool(ertek)
    if m.tipus == "egesz":  # fél felfelé (modszertan.md), nem banki kerekítés: 2,5 → 3
        return int(Decimal(repr(float(ertek))).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    v = float(ertek)
    if math.isnan(v) or math.isinf(v):
        return None
    # Nem kerekítünk: a kiértékelő a kerekítetlen értéket is elfogadja.
    # A lebegőpontos zajt (pl. 0.30000000000000004) levágjuk.
    return round(v, 9)


def formatum_hibak(adat: dict) -> list[str]:
    """Ugyanazokat a hibákat keresi, amiket a feltöltőfelület elutasít."""
    hibak = []
    if adat.get("formatum") != FORMATUM:
        hibak.append("Hibás 'formatum' mező.")
    if not isinstance(adat.get("ceg"), str) or len(adat["ceg"]) != 2:
        hibak.append("A 'ceg' kétjegyű szöveg legyen (pl. \"04\").")
    ertekek = adat.get("ertekek", {})
    for kod in ertekek:
        if kod not in MEZOK:
            hibak.append(f"Ismeretlen mező: {kod}")
    for kod, m in MEZOK.items():
        if kod not in ertekek or ertekek[kod] is None:
            hibak.append(f"Hiányzó mező: {kod} ({m.nev})")
            continue
        v = ertekek[kod]
        if m.tipus == "logikai" and not isinstance(v, bool):
            hibak.append(f"{kod}: igen/nem (true/false) kell")
        elif m.tipus == "egesz" and (isinstance(v, bool) or not isinstance(v, int)):
            hibak.append(f"{kod}: egész szám kell")
        elif m.tipus == "szam" and (isinstance(v, bool) or not isinstance(v, (int, float))):
            hibak.append(f"{kod}: szám kell (nem szöveg)")
    return hibak


def _alapertek(kod: str):
    """Hiányzó adatnál is típushelyes értéket adunk (különben a feltöltőfelület az egész fájlt elutasítja);
    a felület és a forrás-mező jelzi, hogy ez nem mért adat."""
    t = MEZOK[kod].tipus
    return False if t == "logikai" else (0 if t == "egesz" else 0.0)


def kimenet_dict(eredmeny: Eredmeny, kitolt: bool = True) -> dict:
    ertekek = {}
    forrasok = {}
    for kod in MEZOK:
        e = eredmeny.ertekek.get(kod)
        ertekek[kod] = _tipusos(kod, e.ertek) if e else None
        if e:
            forrasok[kod] = e.forras_szoveg()
        if ertekek[kod] is None and kitolt:
            ertekek[kod] = _alapertek(kod)
            forrasok[kod] = "HIÁNYZÓ ADAT – alapértelmezett érték, a dokumentumokból nem volt kiolvasható"
    return {
        "formatum": FORMATUM,
        "ceg": eredmeny.ceg,
        "ertekek": ertekek,
        "anomaliak": eredmeny.anomalia_kodok(),
        "forrasok": forrasok,
    }


def ment_json(eredmeny: Eredmeny, cel: Path) -> list[str]:
    adat = kimenet_dict(eredmeny)
    cel.write_text(json.dumps(adat, ensure_ascii=False, indent=2), encoding="utf-8")
    return formatum_hibak(adat) + [h for h in formatum_hibak(kimenet_dict(eredmeny, kitolt=False)) if h.startswith("Hiányzó")]


def ment_csv(eredmeny: Eredmeny, cel: Path) -> None:
    adat = kimenet_dict(eredmeny)
    sorok = [f"#formatum;{FORMATUM}", f"#ceg;{adat['ceg']}", "mezo;ertek"]
    for kod, v in adat["ertekek"].items():
        if isinstance(v, bool):
            s = "igen" if v else "nem"
        elif v is None:
            s = ""
        else:
            s = str(v).replace(".", ",")
        sorok.append(f"{kod};{s}")
    sorok.append("#anomaliak;" + ",".join(adat["anomaliak"]))
    cel.write_text("\n".join(sorok) + "\n", encoding="utf-8")
