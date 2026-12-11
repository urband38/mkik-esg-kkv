"""Szabályalapú kinyerés a dokumentumokból, a modszertan.md konvenciói szerint.

A dokumentum típusát a mappanévből/fájlnévből, másodsorban a szövegből ismerjük fel.
Minden kiolvasott mennyiség Tetel-ként, forrással együtt kerül az eredménybe.
"""
from __future__ import annotations

import json
import re
import unicodedata
from datetime import date

from .modell import Eredmeny, Forras, Tetel
from .olvaso import Dokumentum, hu_szam

EV = 2025
EV_ELEJE, EV_VEGE = date(EV, 1, 1), date(EV, 12, 31)

SZAM = r"-?−?\d{1,3}(?:[  .]\d{3})+(?:,\d+)?|-?−?\d+(?:[.,]\d+)?"


def ekezet_nelkul(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")


def szam(s: str) -> float:
    return hu_szam(s.replace("−", "-"))


def felismer_tipus(dok: Dokumentum) -> str:
    ut = ekezet_nelkul(dok.rel)
    nev = ut.rsplit("/", 1)[-1]
    if nev.startswith("00_cegadatok") or nev.endswith("cegadatok.json"):
        return "cegadatok"
    szabalyok = [
        ("napelem", ["napelem", "naperomu", "inverter"]),
        ("tavho", ["tavho", "tavfutes"]),
        ("lpg", ["pb_gaz", "pb-gaz", "lpg", "propan", "palack"]),
        ("foldgaz", ["foldgaz"]),
        ("villamos", ["villamos", "aram"]),
        ("viz", ["viz", "csatorna"]),
        ("uzemanyag", ["uzemanyag", "tankol", "kartya"]),
        ("hulladek", ["hulladek"]),
        ("baleset", ["baleset"]),
        ("hr", ["berszamfejt", "letszam", "/hr/"]),
        ("flotta", ["flotta", "jarmu"]),
    ]
    for tipus, szavak in szabalyok:
        if any(sz in ut for sz in szavak):
            return tipus
    sz = ekezet_nelkul(dok.szoveg[:4000])
    if dok.tablak:  # Excel: a fejléc alapján
        for tipus, kulcs in [("hulladek", "kezelesi kod"), ("baleset", "munkakeptelenseg"), ("napelem", "helyben felhasznalt"),
                             ("hr", "belepes"), ("hr", "ledolgozott"), ("flotta", "rendszam"), ("lpg", "palack")]:
            if kulcs in sz:
                return tipus
    if dok.szkennelt or dok.ut.suffix.lower() == ".pdf":
        from .ocr_uzemanyag import ertelmez_sor
        if sum(1 for sor in dok.szoveg.splitlines() if (r := ertelmez_sor(sor)) and r["termek"]) >= 3:
            return "uzemanyag"
    if dok.ut.suffix.lower() == ".json" and "telephely" in sz:
        return "cegadatok"
    for tipus, kulcs in [("villamos", "villamosenergia"), ("foldgaz", "foldgaz"), ("tavho", "tavho"),
                         ("viz", "vizfogyasztas"), ("uzemanyag", "uzemanyagkartya"), ("lpg", "pb-gaz"), ("lpg", "palack"),
                         ("tavho", "hoszolgaltat"), ("uzemanyag", "tranzakci")]:
        if kulcs in sz:
            return tipus
    return "egyeb"


# ---------------- segédfüggvények ----------------

_DATUM = r"(20\d\d)\.\s?(\d\d)\.\s?(\d\d)\.?"


def idoszak(szoveg: str) -> tuple[date | None, date | None]:
    m = re.search(r"(?i)(?:elsz[aá]mol[aá]si|teljes[ií]t[eé]si|tárgy)?\s*id[oő]szak[^\d]{0,20}" + _DATUM + r"\s*[–-]\s*" + _DATUM, szoveg)
    if not m:
        m = re.search(_DATUM + r"\s*[–-]\s*" + _DATUM, szoveg)
    if not m:
        return None, None
    g = [int(x) for x in m.groups()]
    return date(g[0], g[1], g[2]), date(g[3], g[4], g[5])


def ev_arany(tol: date | None, ig: date | None) -> float:
    """A számlaidőszak tárgyévre eső hányada (napok arányában, mindkét végpont beleszámít)."""
    if not tol or not ig:
        return 1.0
    osszes = (ig - tol).days + 1
    bent = (min(ig, EV_VEGE) - max(tol, EV_ELEJE)).days + 1
    return max(0, bent) / osszes if osszes > 0 else 1.0


def sor_ertek(szoveg: str, cimke: str, egyseg: str) -> tuple[float, str] | None:
    m = re.search(rf"(?im)^.*?{cimke}[^\n\d−-]*?({SZAM})\s*{egyseg}", szoveg)
    if not m:
        return None
    sor = szoveg[m.start():szoveg.find("\n", m.start()) if szoveg.find("\n", m.start()) > 0 else None]
    return szam(m.group(1)), sor.strip()


# előző/halmozott időszaki összehasonlító sor („Előző év azonos időszakának fogyasztása”, „Év eleje óta halmozott”);
# az „előző leolvasás óta” NEM ilyen – az a tárgyidőszak fogyasztása.
_ELOZO = (r"el[oő]z[oő]\s+(?:[eé]v|[eé]vi|id[oő]szak\S*|h[oó]nap\S*|sz[aá]ml\S*)(?!\S*\s+[oó]ta\b)"
          r"|tavaly|m[uú]lt\s+[eé]v|halmozott|kumul|[eé]v\s+elej")  # „előző számla óta” = tárgyidőszak
_MEROSOR = re.compile(r"(?i)m[eé]r[oő][aá]ll[aá]s|m[eé]r[oő]\S*\s+(?:nyit[oó]|z[aá]r[oó])|(?:nyit[oó]|z[aá]r[oó])\s+[aá]ll[aá]s")


def mero_nelkul(szoveg: str) -> str:
    """A szöveg a mérőállás-sorok nélkül – a tág címkéjű kereséshez, hogy ne a mérőállást olvassuk ki.
    (Az egységáras tételsor maradhat: a sor_ertek a mértékegységet közvetlenül a szám után várja, így a
    „5,94 Ft/MJ” nem ad hamis egyezést.)"""
    return "\n".join(x for x in (elozo_nelkul(sor) for sor in szoveg.splitlines() if not _MEROSOR.search(sor)) if x)


def elozo_nelkul(sor: str) -> str:
    """A sor az előző/halmozott időszaki összehasonlítás nélkül: „Tárgyévi 182,4 GJ (előző év: 190,0 GJ)” →
    „Tárgyévi 182,4 GJ”; ha a sor maga az összehasonlítás („Előző év … 41 200 kWh”), üres."""
    m = re.search(r"(?i)" + _ELOZO, sor)
    if not m:
        return sor
    eleje = sor[:m.start()].rstrip(" ([,;–-")
    return eleje if re.search(r"\d", eleje) else ""


def meroallas(szoveg: str, melyik: str) -> float | None:
    r = sor_ertek(szoveg, rf"{melyik}\s+m[eé]r[oő][aá]ll[aá]s", r"(?:kWh|m³|m3|GJ|MJ)")
    return r[0] if r else None


def _tetel(e: Eredmeny, dok, tipus, menny, egys, tol, ig, hely, nyers, **meta) -> Tetel:
    arany = ev_arany(tol, ig)
    if arany < 1:
        e.anomalia("IDOSZAK_ATNYULIK", f"Az időszak ({tol} – {ig}) átnyúlik a tárgyéven; a 2025-re eső "
                   f"{arany:.4f} hányad számít.", dok.rel)
    t = Tetel(tipus, menny * arany, egys, tol.isoformat() if tol else None, ig.isoformat() if ig else None,
              Forras(dok.rel, hely + (f" × {arany:.4f} (napok aránya)" if arany < 1 else ""), nyers),
              {"nyers_mennyiseg": menny, "arany": arany, **meta})
    e.tetelek.append(t)
    return t


# ---------------- nyelvi modelles tartalék ----------------

def llm_tartalek(dok: Dokumentum, e: Eredmeny, tipus: str, mit: str, egyseg: str, szorzo: float = 1.0) -> bool:
    """Ha a szabályok nem találják az értéket, és be van kapcsolva nyelvi modell, az próbálja kiolvasni.
    Csak a dokumentumban szó szerint szereplő sort fogadjuk el (llm.kinyer_ertek ellenőrzi)."""
    from . import llm
    adat = llm.kinyer_ertek(dok.szoveg, f"{mit} ({egyseg})")
    if not adat or adat.get("ertek") is None:
        return False
    tol, ig = idoszak(dok.szoveg)
    kapott = str(adat.get("egyseg", "")).lower()
    if kapott and kapott.replace("³", "3") not in str(adat.get("idezet", "")).lower().replace("³", "3"):
        return False  # az egységnek is az idézett sorban kell állnia (különben ×277,78 is becsúszhat)
    if egyseg == "kWh":
        szorzo *= {"gj": 277.78, "mj": 1 / 3.6, "mwh": 1000.0}.get(kapott, 1.0)
    _tetel(e, dok, tipus, float(adat["ertek"]) * szorzo, egyseg, tol, ig, f"{mit} – nyelvi modell olvasta ki, ELLENŐRIZENDŐ",
           adat["idezet"], llm=True)
    return True


# ---------------- közüzemi számlák ----------------

def villamos(dok: Dokumentum, e: Eredmeny) -> None:
    tol, ig = idoszak(dok.szoveg)
    r = sor_ertek(dok.szoveg, r"elsz[aá]molt\s+fogyaszt[aá]s", "kWh") or sor_ertek(mero_nelkul(dok.szoveg), r"fogyaszt(?:[aá]s|ott)", "kWh")
    if not r:
        r = sor_ertek(dok.szoveg, r"elsz[aá]molt\s+fogyaszt[aá]s", "MWh")
        if r:
            r = (r[0] * 1000, r[1])
    if not r:
        if not llm_tartalek(dok, e, "villamos_halozat", "a számlán elszámolt villamosenergia-fogyasztás", "kWh"):
            e.hianyzo_kerdesek.append(f"{dok.rel}: nem találtam az elszámolt fogyasztást")
        return
    zold = any(re.search(r"(?i)sz[aá]rmaz[aá]si\s+garancia|100\s*%\s*meg[uú]jul", sor)
               and not re.search(r"(?i)\bnem\b|\bnincs|n[eé]lk[uü]l|\b0\s*%", sor) for sor in dok.szoveg.splitlines())
    _tetel(e, dok, "villamos_halozat", r[0], "kWh", tol, ig, "Elszámolt fogyasztás", r[1],
           nyito=meroallas(dok.szoveg, "nyit[oó]"), zaro=meroallas(dok.szoveg, "z[aá]r[oó]"), megujulo=zold)


def foldgaz(dok: Dokumentum, e: Eredmeny) -> None:
    sz = dok.szoveg
    tol, ig = idoszak(sz)
    helyesbito = bool(re.search(r"(?i)helyesb[ií]t[oő]\s+sz[aá]mla", sz))
    if helyesbito:
        r = sor_ertek(sz, r"helyes\s+mennyis[eé]g[^\n]*?/", "kWh") or sor_ertek(sz, r"helyes\s+mennyis[eé]g", "kWh")
        if not r:
            r = sor_ertek(sz, r"helyes\s+mennyis[eé]g[^\n]*?/", "MJ") or sor_ertek(sz, r"helyes\s+mennyis[eé]g", "MJ")
            if r:
                e.anomalia("MERTEKEGYSEG_MJ", "A gázszámla MJ-ban számol: kWh = MJ / 3,6.", dok.rel)
                r = (r[0] / 3.6, r[1])
        if r:
            hz = re.search(r"(?i)helyes\s+z[aá]r[oó]\s+m[eé]r[oő][aá]ll[aá]s:?\s*(" + SZAM + ")", sz)
            _tetel(e, dok, "foldgaz", r[0], "kWh", tol, ig, "Helyes mennyiség (helyesbítő számla)", r[1],
                   helyesbito=True, zaro=szam(hz.group(1)) if hz else None)
            e.anomalia("HELYESBITO_SZAMLA", "Helyesbítő számla: a helyesbített mennyiség érvényes, "
                       "az eredeti számla nem adódik hozzá.", dok.rel)
            return
    nyito, zaro = meroallas(sz, "nyit[oó]"), meroallas(sz, "z[aá]r[oó]")
    r = sor_ertek(sz, r"elsz[aá]molt\s+(?:energia|h[oő]mennyis[eé]g)", "kWh")
    if r:
        _tetel(e, dok, "foldgaz", r[0], "kWh", tol, ig, "Elszámolt energia", r[1], nyito=nyito, zaro=zaro)
        return
    mj = r"MJ(?!\s*/)"  # az „MJ/m³” hőérték, nem energiamennyiség
    r = sor_ertek(sz, r"elsz[aá]molt\s+(?:energia|h[oő]mennyis[eé]g)", mj) or sor_ertek(mero_nelkul(sz), r"(?:energia|mennyis[eé]g)", mj)
    if r:
        e.anomalia("MERTEKEGYSEG_MJ", "A gázszámla MJ-ban számol: kWh = MJ / 3,6.", dok.rel)
        _tetel(e, dok, "foldgaz", r[0] / 3.6, "kWh", tol, ig, "Elszámolt energia (MJ / 3,6)", r[1], nyito=nyito, zaro=zaro)
        return
    m3 = sor_ertek(sz, r"(?:elfogyasztott\s+g[aá]zmennyis[eé]g|g[aá]zmennyis[eé]g|fogyaszt[aá]s)", r"(?:m³|m3)")
    he = sor_ertek(sz, r"h[oő][eé]rt[eé]k", r"MJ/(?:m³|m3)")
    if m3 and he:
        _tetel(e, dok, "foldgaz", m3[0] * he[0] / 3.6, "kWh", tol, ig, "m³ × hőérték / 3,6",
               f"{m3[1]} | {he[1]}", nyito=nyito, zaro=zaro)
        return
    m = re.search(r"(?im)^.*?(?:elsz[aá]molt|energia|mennyis[eé]g)[^\n\d]*?\((kWh|MJ)\)[^\n\d]*?(?<![\d.,])(" + SZAM + r")[ \t]*$",
                  mero_nelkul(sz))
    if m:  # egység a szám előtt: „Elszámolt energia (MJ) 140 019”
        sor = m.group(0).strip()
        if m.group(1).lower() == "mj":
            e.anomalia("MERTEKEGYSEG_MJ", "A gázszámla MJ-ban számol: kWh = MJ / 3,6.", dok.rel)
            _tetel(e, dok, "foldgaz", szam(m.group(2)) / 3.6, "kWh", tol, ig, "Elszámolt energia (MJ / 3,6)", sor,
                   nyito=nyito, zaro=zaro)
        else:
            _tetel(e, dok, "foldgaz", szam(m.group(2)), "kWh", tol, ig, "Elszámolt energia", sor, nyito=nyito, zaro=zaro)
        return
    if not llm_tartalek(dok, e, "foldgaz", "a földgázszámlán elszámolt energia", "kWh"):
        e.hianyzo_kerdesek.append(f"{dok.rel}: nem találtam a földgáz elszámolt energiáját")


_HO_EGYSEG = {"gj": 277.78, "mj": 1 / 3.6, "mwh": 1000.0, "kwh": 1.0}
_HO_CIMKE = r"(?:elsz[aá]molt|fogyaszt|h[oő]mennyis[eé]g|h[oő]fogyaszt|[oö]sszes|h[oő]d[ií]j)"


def _hosorok(szoveg: str) -> list[tuple[float, str, str]]:
    """A távhőszámla hőmennyiség-sorai: (kWh, eredeti egység, sor). Mérőállás- és egységár-sor nélkül;
    az egység a szám után ('45,6 GJ') vagy előtte, zárójelben ('Hőmennyiség (GJ) 45,6') is állhat."""
    sorok = []
    for sor in mero_nelkul(szoveg).splitlines():
        if not re.search(r"(?i)" + _HO_CIMKE, sor) or re.search(r"(?i)teljes[ií]tm[eé]ny|GJ/h|l[eé]gm", sor):
            continue
        sor = elozo_nelkul(sor)  # halmozott vagy előző időszaki összehasonlító érték le
        if not sor:
            continue
        m = (re.search(r"(?i)(?<![\d.,])(" + SZAM + r")\s*(GJ|MJ|MWh|kWh)\b", sor)
             or (not re.search(r"\bFt\b", sor)  # zárójeles egység: pénzösszeg/egységár sorában nem
                 and re.search(r"(?i)\((GJ|MJ|MWh|kWh)\)[^\d\n]*?(?<![\d.,])(" + SZAM + r")", sor)))
        if not m:
            continue
        szam_s, egys = (m.group(1), m.group(2)) if m.group(1)[0].isdigit() or m.group(1)[0] in "-−" else (m.group(2), m.group(1))
        sorok.append((szam(szam_s) * _HO_EGYSEG[egys.lower()], egys, sor.strip()))
    return sorok


def tavho(dok: Dokumentum, e: Eredmeny) -> None:
    tol, ig = idoszak(dok.szoveg)
    meroallasok = {"nyito": meroallas(dok.szoveg, "nyit[oó]"), "zaro": meroallas(dok.szoveg, "z[aá]r[oó]")}
    sorok = _hosorok(dok.szoveg)
    sorok = [x for x in sorok if not re.search(r"(?i)h[oő]d[ií]j", x[2])] or []  # díjsor csak tartalék
    elszamolt = [x for x in sorok if re.search(r"(?i)elsz[aá]molt", x[2]) and not re.search(r"(?i)ebb[oő]l", x[2])]
    osszes = [x for x in sorok if re.search(r"(?i)[oö]sszes", x[2])]
    reszek = list({x[2]: x for x in sorok if re.search(r"(?i)f[uű]t[eé]s|hmv|melegv[ií]z", x[2])
                   and not re.search(r"(?i)ebb[oő]l", x[2])}.values())  # ugyanaz a sor kétszer (pl. 2 oldal) nem duplázódik
    if elszamolt:
        valasztott = [elszamolt[0]]
    elif osszes:
        valasztott = [osszes[0]]
    elif len(reszek) >= 2:
        reszosszeg = sum(x[0] for x in reszek)
        teljes = [x for x in sorok if x not in reszek and abs(x[0] - reszosszeg) <= 1e-6 * max(1.0, reszosszeg)]
        valasztott = teljes[:1] or reszek
    else:
        valasztott = sorok[:1]
    if not valasztott:  # tartalék: a díjtétel sorában álló GJ-mennyiség (pl. „Hődíj 45,5 GJ 7 000 Ft/GJ”)
        for sor in mero_nelkul(dok.szoveg).splitlines():
            m = re.search(r"(?<![\d.,])(" + SZAM + r")\s*GJ\b(?!\s*/)", sor)
            if m and re.search(r"(?i)h[oő]", sor) and not re.search(r"(?i)m[eé]r[oő]|[aá]ll[aá]s|GJ/h", sor):
                valasztott = [(szam(m.group(1)) * 277.78, "GJ", sor.strip())]
                break
    if not valasztott:
        if not llm_tartalek(dok, e, "tavho", "a távhőszámlán elszámolt hőmennyiség", "kWh"):
            e.hianyzo_kerdesek.append(f"{dok.rel}: nem találtam a távhő mennyiségét")
        return
    egysegek = {s[1].lower() for s in valasztott}
    if "gj" in egysegek:
        e.anomalia("MERTEKEGYSEG_GJ", "A távhőszámla GJ-ban számol: 1 GJ = 277,78 kWh.", dok.rel)
    kwh = sum(s[0] for s in valasztott)
    hely = "Elszámolt hő" + (f" ({'/'.join(sorted(egysegek))} → kWh)" if egysegek != {"kwh"} else "") \
        + (f", {len(valasztott)} sor összege" if len(valasztott) > 1 else "")
    _tetel(e, dok, "tavho", kwh, "kWh", tol, ig, hely, " | ".join(s[2] for s in valasztott), **meroallasok)


def viz(dok: Dokumentum, e: Eredmeny) -> None:
    tol, ig = idoszak(dok.szoveg)
    r = sor_ertek(dok.szoveg, r"v[ií]zfogyaszt[aá]s", r"(?:m³|m3)") or sor_ertek(mero_nelkul(dok.szoveg), r"(?:iv[oó]v[ií]z|fogyaszt[aá]s)", r"(?:m³|m3)")
    if not r:
        if not llm_tartalek(dok, e, "viz", "a vízszámlán elszámolt vízfogyasztás", "m3"):
            e.hianyzo_kerdesek.append(f"{dok.rel}: nem találtam a vízfogyasztást")
        return
    _tetel(e, dok, "viz", r[0], "m3", tol, ig, "Vízfogyasztás", r[1],
           nyito=meroallas(dok.szoveg, "nyit[oó]"), zaro=meroallas(dok.szoveg, "z[aá]r[oó]"))


def lpg(dok: Dokumentum, e: Eredmeny) -> None:
    tol, ig = idoszak(dok.szoveg)
    for sor in dok.szoveg.splitlines():
        m = (re.search(r"(" + SZAM + r")\s*(db)\b", sor) or re.search(r"(" + SZAM + r")\s*(kg|l|liter)\b", sor))
        if not m or not re.search(r"(?i)pb|lpg|g[aá]z|palack|propan", sor):
            continue
        if (re.search(r"(?i)bet[eé]td[ií]j|kisz[aá]ll[ií]t[aá]si\s+d[ií]j|fuvard[ií]j|b[eé]rleti\s+d[ií]j|szervizd[ií]j", sor)
                and not re.search(r"(?i)n[eé]lk[uü]l", sor)):
            continue  # a tétel maga a palack betétdíja / kiszállítás díja: nem gázmennyiség
        menny, egys = szam(m.group(1)), m.group(2)
        if egys == "db":
            kg_per = re.search(r"(\d+(?:,\d+)?)\s*kg", sor)
            kg = float(kg_per.group(1).replace(",", ".")) if kg_per else 11.5
            e.anomalia("MERTEKEGYSEG_DARAB_KG", f"PB-gáz palackszámban számlázva: darab × {kg} kg.", dok.rel)
            _tetel(e, dok, "lpg_kg", menny * kg, "kg", tol, ig, f"PB-gáz palack (db × {kg} kg)", sor.strip())
        elif egys == "kg":
            _tetel(e, dok, "lpg_kg", menny, "kg", tol, ig, "PB-gáz (kg)", sor.strip())
        else:
            _tetel(e, dok, "lpg_l", menny, "l", tol, ig, "LPG (liter)", sor.strip())


# ---------------- üzemanyagkártya-kivonat ----------------

TRANZ = re.compile(r"^(20\d\d\.\d\d\.\d\d\.?)\s+(.*?)\s+([A-Z]{2,4}-?\d{2,4})\s+(.+?)\s+(" + SZAM + r")\s*(l|liter|db|kg|alk\.?|szolg\.?)\b",
                   re.IGNORECASE)


def termek_tipus(termek: str) -> str | None:
    t = ekezet_nelkul(termek)
    if any(x in t for x in ["adblue", "mos", "ablak", "folyadek", "motorolaj", "kenoolaj", "kave", "etel", "ital", "matrica", "parkol"]):
        return None
    if "gazolaj" in t or "diesel" in t or "dizel" in t:
        return "gazolaj"
    if re.search(r"\bolaj\b", t):
        return None
    if "benzin" in t or re.search(r"\b9[58]\b|\b100\b", t):
        return "benzin"
    if "lpg" in t or "autogaz" in t:
        return "lpg_l"
    return None


def uzemanyag(dok: Dokumentum, e: Eredmeny) -> None:
    nem_uzemanyag = []
    if dok.szkennelt:
        from .ocr_uzemanyag import ertelmez_sor
        for sor in dok.szoveg.splitlines():
            r = ertelmez_sor(sor)
            if not r:
                continue
            if r["termek"] is None:
                nem_uzemanyag.append(r["termek_nyers"])
                continue
            e.tetelek.append(Tetel(r["termek"], r["mennyiseg"], "l", None, None,
                                   Forras(dok.rel, f"OCR-tranzakció {r['rendszam']}" + ("" if r["megbizhato"] else " – ELLENŐRIZENDŐ"),
                                          r["sor"]), {"rendszam": r["rendszam"], "ocr": True}))
        if nem_uzemanyag:
            e.anomalia("NEM_UZEMANYAG_TETEL", "Nem üzemanyag tételek kihagyva (AdBlue, mosás, ablakmosó stb.).", dok.rel)
        return
    for sor in dok.szoveg.splitlines():
        m = TRANZ.search(sor.strip())
        if not m:
            continue
        _datum, _kut, rendszam, termek, menny, egys = m.groups()
        if not _datum.startswith(str(EV)):
            continue  # a kivonatban szereplő, nem tárgyévi tranzakció
        tipus = termek_tipus(termek)
        if tipus is None:
            nem_uzemanyag.append(termek.strip())
            continue
        t = Tetel(tipus, szam(menny), "l", None, None, Forras(dok.rel, f"Tranzakció {rendszam} {termek.strip()}", sor.strip()),
                  {"rendszam": rendszam})
        e.tetelek.append(t)
    if nem_uzemanyag:
        e.anomalia("NEM_UZEMANYAG_TETEL", "Nem üzemanyag tételek kihagyva: " + ", ".join(sorted(set(nem_uzemanyag))),
                   dok.rel)


# ---------------- Excel-nyilvántartások ----------------

def _ev_kivul(v) -> bool:
    """Igaz, ha a cella egyértelműen nem tárgyévi dátum (2025-ös vagy nem értelmezhető dátum nem esik ki)."""
    if v is None or v == "":
        return False
    if hasattr(v, "year"):
        return v.year != EV
    m = re.search(r"\b(20\d\d)\b", str(v))
    return bool(m) and int(m.group(1)) != EV


def _fejlec_sorok(dok: Dokumentum, kulcsszo: str):
    """Visszaadja (munkalap, fejléc, adatsorok) hármasokat, ahol a fejlécben szerepel a kulcsszó."""
    for lap, sorok in dok.tablak.items():
        for i, s in enumerate(sorok):
            cellak = [ekezet_nelkul(str(c)) if c is not None else "" for c in s]
            if any(kulcsszo in c for c in cellak):
                adat = [r for r in sorok[i + 1:] if r and r[0] is not None and "fiktiv" not in ekezet_nelkul(str(r[0]))]
                yield lap, cellak, adat
                break


def oszlop(fejlec: list[str], *kulcsok: str) -> int | None:
    for k in kulcsok:
        for i, c in enumerate(fejlec):
            if k in c:
                return i
    return None


def napelem(dok: Dokumentum, e: Eredmeny) -> None:
    for kulcs in ("helyben", "sajat felhaszn", "onfogyaszt"):
        if any(True for _ in _fejlec_sorok(dok, kulcs)):
            break
    else:  # nincs helyben felhasznált oszlop: termelés − betáplálás
        for lap, fej, adat in _fejlec_sorok(dok, "betaplal"):
            i_t, i_b = oszlop(fej, "termel"), oszlop(fej, "betaplal")
            if i_t is None:
                return
            for r in adat:
                if isinstance(r[i_t], (int, float)) and isinstance(r[i_b], (int, float)) \
                        and "ossz" not in ekezet_nelkul(str(r[0])):
                    e.tetelek.append(Tetel("napelem_sajat", float(r[i_t]) - float(r[i_b]), "kWh", None, None,
                                           Forras(dok.rel, f"{lap} – {r[0]} – termelés − betáplálás", f"{r[i_t]} − {r[i_b]}")))
            return
        return
    for lap, fej, adat in _fejlec_sorok(dok, kulcs):
        i = oszlop(fej, kulcs)
        for r in adat:
            if isinstance(r[i], (int, float)) and "ossz" not in ekezet_nelkul(str(r[0])):
                e.tetelek.append(Tetel("napelem_sajat", float(r[i]), "kWh", None, None,
                                       Forras(dok.rel, f"{lap} – {r[0]} – Helyben felhasznált", str(r[i]))))
        return


def hulladek(dok: Dokumentum, e: Eredmeny) -> None:
    for lap, fej, adat in _fejlec_sorok(dok, "kezelesi kod"):
        i_kod, i_menny, i_egys = oszlop(fej, "hulladekkod", "hak", "kod"), oszlop(fej, "mennyiseg"), oszlop(fej, "mertekegyseg", "egyseg")
        i_kez, i_vesz = oszlop(fej, "kezelesi kod"), oszlop(fej, "veszelyes")
        egysegek = set()
        i_datum = oszlop(fej, "datum", "atadas", "kelt")
        for r in adat:
            if r[i_menny] is None or ekezet_nelkul(str(r[0])).startswith(("ossz", "mindossz")):
                continue
            if i_datum is not None and _ev_kivul(r[i_datum]):
                continue
            egys = str(r[i_egys]).strip().lower() if i_egys is not None else "t"
            egys = "kg" if egys.startswith(("kg", "kilo")) else ("t" if egys.startswith(("t", "tonna")) else egys)
            egysegek.add(egys)
            menny = float(r[i_menny]) if isinstance(r[i_menny], (int, float)) else szam(str(r[i_menny]))
            tonna = menny / 1000 if egys == "kg" else menny
            kod = str(r[i_kod]) if i_kod is not None else ""
            veszelyes = "*" in kod or (i_vesz is not None and ekezet_nelkul(str(r[i_vesz])).startswith("igen"))
            kezeles = str(r[i_kez]).strip().upper() if i_kez is not None else ""
            e.tetelek.append(Tetel("hulladek", tonna, "t", str(r[1]) if len(r) > 1 else None, None,
                                   Forras(dok.rel, f"{lap} – {r[0]} ({kod}, {kezeles})", f"{menny} {egys}"),
                                   {"veszelyes": "*" in kod, "kezeles": kezeles, "veszelyes_jelolt": veszelyes}))
        if any(u.startswith("t") for u in egysegek) and len(egysegek) > 1:
            e.anomalia("MERTEKEGYSEG_TONNA", "Az igazolásokon vegyesen kg és tonna szerepel – egységesen tonnára váltva.",
                       dok.rel)
        return


def hr(dok: Dokumentum, e: Eredmeny) -> None:
    for lap, fej, adat in _fejlec_sorok(dok, "nem"):
        if oszlop(fej, "belepes") is None:
            continue
        e.tetelek.append(Tetel("hr_tabla", 0, "", meta={"fejlec": fej, "sorok": adat, "lap": lap},
                               forras=Forras(dok.rel, lap)))
    for lap, fej, adat in _fejlec_sorok(dok, "ledolgozott"):
        i = oszlop(fej, "ledolgozott")
        orak = [float(r[i]) for r in adat if isinstance(r[i], (int, float)) and "ossz" not in ekezet_nelkul(str(r[0]))]
        e.tetelek.append(Tetel("ledolgozott_ora", sum(orak), "óra", forras=Forras(dok.rel, f"{lap} – havi összeg", "")))


def baleset(dok: Dokumentum, e: Eredmeny) -> None:
    for lap, fej, adat in _fejlec_sorok(dok, "munkakeptelenseg"):
        i_nap, i_hal = oszlop(fej, "munkakeptelenseg"), oszlop(fej, "halalos")
        i_datum = oszlop(fej, "datum", "idopont")
        for r in adat:
            if i_datum is not None and _ev_kivul(r[i_datum]):
                continue
            nap = r[i_nap]
            try:
                nap = float(nap)
            except (TypeError, ValueError):
                nap = 0.0
            halalos = i_hal is not None and ekezet_nelkul(str(r[i_hal])).startswith("igen")
            e.tetelek.append(Tetel("baleset_bejegyzes", nap, "nap", str(r[0]), None,
                                   Forras(dok.rel, f"{lap} – {r[0]}", " | ".join(str(c) for c in r)),
                                   {"halalos": halalos}))
        return


def flotta(dok: Dokumentum, e: Eredmeny) -> None:
    for lap, fej, adat in _fejlec_sorok(dok, "rendszam"):
        for r in adat:
            if r[0]:
                e.tetelek.append(Tetel("flotta_jarmu", 0, "", forras=Forras(dok.rel, lap), meta={"rendszam": str(r[0]).strip()}))
        return


def cegadatok(dok: Dokumentum, e: Eredmeny) -> None:
    try:
        d = json.loads(dok.szoveg)
    except json.JSONDecodeError:
        return
    e.tetelek.append(Tetel("cegadatok", 0, "", forras=Forras(dok.rel, "cégadatok"), meta=d))


KEZELOK = {"villamos": villamos, "foldgaz": foldgaz, "tavho": tavho, "viz": viz, "lpg": lpg,
           "uzemanyag": uzemanyag, "napelem": napelem, "hulladek": hulladek, "hr": hr, "baleset": baleset,
           "flotta": flotta, "cegadatok": cegadatok}


def kinyer(dok: Dokumentum, e: Eredmeny) -> str:
    tipus = felismer_tipus(dok)
    if dok.szkennelt:
        e.anomalia("SZKENNELT_DOKUMENTUM", "A dokumentum csak képként létezik, OCR-rel olvastuk ki – ellenőrizze.", dok.rel)
    kezelo = KEZELOK.get(tipus)
    if kezelo:
        kezelo(dok, e)
    return tipus
