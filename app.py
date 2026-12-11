"""{green.intelligence} – ESG-jelentés kisvállalkozásoknak (Streamlit felület, magyar).

Design: a Green Intelligence ügyfélportál-prototípus (sötét smaragd fejléc, terminálos stílus,
JetBrains Mono + IBM Plex Sans, bal oldali menü, ötlépéses feldolgozási lánc).
"""
from __future__ import annotations

import html
import io
import json
import shutil
import tempfile
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from motor import llm
from motor.anomaliak import LEIRASOK
from motor.export import formatum_hibak, kimenet_dict, ment_csv
from motor.folyamat import feldolgoz, nyitott_kerdesek
from motor.jelentes import FIGYELMEZTETES, fejlesztesi_javaslatok, kerdoiv_pdf, kerdoiv_sorok, kerdoiv_xlsx, pdf_jelentes
from motor.mezok import MEZOK
from motor.modell import Ertek
from motor.olvaso import zip_gyanus

CEGEK = {"01": "Kovászos Kenyér Kft.", "02": "Precízfém Kft.", "03": "Tiszaút Trans Kft.", "04": "PapírPont Nyomda Kft."}
ENGEDELYEZETT = {".zip", ".pdf", ".png", ".jpg", ".jpeg", ".xlsx", ".csv", ".json"}
ZIP_MAX_FAJL, ZIP_MAX_BAJT = 2000, 300 * 1024 * 1024  # zip-bomba védelem
MAX_FELTOLTOTT_FAJL = 500


def regi_ideiglenesek_torlese(perc: int = 60) -> None:
    """A nyilvános demón a feltöltött céges adatok legfeljebb kb. egy óráig maradnak a szerveren."""
    import time
    hatar = time.time() - perc * 60
    for p in Path(tempfile.gettempdir()).glob("*"):
        if p.is_dir() and p.name.startswith(("ceg_", "ki_")):
            try:
                if p.stat().st_mtime < hatar:
                    shutil.rmtree(p, ignore_errors=True)
            except OSError:
                pass
TIPUS_NEV = {"villamos": "villamosenergia-számla", "foldgaz": "földgázszámla", "tavho": "távhőszámla", "viz": "víziközmű-számla",
             "lpg": "PB-gáz számla", "uzemanyag": "üzemanyagkártya-kivonat", "napelem": "napelemes termelés",
             "hulladek": "hulladékátadási igazolások", "hr": "bérszámfejtés / létszám", "baleset": "munkabaleseti napló",
             "flotta": "flottalista", "cegadatok": "cégadatok", "egyeb": "nem felismert"}
FEJEZETEK = [("P", "B2 · szabályzatok"), ("E", "B3 · energia"), ("G", "B3 · üvegházhatású gázok"), ("T", "B5 · telephely"),
             ("V", "B6 · víz"), ("H", "B7 · hulladék"), ("M", "B8 · munkavállalók"), ("S", "B9 · munkabiztonság"),
             ("J", "B10 · bér és képzés"), ("C", "B11 · korrupció")]
MENU = [("attekintes", "◇", "Áttekintés"), ("dokumentumok", "↑", "Dokumentumok"), ("hianypotlas", "?", "Hiánypótlás"),
        ("ellenorzes", "!", "Ellenőrzés"), ("kimenetek", "↓", "Kimenetek"), ("modszertan", "{}", "Módszertan és adatvédelem")]

st.set_page_config(page_title="{green.intelligence} · ESG-jelentés", page_icon="🟢", layout="wide",
                   initial_sidebar_state="expanded")

# ------------------------------------------------------------------ design
LOGO = '<span class="gi-logo"><b>{</b>green<b>.</b>intelligence<b>}</b></span>'
st.markdown("""
<link href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@300;400;500;600&family=JetBrains+Mono:wght@300;400;500;700&display=swap&subset=latin-ext" rel="stylesheet">
<style>
:root{--bg:#F2F8F4;--card:#FFFFFF;--card2:#F2F8F4;--ink:#0A1F17;--mute:#46594F;--line:#D6E8DE;--acc:#0E9F6E;
 --dark:#04140F;--neon:#5EE6A8;--warn:#B4532A;--warnBg:#FDF1EA;--mono:'JetBrains Mono',ui-monospace,monospace}
html,body,.stMarkdown,p,li,label,input,textarea{font-family:'IBM Plex Sans',system-ui,sans-serif}
.stApp{background:var(--bg);color:var(--ink)}
h1,h2,h3,h4{font-family:var(--mono)!important;font-weight:500!important;letter-spacing:-.04em;color:var(--ink)}
header[data-testid="stHeader"]{background:var(--dark);border-bottom:3px solid var(--acc)}
header[data-testid="stHeader"] *{color:#E6F5EC}
.block-container{padding-top:4.2rem;max-width:1280px}
section[data-testid="stSidebar"]{background:var(--card);border-right:1px solid var(--line)}
.gi-side-logo{background:var(--dark);margin:-1rem -1rem 1rem;padding:18px 16px;border-bottom:3px solid var(--acc)}
.gi-logo{font:500 19px var(--mono);letter-spacing:-.04em;color:#E6F5EC;white-space:nowrap}.gi-logo b{color:var(--neon);font-weight:500}
.gi-grp{font:11.5px var(--mono);color:var(--mute);padding:12px 4px 6px}
section[data-testid="stSidebar"] div[role="radiogroup"] label{padding:9px 10px;border-radius:8px;margin:1px 0;width:100%}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover{background:var(--card2)}
section[data-testid="stSidebar"] div[role="radiogroup"] label:has(input:checked){background:var(--card2);box-shadow:inset 3px 0 0 var(--acc);font-weight:500}
section[data-testid="stSidebar"] div[role="radiogroup"] label > div:first-child{display:none}
section[data-testid="stSidebar"] div[role="radiogroup"] p{font-size:14.5px}
.gi-ph .k{font:12.5px var(--mono);color:var(--mute)}.gi-ph .k b{color:var(--acc);font-weight:500}
.gi-ph .h{font:500 clamp(24px,3vw,32px)/1.15 var(--mono);letter-spacing:-.04em;margin:6px 0 20px;color:var(--ink)}
[data-testid="stToolbar"],[data-testid="stDecoration"],#MainMenu{display:none!important}
section[data-testid="stSidebar"] [data-testid="stRadio"] label > div:first-child:not(:last-child){display:none}
section[data-testid="stSidebar"] [data-baseweb="radio"] > div:first-child{display:none}.gi-ph .h span{font-weight:300;color:var(--acc)}
.gi-card{background:var(--card);border:1px solid var(--line);border-radius:12px;overflow:hidden;margin-bottom:16px}
.gi-fh{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;font:12px var(--mono);padding:10px 16px;border-bottom:1px solid var(--line);background:var(--card2);color:var(--mute)}
.gi-fh em{font-style:normal;color:var(--acc)}
.gi-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin-bottom:16px}
.gi-kpis .gi-card{margin:0}
.gi-kpi .n{font:500 32px/1 var(--mono);letter-spacing:-.05em;padding:16px 16px 4px;color:var(--acc)}
.gi-kpi .n small{font-size:13px;color:var(--mute);letter-spacing:0;margin-left:5px}
.gi-kpi .t{padding:0 16px 16px;color:var(--mute);font-size:14px}
.gi-kpi.w .n{color:var(--warn)}
.gi-flow{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));padding:22px 18px}
.gi-st{position:relative;text-align:center;padding:0 6px}
.gi-st::before{content:"";position:absolute;top:15px;left:-50%;right:50%;height:2px;background:linear-gradient(90deg,var(--line),var(--acc))}
.gi-st:first-child::before{display:none}
.gi-st .d{position:relative;width:32px;height:32px;border-radius:50%;margin:0 auto 10px;display:grid;place-items:center;background:var(--card);border:2px solid var(--line);font:600 12px var(--mono);color:var(--mute)}
.gi-st.ok .d{border-color:var(--acc);color:#fff;background:var(--acc)}
.gi-st b{display:block;font:500 13.5px var(--mono)}.gi-st small{display:block;color:var(--mute);font-size:12.5px;line-height:1.35;margin-top:4px}
.gi-pill{display:inline-flex;align-items:center;gap:6px;font:500 12px var(--mono);border-radius:20px;padding:3px 10px;white-space:nowrap;background:var(--card2);color:var(--mute)}
.gi-pill.ok{background:#E3F6EC;color:#0B7A54}.gi-pill.w{background:var(--warnBg);color:var(--warn)}
.gi-ai{background:var(--dark);color:#BFD6C9;border-radius:12px;padding:12px 16px;font:12.5px/1.6 var(--mono);margin-bottom:18px;border-left:3px solid var(--neon)}
.gi-ai b{color:var(--neon);font-weight:500}
table.gi{width:100%;border-collapse:collapse;font-size:14px}
table.gi th,table.gi td{text-align:left;padding:9px 14px;border-bottom:1px solid var(--line);vertical-align:top}
table.gi th{font:500 11.5px var(--mono);color:var(--mute);background:var(--card2);position:sticky;top:0}
table.gi td.r{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap;font-family:var(--mono)}
table.gi td.src{font:11.5px var(--mono);color:var(--mute);overflow-wrap:anywhere}
table.gi tr:last-child td{border-bottom:0}
.gi-src{font:11.5px var(--mono);color:var(--mute);border:1px solid var(--line);border-radius:4px;padding:2px 7px}
.stButton>button,.stDownloadButton>button,.stFormSubmitButton>button{font-family:var(--mono)!important;border-radius:8px!important;min-height:44px}
.stButton>button[kind="primary"],.stFormSubmitButton>button[kind="primary"],.stDownloadButton>button[kind="primary"]{background:var(--acc)!important;border-color:var(--acc)!important;color:#fff!important}
[data-testid="stFileUploaderDropzone"]{border:2px dashed var(--line);background:var(--card);border-radius:12px;padding:30px}
pre.gi-pv{margin:0;padding:16px;font:12.5px/1.6 var(--mono);overflow:auto;max-height:360px;background:var(--dark);color:#BFD6C9;border-radius:8px}
</style>
""", unsafe_allow_html=True)


def ph(szam: str, cim: str, alcim: str) -> None:
    st.markdown(f'<div class="gi-ph"><div class="k"><b>{html.escape(szam)}</b> // {html.escape(cim.lower())}</div>'
                f'<div class="h">{html.escape(cim)}. <span>{html.escape(alcim)}</span></div></div>', unsafe_allow_html=True)


def kartya(fej: str, tartalom: str, jobb: str = "") -> None:
    st.markdown(f'<div class="gi-card"><div class="gi-fh"><span>{fej}</span><em>{jobb}</em></div>{tartalom}</div>',
                unsafe_allow_html=True)


def hu(x, d=1) -> str:
    return "–" if x is None else f"{x:,.{d}f}".replace(",", " ").replace(".", ",")


# ------------------------------------------------------------------ állapot
S = st.session_state
S.setdefault("valaszok", {})
S.setdefault("ceg_kod", "04")
S.setdefault("nezet", "attekintes")
if S.get("ceg_kell"):  # a cégadatokból felismert cég
    S.ceg_kod = S.pop("ceg_kell")
if S.get("ugras_kell"):  # űrlap után navigálás (a menü-widget előtt kell beállítani)
    S.nezet = S.pop("ugras_kell")


def ugras(hova: str) -> None:
    S.nezet = hova


# ------------------------------------------------------------------ oldalsáv
with st.sidebar:
    st.markdown(f'<div class="gi-side-logo">{LOGO}</div>', unsafe_allow_html=True)
    e0 = S.get("eredmeny")
    nyitott_db = len(nyitott_kerdesek(S.alap)) if S.get("alap") else 0
    jelzes = {"hianypotlas": f"  · {nyitott_db} kérdés" if e0 and nyitott_db and not S.get("valaszok_rogzitve") else "",
              "ellenorzes": f"  · {len(e0.anomalia_kodok())} ⚠" if e0 and e0.anomalia_kodok() else ""}
    st.markdown('<div class="gi-grp">// esg-jelentés</div>', unsafe_allow_html=True)
    st.radio("Menü", [m[0] for m in MENU], key="nezet", label_visibility="collapsed",
             format_func=lambda k: next(f"{ic}  {nev}{jelzes.get(k, '')}" for kk, ic, nev in MENU if kk == k))
    st.markdown('<div class="gi-grp">// cég</div>', unsafe_allow_html=True)
    st.selectbox("Cég", list(CEGEK), key="ceg_kod", format_func=lambda k: f"{k} – {CEGEK[k]}", label_visibility="collapsed")
    szint, szoveg = llm.adatkezeles_allapot()
    st.markdown(f'<div class="gi-grp">// adatkezelés</div><span class="gi-pill {"ok" if szint == "helyi" else "w"}">'
                f'{"🔒 helyben fut" if szint == "helyi" else "⚠ külső modell"}</span>', unsafe_allow_html=True)
    st.caption(szoveg)

st.markdown(f'<div class="gi-ai"><b>// MI-asszisztens</b> · {html.escape(FIGYELMEZTETES)}</div>', unsafe_allow_html=True)

e = S.get("eredmeny")
cegnev = CEGEK.get(S.ceg_kod, S.ceg_kod)


def v(k):
    x = e.ertekek.get(k) if e else None
    try:
        return float(x.ertek) if x and x.ertek is not None else None
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ 01 áttekintés
def nezet_attekintes():
    ph("01", "Áttekintés", f"Itt tart a(z) {cegnev} ESG-jelentése.")
    if not e:
        st.markdown('<div class="gi-card" style="padding:28px;text-align:center;color:#46594F">Még nincs feltöltött '
                    'dokumentum. Kezdd a <b>Dokumentumok</b> menüpontban: egy ZIP-ben feltöltöd a cég számláit és '
                    'nyilvántartásait, a többit az eszköz elvégzi.</div>', unsafe_allow_html=True)
        st.button("↑ Dokumentumok feltöltése", type="primary", on_click=ugras, args=("dokumentumok",))
    nyitott = len(nyitott_kerdesek(S.alap)) if S.get("alap") else 0
    kitoltve = sum(1 for k in MEZOK if e and k in e.ertekek)
    buktato = len(e.anomalia_kodok()) if e else 0
    st.markdown(f'''<div class="gi-kpis">
<div class="gi-card gi-kpi"><div class="gi-fh"><span>energia.osszes</span></div><div class="n">{hu(v("E08"))}<small>MWh</small></div><div class="t">teljes energiafelhasználás</div></div>
<div class="gi-card gi-kpi"><div class="gi-fh"><span>uhg.scope1+2</span></div><div class="n">{hu(v("G03"))}<small>t CO₂e</small></div><div class="t">üvegházhatású gáz</div></div>
<div class="gi-card gi-kpi"><div class="gi-fh"><span>megujulo.arany</span></div><div class="n">{hu(v("E11"))}<small>%</small></div><div class="t">megújuló energia</div></div>
<div class="gi-card gi-kpi"><div class="gi-fh"><span>mutatok.kesz</span></div><div class="n">{kitoltve}<small>/ 54</small></div><div class="t">mutató kitöltve</div></div>
<div class="gi-card gi-kpi {"w" if buktato else ""}"><div class="gi-fh"><span>buktatok</span></div><div class="n">{buktato}<small>féle</small></div><div class="t">felismert eltérés</div></div>
</div>''', unsafe_allow_html=True)
    lepesek = [("Beolvasás", "PDF, Excel, szkennelt kép", bool(e)),
               ("Felismerés", "szabályok + OCR, forrással", bool(e and e.tetelek)),
               ("Hiánypótlás", "amit a papír nem mond el", bool(e) and (nyitott == 0 or bool(S.get("valaszok_rogzitve")))),
               ("Számítás", "modszertan.md + tényezők", kitoltve == 54),
               ("Kimenet", "PDF · kérdőív · JSON", bool(S.get("letoltve")))]
    flow = "".join(f'<div class="gi-st {"ok" if ok else ""}"><span class="d">{"✓" if ok else i + 1}</span><b>{n}</b>'
                   f'<small>{s}</small></div>' for i, (n, s, ok) in enumerate(lepesek))
    kartya("pipeline · így készül a jelentés", f'<div class="gi-flow">{flow}</div>', "5 lépés")
    if e:
        kovetkezo = next((h for h, ok in [("dokumentumok", lepesek[0][2]), ("hianypotlas", lepesek[2][2]),
                                          ("ellenorzes", not buktato and False), ("kimenetek", lepesek[4][2])] if not ok),
                         "kimenetek")
        st.button(f"→ Következő lépés: {next(n for k, _, n in MENU if k == kovetkezo)}", type="primary",
                  on_click=ugras, args=(kovetkezo,))
        jav = fejlesztesi_javaslatok(e)
        if jav:
            kartya("javaslatok · fejlesztési lehetőségek",
                   '<div style="padding:14px 18px"><ul style="margin:0;padding-left:18px;display:grid;gap:6px">'
                   + "".join(f"<li>{html.escape(j)}</li>" for j in jav) + "</ul></div>", "tájékoztató jellegű")


# ------------------------------------------------------------------ 02 dokumentumok
def nezet_dokumentumok():
    ph("02", "Dokumentumok", "Dobd ide a számlákat – a többi a mi dolgunk.")
    feltoltott = st.file_uploader(
        "A cég dokumentumai egy ZIP-ben (mappaszerkezettel együtt), vagy egyenként: PDF- és képszámlák, Excel-táblák",
        type=[k.lstrip(".") for k in sorted(ENGEDELYEZETT)], accept_multiple_files=True)
    st.caption("Áram-, gáz-, távhő-, víz-, üzemanyagkártya- és PB-gáz-számlák · bér- és létszámösszesítő · baleseti napló · "
               "hulladékátadási igazolások · flottalista · napelemes termelés · cégadatok. A tulajdonos válaszait nem "
               "fájlból olvassuk be: azokat a Hiánypótlás lépésben kérdezzük meg.")
    if feltoltott:
        kulcs = tuple((f.name, f.size) for f in feltoltott)
        if S.get("feltoltes_kulcs") != kulcs:
            if S.get("mappa_gyoker"):
                shutil.rmtree(S.mappa_gyoker, ignore_errors=True)  # az előző feltöltés adatai ne maradjanak a szerveren
            regi_ideiglenesek_torlese()
            if len(feltoltott) > MAX_FELTOLTOTT_FAJL or sum(f.size for f in feltoltott) > ZIP_MAX_BAJT:
                st.error(f"Egyszerre legfeljebb {MAX_FELTOLTOTT_FAJL} fájl és összesen {ZIP_MAX_BAJT // 2**20} MB tölthető fel.")
                st.stop()
            mappa = Path(tempfile.mkdtemp(prefix="ceg_"))
            S.mappa_gyoker = str(mappa)
            keret = ZIP_MAX_BAJT  # az összes ZIP kibontott méretére közös keret
            for f in feltoltott:
                nev = Path(f.name.replace("\\", "/").replace("\x00", "")).name  # csak a fájlnév: ../ vagy abszolút út kizárva
                kit = Path(nev).suffix.lower()
                if not nev or nev in (".", "..") or kit not in ENGEDELYEZETT or len(nev.encode()) > 200:
                    st.warning(f"Kihagyott fájl (nem támogatott típus vagy név): {nev[:80] or '?'}")
                    continue
                try:
                    if kit == ".zip":
                        with zipfile.ZipFile(io.BytesIO(f.getvalue())) as z:
                            if zip_gyanus(z, keret, ZIP_MAX_FAJL):
                                st.error("A ZIP túl nagy vagy gyanúsan tömörített (zip-bomba védelem) – nem bontottuk ki.")
                                continue
                            keret -= sum(t.file_size for t in z.infolist())
                            z.extractall(mappa)
                    elif nev != "tulajdonosi_valaszok.md":
                        (mappa / nev).write_bytes(f.getvalue())
                except (zipfile.BadZipFile, OSError, ValueError, RuntimeError) as hiba:
                    st.warning(f"A(z) {nev[:80]} nem dolgozható fel ({type(hiba).__name__}) – kihagytuk.")
            elemek = [p for p in mappa.iterdir() if not p.name.startswith(("__MACOSX", "."))]
            if len(elemek) == 1 and elemek[0].is_dir():
                mappa = elemek[0]
            with st.spinner("Feldolgozás: beolvasás → felismerés (OCR) → számítás → ellenőrzés…"):
                S.update(feltoltes_kulcs=kulcs, mappa=str(mappa), valaszok={}, valaszok_rogzitve=False, letoltve=False)
                kod = S.ceg_kod
                alap = feldolgoz(mappa, kod, {})
                cd = next((t.meta for t in alap.tetelek if t.tipus == "cegadatok"), {})
                talalt = next((k for k, n in CEGEK.items() if n == cd.get("cegnev")), None)
                if talalt and talalt != kod:
                    alap.ceg = talalt
                    S.ceg_kell = talalt
                S.alap = alap
                S.eredmeny = alap
            st.rerun()
    if e:
        sorok = []
        for d in e.dokumentumok:
            ok = d["tetelek"] or d["tipus"] in ("flotta", "cegadatok")
            allapot = '<span class="gi-pill ok">✓ feldolgozva</span>' if ok else '<span class="gi-pill w">! nincs adat</span>'
            ocr = ' <span class="gi-pill">OCR</span>' if d["szkennelt"] else ""
            sorok.append(f'<tr><td class="src">{html.escape(d["fajl"])}</td><td>{TIPUS_NEV.get(d["tipus"], d["tipus"])}{ocr}'
                         f'</td><td class="r">{d["tetelek"]}</td><td>{allapot}</td></tr>')
        kartya("queue · beolvasott dokumentumok", '<div style="overflow:auto;max-height:440px"><table class="gi">'
               '<tr><th>fájl</th><th>felismert típus</th><th>tétel</th><th>állapot</th></tr>' + "".join(sorok)
               + "</table></div>", f"{len(e.dokumentumok)} fájl")
        st.button("→ Tovább a hiánypótlásra", type="primary", on_click=ugras, args=("hianypotlas",))


# ------------------------------------------------------------------ 03 hiánypótlás
def nezet_hianypotlas():
    ph("03", "Hiánypótlás", "Néhány kérdés, amire a papír nem felel.")
    if not S.get("alap"):
        st.info("Előbb tölts fel dokumentumokat a Dokumentumok menüpontban.")
        return
    nyitott = nyitott_kerdesek(S.alap)
    st.caption(f"A dokumentumokból {sum(1 for k in MEZOK if k in S.alap.ertekek)} / 54 mutatót olvastunk ki vagy "
               "számoltunk ki. A maradékhoz egyszerű kérdések jönnek – ha valamit nem tudsz, hagyd üresen.")
    if not nyitott:
        st.success("Minden adat megvan a dokumentumokból.")
        return
    with st.form("kerdesek"):
        cols = st.columns(2)
        for i, k in enumerate(nyitott):
            with cols[i % 2]:
                elozo = S.valaszok.get(k.kulcs)
                if k.tipus == "logikai":
                    opciok = ["—", "igen", "nem"]
                    val = st.radio(k.szoveg, opciok, horizontal=True, key=f"q_{k.kulcs}", help=k.segitseg or None,
                                   index=opciok.index(elozo) if elozo in opciok else 0)
                    S.valaszok[k.kulcs] = None if val == "—" else val
                else:
                    S.valaszok[k.kulcs] = st.text_input(k.szoveg, key=f"q_{k.kulcs}", help=k.segitseg or None,
                                                        value=str(elozo or ""))
        if st.form_submit_button("✓ Válaszok rögzítése", type="primary", use_container_width=True):
            S.eredmeny = feldolgoz(Path(S.mappa), S.alap.ceg, S.valaszok)
            S.valaszok_rogzitve = True
            S.ugras_kell = "ellenorzes"
            st.rerun()


# ------------------------------------------------------------------ 04 ellenőrzés
def nezet_ellenorzes():
    ph("04", "Ellenőrzés", "Minden szám mellett ott a forrása.")
    if not e:
        st.info("Előbb tölts fel dokumentumokat a Dokumentumok menüpontban.")
        return
    if e.anomaliak:
        kartya("buktatok · amire figyeltünk", "", f"{len(e.anomalia_kodok())} féle")
        for kod in e.anomalia_kodok():
            lista = [a for a in e.anomaliak if a.kod == kod]
            with st.expander(f"⚠ {kod} — {LEIRASOK.get(kod, '')} ({len(lista)})"):
                for a in lista:
                    st.markdown(f"- `{a.fajl}` – {a.leiras}")
    kartya("mutatok · VSME alapmodul", "", "javítható")
    st.caption("Ha valamit javítanál, írd át az „Érték” oszlopban: a javított érték „kézi javítás” jelöléssel kerül a jelentésbe.")
    for prefix, cim in FEJEZETEK:
        kodok = [k for k in MEZOK if k[0] == prefix]
        hiany = sum(1 for k in kodok if k not in e.ertekek)
        with st.expander(f"{cim}" + (f"  ·  ⚠ {hiany} hiányzik" if hiany else "  ·  ✓"), expanded=prefix in ("E", "G")):
            sorok = []
            for kod in kodok:
                m, ert = MEZOK[kod], e.ertekek.get(kod)
                ertek = ert.ertek if ert else None
                megj = ("" if ertek is None else str(round(ertek, 6)) if isinstance(ertek, float) else
                        ("igen" if ertek is True else "nem" if ertek is False else str(ertek)))
                sorok.append({"Kód": kod, "Mutató": m.nev, "Érték": megj,
                              "Egység": m.egyseg,
                              "Állapot": "⚠ hiányzik" if ertek is None else ("✎ kézi" if ert.kezi else "✓"),
                              "Forrás és képlet": ert.forras_szoveg() if ert else ""})
            df = pd.DataFrame(sorok)
            szerk = st.data_editor(df, disabled=["Kód", "Mutató", "Egység", "Állapot", "Forrás és képlet"],
                                   hide_index=True, use_container_width=True, key=f"szerk_{prefix}",
                                   column_config={"Forrás és képlet": st.column_config.TextColumn(width="large")})
            for i, sor in szerk.iterrows():
                uj, regi = sor["Érték"], df.loc[i, "Érték"]
                if uj is None or (isinstance(uj, float) and pd.isna(uj)) or uj == "" or str(uj) == str(regi):
                    continue
                e.ertekek[sor["Kód"]] = Ertek(sor["Kód"], uj, "Kézi javítás a felületen", kezi=True)
    st.button("→ Tovább a kimenetekhez", type="primary", on_click=ugras, args=("kimenetek",))


# ------------------------------------------------------------------ 05 kimenetek
def nezet_kimenetek():
    ph("05", "Kimenetek", "A vége egy fájl, amit letöltesz.")
    if not e:
        st.info("Előbb tölts fel dokumentumokat a Dokumentumok menüpontban.")
        return
    adat = kimenet_dict(e)
    hianyok = [h for h in formatum_hibak(kimenet_dict(e, kitolt=False)) if h.startswith("Hiányzó")]
    if hianyok:
        st.warning("Hiányzó adatok – a gépi fájlban helyettük alapértelmezett (0 / nem) érték áll:\n\n"
                   + "\n".join(f"- {h}" for h in hianyok[:20]))
    ki = Path(tempfile.mkdtemp(prefix="ki_"))
    pdf_jelentes(e, cegnev, ki / "j.pdf")
    kerdoiv_xlsx(e, cegnev, ki / "k.xlsx")
    kerdoiv_pdf(e, cegnev, ki / "k.pdf")
    ment_csv(e, ki / "k.csv")
    k = S.ceg_kod
    fajlok = [("PDF", "Fenntarthatósági jelentés – VSME alapmodul", (ki / "j.pdf").read_bytes(), f"{k}_vsme_jelentes.pdf", "application/pdf"),
              ("XLSX", "Beszállítói ESG-kérdőív (Excel)", (ki / "k.xlsx").read_bytes(), f"{k}_kerdoiv.xlsx",
               "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
              ("PDF", "Beszállítói ESG-kérdőív (PDF)", (ki / "k.pdf").read_bytes(), f"{k}_kerdoiv.pdf", "application/pdf"),
              ("JSON", "Gépi kimenet – MKIK-ESG-2026", json.dumps(adat, ensure_ascii=False, indent=2).encode(), f"{k}_kimenet.json", "application/json"),
              ("CSV", "Gépi kimenet – MKIK-ESG-2026 (CSV)", (ki / "k.csv").read_bytes(), f"{k}_kimenet.csv", "text/csv")]
    shutil.rmtree(ki, ignore_errors=True)  # a tartalom már memóriában van; a szerveren ne maradjon
    kartya("export · kész fájlok", "", f"{len(fajlok)} fájl")
    for tip, nev, tartalom, fnev, mime in fajlok:
        c1, c2, c3 = st.columns([1, 6, 2], vertical_alignment="center")
        c1.markdown(f'<span class="gi-src">{tip}</span>', unsafe_allow_html=True)
        c2.markdown(f"**{nev}**  \n`{fnev}`")
        c3.download_button("↓ Letöltés", tartalom, fnev, mime=mime, key=f"dl_{fnev}", type="primary", use_container_width=True,
                           on_click=lambda: S.update(letoltve=True))
    with st.expander("Kitöltött kérdőív – előnézet"):
        st.dataframe(pd.DataFrame(kerdoiv_sorok(e), columns=["Kérdés", "Megnevezés", "Válasz", "Egység"]),
                     hide_index=True, use_container_width=True)
    with st.expander("Gépi kimenet (JSON) – előnézet"):
        st.markdown(f'<pre class="gi-pv">{html.escape(json.dumps(adat, ensure_ascii=False, indent=2))}</pre>',
                    unsafe_allow_html=True)


# ------------------------------------------------------------------ módszertan
def nezet_modszertan():
    ph("{}", "Módszertan és adatvédelem", "Szabályok számolnak, nem a nyelvi modell.")
    kartya("pipeline · működés", """<div style="padding:16px 18px"><ol style="margin:0;padding-left:18px;display:grid;gap:8px">
<li><b>Beolvasás</b> – PDF-szöveg (pdfplumber), szkennelt oldalak helyi OCR-rel (Tesseract), Excel-nyilvántartások.</li>
<li><b>Felismerés</b> – dokumentumtípus a mappanévből vagy a tartalomból; szabályalapú kinyerés minden számlatípusra.
 A szkennelt kivonat minden sorát ellenőrizzük (<code>mennyiség × egységár = összeg</code>); a félreolvasott számjegyet javítjuk.</li>
<li><b>Tisztítás</b> – a helyesbítő számla felülírja az eredetit; a hiányzó havi számlát mérőállásból pótoljuk; a tárgyéven átnyúló
 időszakot a napok arányában osztjuk meg; a nem üzemanyag tételeket (AdBlue, mosás) kihagyjuk; MJ → kWh (÷3,6), GJ → kWh (×277,78), PB-palack × 11,5 kg.</li>
<li><b>Számítás</b> – a <code>modszertan.md</code> képletei és a kiadott emissziós tényezők (<code>adatok/emisszios_tenyezok.json</code>);
 közbenső értéket nem kerekítünk.</li>
<li><b>Kimenet</b> – VSME alapmodul PDF, beszállítói kérdőív (konfigurálható sablon: <code>adatok/kerdoiv_sablon.json</code>),
 MKIK-ESG-2026 JSON/CSV, mezőnkénti forráshivatkozással.</li></ol></div>""", "determinisztikus")
    szint, szoveg = llm.adatkezeles_allapot()
    kartya("adatvédelem · hova kerül az adat?", f"""<div style="padding:16px 18px;display:grid;gap:10px">
<div><span class="gi-pill {"ok" if szint == "helyi" else "w"}">{"🔒 helyben fut" if szint == "helyi" else "⚠ külső szolgáltató"}</span> {html.escape(szoveg)}</div>
<div>A teljes feldolgozás Docker-konténerben, a saját gépen fut (<code>docker compose up</code>). Nyelvi modellt csak tartaléknak
lehet bekapcsolni (<code>LLM_URL</code>, <code>LLM_MODELL</code>): helyben futó Ollamát vagy EU-s szolgáltatót. A modelltől
ilyenkor is csak olyan sort fogadunk el, amely szó szerint szerepel a dokumentumban.</div>
<div>{html.escape(FIGYELMEZTETES)}</div></div>""")


{"attekintes": nezet_attekintes, "dokumentumok": nezet_dokumentumok, "hianypotlas": nezet_hianypotlas,
 "ellenorzes": nezet_ellenorzes, "kimenetek": nezet_kimenetek, "modszertan": nezet_modszertan}[S.nezet]()
