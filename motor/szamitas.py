"""Mutatószámítás a modszertan.md és az emisszios_tenyezok_verseny_konvencio.json szerint.

A tényezők NEM a kódban vannak: az adatok/emisszios_tenyezok.json-ból töltődnek be.
Közbenső értéket nem kerekítünk.
"""
from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path

from .kinyeres import EV, ekezet_nelkul, oszlop
from .modell import Eredmeny, Ertek, Forras, Tetel
from .olvaso import hu_szam

ENERGIA_MEZO = {"villamos_halozat": "E01", "napelem_sajat": "E02", "foldgaz": "E03", "tavho": "E04",
                "gazolaj": "E05", "benzin": "E06", "lpg_l": "E07", "lpg_kg": "E07"}
MINIMALBER = 290_800


def betolt_tenyezok(ut: Path) -> dict:
    return json.loads(ut.read_text(encoding="utf-8"))["tenyezok"]


def _ertek(e: Eredmeny, mezo: str, ertek, keplet: str, forrasok=None, anomaliak=None) -> None:
    regi = e.ertekek.get(mezo)
    if regi and regi.kezi:
        return
    e.ertekek[mezo] = Ertek(mezo, ertek, keplet, list(forrasok or []), list(anomaliak or []))


def _tetelek(e: Eredmeny, tipus: str) -> list[Tetel]:
    return [t for t in e.tetelek if t.tipus == tipus and not t.meta.get("kihagy")]


# ---------------- tisztítás: helyesbítés, hiányzó hónap ----------------

def helyesbites(e: Eredmeny) -> None:
    """Ugyanarra az időszakra eső eredeti + helyesbítő számla közül csak a helyesbítő marad."""
    csoport = defaultdict(list)
    for t in e.tetelek:
        if t.idoszak_tol:
            csoport[(t.tipus, t.idoszak_tol, t.idoszak_ig)].append(t)
    for lista in csoport.values():
        if any(t.meta.get("helyesbito") for t in lista):
            for t in lista:
                if not t.meta.get("helyesbito"):
                    t.meta["kihagy"] = True
                    t.meta["kihagy_ok"] = "helyesbítve"


def _meroallas_arany(*szomszedok: Tetel) -> float:
    """Elszámolt mennyiség / mérőállás-különbség a szomszédos számlákon (kWh-mérőnél 1, gáznál kWh/m³)."""
    aranyok = []
    for t in szomszedok:
        ny, z = t.meta.get("nyito"), t.meta.get("zaro")
        menny = t.meta.get("nyers_mennyiseg", t.mennyiseg)
        if ny is not None and z is not None and z > ny and menny:
            aranyok.append(menny / (z - ny))
    if not aranyok:
        return 1.0
    atlag = sum(aranyok) / len(aranyok)
    return 1.0 if abs(atlag - 1.0) < 0.01 else atlag


def hianyzo_honapok(e: Eredmeny) -> None:
    """Havi számlázásnál a kimaradt hónap a szomszédos számlák mérőállásaiból pótolható."""
    for tipus in ["villamos_halozat", "foldgaz", "tavho", "viz"]:
        lista = sorted([t for t in _tetelek(e, tipus) if t.idoszak_tol], key=lambda t: t.idoszak_tol)
        if len(lista) < 2:
            continue
        for elozo, kov in zip(lista, lista[1:]):
            vege = date.fromisoformat(elozo.idoszak_ig)
            kezd = date.fromisoformat(kov.idoszak_tol)
            if (kezd - vege).days <= 1:
                continue
            zaro, nyito = elozo.meta.get("zaro"), kov.meta.get("nyito")
            fajlok = f"{elozo.forras.fajl} → {kov.forras.fajl}"
            if zaro is not None and nyito is not None and nyito >= zaro:
                # A mérőállás egysége eltérhet az elszámolt mennyiségétől (gáz: m³ ↔ kWh). A szomszédos
                # számlák saját arányával (elszámolt mennyiség / mérőállás-különbség) váltjuk át.
                potlas = (nyito - zaro) * _meroallas_arany(elozo, kov)
                e.tetelek.append(Tetel(tipus, potlas, elozo.egyseg, (vege.replace(day=vege.day)).isoformat(),
                                       kezd.isoformat(),
                                       Forras(kov.forras.fajl, f"Pótolva mérőállásból: (nyitó {nyito:g} − előző záró {zaro:g})"
                                              + (f" × {_meroallas_arany(elozo, kov):.4f} (szomszédos számlák aránya, ELLENŐRIZENDŐ)" if _meroallas_arany(elozo, kov) != 1.0 else ""),
                                              fajlok), {"potolt": True}))
                e.anomalia("HIANYZO_SZAMLA", f"{tipus}: hiányzik a {vege} és {kezd} közötti számla; a mennyiség "
                           f"({potlas:g}) a szomszédos számlák mérőállásaiból pótolva.", kov.forras.fajl)
            else:
                e.anomalia("HIANYZO_SZAMLA", f"{tipus}: hiányzik a {vege} és {kezd} közötti számla, és mérőállásból "
                           "sem pótolható – kérje be a szolgáltatótól.", kov.forras.fajl)
        # hiányzó első/utolsó hónap
        if lista[0].idoszak_tol > f"{EV}-01-01" or lista[-1].idoszak_ig < f"{EV}-12-31":
            if lista[0].idoszak_tol > f"{EV}-01-01" and lista[0].idoszak_tol[:4] == str(EV):
                e.anomalia("HIANYZO_SZAMLA", f"{tipus}: nincs számla az év elejére (első: {lista[0].idoszak_tol}).",
                           lista[0].forras.fajl)
            if lista[-1].idoszak_ig < f"{EV}-12-31" and lista[-1].idoszak_ig[:4] == str(EV):
                e.anomalia("HIANYZO_SZAMLA", f"{tipus}: nincs számla az év végére (utolsó: {lista[-1].idoszak_ig}).",
                           lista[-1].forras.fajl)


def kiugro(e: Eredmeny) -> None:
    """Havi idősorban a szomszédos hónapok átlagától erősen (−35% / +50%) eltérő érték gyanús."""
    for tipus in ["villamos_halozat", "napelem_sajat", "viz"]:  # a fűtés szezonális, ott nem vizsgáljuk
        lista = [t for t in _tetelek(e, tipus) if not t.meta.get("potolt")]
        if any(t.idoszak_tol for t in lista):
            lista.sort(key=lambda t: t.idoszak_tol or "")
        if len(lista) < 6:
            continue
        for a, t, b in zip(lista, lista[1:], lista[2:]):
            szomszed = (a.mennyiseg + b.mennyiseg) / 2
            if szomszed > 0 and (t.mennyiseg < 0.65 * szomszed or t.mennyiseg > 1.5 * szomszed):
                e.anomalia("KIUGRO_ERTEK", f"{tipus}: {t.mennyiseg:g} {t.egyseg} ({t.forras.hely}) erősen eltér a "
                           f"szomszédos hónapok átlagától ({szomszed:g}) – ellenőrizze.", t.forras.fajl)


def flotta_valtozas(e: Eredmeny) -> None:
    lista = {t.meta["rendszam"] for t in e.tetelek if t.tipus == "flotta_jarmu"}
    if not lista:
        return
    tankolt = {t.meta["rendszam"]: t.forras.fajl for t in e.tetelek if t.meta.get("rendszam") and t.tipus != "flotta_jarmu"}
    kivul = sorted(set(tankolt) - lista)
    if kivul:
        e.anomalia("FLOTTA_VALTOZAS", f"Év közben kikerült/beállt jármű: {', '.join(kivul)} – tankolt, de nincs az év "
                   "végi flottalistán; az üzemanyaga a birtoklás idejére beszámít.", tankolt[kivul[0]])


# ---------------- energia és kibocsátás ----------------

def energia(e: Eredmeny, tenyezok: dict) -> None:
    kwh = defaultdict(float)
    kg = defaultdict(float)
    forrasok = defaultdict(list)
    megujulo_kwh = 0.0
    for t in e.tetelek:
        if t.tipus not in ENERGIA_MEZO or t.meta.get("kihagy"):
            continue
        f = tenyezok[t.tipus]
        mezo = ENERGIA_MEZO[t.tipus]
        v_kwh = t.mennyiseg * f["kwh"]
        kwh[mezo] += v_kwh
        kg[f["scope"]] += t.mennyiseg * f["kgco2e"]
        if f.get("megujulo") or t.meta.get("megujulo"):
            megujulo_kwh += v_kwh
        if t.forras:
            forrasok[mezo].append(t.forras)

    leiras = {"E01": "Σ számlák elszámolt kWh / 1000", "E02": "Σ havi helyben felhasznált kWh / 1000",
              "E03": "Σ elszámolt kWh (MJ/3,6; m³×hőérték/3,6) / 1000", "E04": "Σ kWh (GJ × 277,78) / 1000",
              "E05": "Σ liter × 10,0 kWh/l / 1000", "E06": "Σ liter × 9,1 kWh/l / 1000",
              "E07": "Σ kg × 12,8 kWh/kg (palack: db × 11,5 kg) / 1000"}
    for mezo in ["E01", "E02", "E03", "E04", "E05", "E06", "E07"]:
        _ertek(e, mezo, kwh[mezo] / 1000, leiras[mezo], forrasok[mezo])
    e08 = sum(kwh.values()) / 1000
    _ertek(e, "E08", e08, "E01 + E02 + … + E07")
    _ertek(e, "E09", megujulo_kwh / 1000, "saját napelemes felhasználás + származási garanciás zöldáram")
    _ertek(e, "E10", e08 - megujulo_kwh / 1000, "E08 − E09")
    _ertek(e, "E11", (megujulo_kwh / 1000) / e08 * 100 if e08 else 0.0, "E09 / E08 × 100")
    s1, s2 = kg[1] / 1000, kg[2] / 1000
    _ertek(e, "G01", s1, "Σ (mennyiség × kgCO2e tényező) Scope 1 (földgáz, gázolaj, benzin, LPG) / 1000")
    _ertek(e, "G02", s2, "Σ (kWh × kgCO2e tényező) hálózati villamos energia + távhő, helyalapú / 1000")
    _ertek(e, "G03", s1 + s2, "G01 + G02")


# ---------------- víz, hulladék ----------------

def viz_hulladek(e: Eredmeny) -> None:
    viz = _tetelek(e, "viz")
    if viz:
        _ertek(e, "V01", sum(t.mennyiseg for t in viz), "Σ víziközmű-számlák vízfogyasztása (m³)", [t.forras for t in viz])
    h = _tetelek(e, "hulladek")
    if not h:
        return
    fs = [t.forras for t in h]
    osszes = sum(t.mennyiseg for t in h)
    veszelyes = sum(t.mennyiseg for t in h if t.meta["veszelyes"])
    ujra = sum(t.mennyiseg for t in h if t.meta["kezeles"][:1] == "R" and t.meta["kezeles"] not in ("R1", "R12", "R13"))
    r1 = sum(t.mennyiseg for t in h if t.meta["kezeles"] == "R1")
    d = sum(t.mennyiseg for t in h if t.meta["kezeles"][:1] == "D")
    _ertek(e, "H01", osszes, "Σ átadott mennyiség tonnában (kg / 1000)", fs)
    _ertek(e, "H02", veszelyes, "Σ csillaggal (*) jelölt hulladékkód", fs)
    _ertek(e, "H03", osszes - veszelyes, "H01 − H02", fs)
    _ertek(e, "H04", ujra, "Σ R2–R11 kezelési kód", fs)
    _ertek(e, "H05", r1, "Σ R1 kezelési kód", fs)
    _ertek(e, "H06", d, "Σ D kezelési kód", fs)
    _ertek(e, "H07", ujra / osszes * 100 if osszes else 0.0, "H04 / H01 × 100")


# ---------------- munkaerő ----------------

def _datum(v) -> date | None:
    if v is None or v == "":
        return None
    if hasattr(v, "date"):
        return v.date()
    if isinstance(v, date):
        return v
    s = str(v).strip()
    for minta, sorrend in [(r"(\d{4})[.\-/]\s?(\d{1,2})[.\-/]\s?(\d{1,2})", "ymd"),
                           (r"(\d{1,2})[.\-/]\s?(\d{1,2})[.\-/]\s?(\d{4})", "dmy")]:
        m = re.match(minta, s)
        if m:
            a, b, c = (int(x) for x in m.groups())
            try:
                return date(a, b, c) if sorrend == "ymd" else date(c, b, a)
            except ValueError:
                return None
    return None


def _szam(v, alap: float = 0.0) -> float:
    """Excel-cella számként: 400000, '400 000', '400 000 Ft', '40 óra', '38,5' – üresnél az alapérték."""
    if v is None or v == "":
        return alap
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r"-?\d[\d  .]*(?:,\d+)?", str(v))
    return hu_szam(m.group(0).strip()) if m else alap


def munkaero(e: Eredmeny) -> None:
    tabla = next((t for t in e.tetelek if t.tipus == "hr_tabla"), None)
    if tabla:
        fej, sorok, f = tabla.meta["fejlec"], tabla.meta["sorok"], [tabla.forras]
        i = {k: oszlop(fej, *v) for k, v in {
            "nem": ("nem",), "be": ("belepes",), "ki": ("kilepes",), "szerz": ("szerzodes",), "ora": ("heti",),
            "ber": ("alapber", "ber"), "kepz": ("kepzes",), "koll": ("kollektiv",)}.items()}
        # a "nem" oszlop: pontos egyezés a fejlécben
        i["nem"] = next((j for j, c in enumerate(fej) if c.strip() == "nem"), i["nem"])
        nyito, zaro, kilepok = [], [], 0
        ev_eleje, ev_vege = date(EV, 1, 1), date(EV, 12, 31)
        for r in sorok:
            be, ki = _datum(r[i["be"]]), _datum(r[i["ki"]])
            if (be is None or be <= ev_eleje) and (ki is None or ki >= ev_eleje):
                nyito.append(r)
            if (be is None or be <= ev_vege) and (ki is None or ki > ev_vege):
                zaro.append(r)
            if ki and ev_eleje <= ki <= ev_vege:
                kilepok += 1
        nem = lambda r: ekezet_nelkul(str(r[i["nem"]]))
        ferfi = [r for r in zaro if nem(r).startswith("f")]
        no = [r for r in zaro if nem(r).startswith("n")]
        _ertek(e, "M01", len(zaro), "2025.12.31-én munkaviszonyban állók (kilépés nincs vagy 2025 utáni)", f)
        _ertek(e, "M02", len(ferfi), "év végi állomány – férfi", f)
        _ertek(e, "M03", len(no), "év végi állomány – nő", f)
        _ertek(e, "M04", len(no) / len(zaro) * 100 if zaro else 0.0, "M03 / M01 × 100")
        szerz = lambda r: ekezet_nelkul(str(r[i["szerz"]]))
        _ertek(e, "M05", sum(1 for r in zaro if "hatarozatlan" in szerz(r)), "év végi állomány – határozatlan idejű", f)
        _ertek(e, "M06", sum(1 for r in zaro if "hatarozott" in szerz(r) and "hatarozatlan" not in szerz(r)),
               "év végi állomány – határozott idejű", f)
        ora = lambda r: (_szam(r[i["ora"]], 40.0) or 40.0) if i["ora"] is not None else 40.0
        _ertek(e, "M07", sum(1 for r in zaro if ora(r) >= 40), "év végi állomány – heti 40 óra", f)
        _ertek(e, "M08", sum(1 for r in zaro if ora(r) < 40), "év végi állomány – heti 40 óra alatt", f)
        _ertek(e, "M09", kilepok, "2025-ben kilépők", f)
        atlag = (len(nyito) + len(zaro)) / 2
        _ertek(e, "M10", kilepok / atlag * 100 if atlag else 0.0,
               f"kilépők / ((nyitó {len(nyito)} + záró {len(zaro)}) / 2) × 100", f)

        ber = lambda r: _szam(r[i["ber"]])
        alatta = [r for r in zaro if ber(r) < MINIMALBER * ora(r) / 40]
        if alatta:
            e.anomalia("MINIMALBER_ALATT", f"{len(alatta)} munkavállaló alapbére a minimálbér (290 800 Ft × heti óra/40) "
                       f"alatt: {', '.join(str(r[0]) for r in alatta)}.", tabla.forras.fajl, ["J01"])
        _ertek(e, "J01", not alatta, "minden év végi alapbér ≥ 290 800 Ft × (heti óra / 40)", f)
        orabér = lambda r: ber(r) / (ora(r) * 52 / 12)
        if ferfi and no:
            fo = sum(map(orabér, ferfi)) / len(ferfi)
            nn = sum(map(orabér, no)) / len(no)
            _ertek(e, "J02", (fo - nn) / fo * 100, "(férfi átl. órabér − női átl. órabér) / férfi átl. órabér × 100", f)
        if i["koll"] is not None:
            igen = sum(1 for r in zaro if ekezet_nelkul(str(r[i["koll"]])).startswith("igen"))
            _ertek(e, "J03", igen / len(zaro) * 100 if zaro else 0.0, "kollektív szerződés hatálya alá tartozók / M01 × 100", f)
        if i["kepz"] is not None:
            kepz = lambda lst: sum(_szam(r[i["kepz"]]) for r in lst) / len(lst) if lst else 0.0
            _ertek(e, "J04", kepz(ferfi), "Σ képzési óra / fő – férfiak (év végi állomány)", f)
            _ertek(e, "J05", kepz(no), "Σ képzési óra / fő – nők (év végi állomány)", f)
            _ertek(e, "J06", kepz(zaro), "Σ képzési óra / fő – összesen (év végi állomány)", f)

    orak = _tetelek(e, "ledolgozott_ora")
    if orak:
        _ertek(e, "S03", sum(t.mennyiseg for t in orak), "Σ havi ledolgozott órák", [t.forras for t in orak])
    bej = _tetelek(e, "baleset_bejegyzes")
    if bej or orak:
        balesetek = [t for t in bej if t.mennyiseg >= 1 or t.meta.get("halalos")]
        _ertek(e, "S01", len(balesetek), "nyilvántartott esetek ≥ 1 nap munkaképtelenséggel (csak elsősegély nem baleset)",
               [t.forras for t in bej])
        _ertek(e, "S02", sum(1 for t in balesetek if t.meta.get("halalos")), "halálos kimenetelű esetek",
               [t.forras for t in bej])
        s03 = e.ertekek.get("S03")
        if s03 and s03.ertek:
            _ertek(e, "S04", len(balesetek) / float(s03.ertek) * 1_000_000, "S01 / S03 × 1 000 000")


def cegadatok(e: Eredmeny) -> float | None:
    t = next((t for t in e.tetelek if t.tipus == "cegadatok"), None)
    if not t:
        return None
    d = t.meta
    telep = d.get("telephelyek") or []
    if telep:
        _ertek(e, "T01", sum(_szam(x.get("osszterulet_m2")) for x in telep), "Σ telephely összterülete", [t.forras])
        _ertek(e, "T02", sum(_szam(x.get("burkolt_beepitett_terulet_m2")) for x in telep),
               "Σ beépített/burkolt terület", [t.forras])
    return d.get("netto_arbevetel_mft")


def intenzitas(e: Eredmeny, arbevetel_mft: float | None) -> None:
    g03 = e.ertekek.get("G03")
    if g03 and arbevetel_mft:
        _ertek(e, "G04", float(g03.ertek) / arbevetel_mft, f"G03 / nettó árbevétel ({arbevetel_mft} millió Ft)")
