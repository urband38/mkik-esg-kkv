"""KKV ESG-jelentéskészítő – Streamlit felület (magyar)."""
from __future__ import annotations

import io
import json
import tempfile
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from motor import llm
from motor.anomaliak import LEIRASOK
from motor.export import formatum_hibak, kimenet_dict, ment_csv
from motor.folyamat import feldolgoz, nyitott_kerdesek
from motor.jelentes import FIGYELMEZTETES, fejlesztesi_javaslatok, kerdoiv_pdf, kerdoiv_xlsx, pdf_jelentes
from motor.mezok import MEZOK
from motor.modell import Ertek

CEGEK = {"01": "Kovászos Kenyér Kft.", "02": "Precízfém Kft.", "03": "Tiszaút Trans Kft.", "04": "PapírPont Nyomda Kft."}

st.set_page_config(page_title="ESG-jelentés KKV-knak", page_icon="🌿", layout="wide")
st.markdown("""<style>
.block-container{padding-top:1.5rem}
.ai-szalag{background:#fff4ce;border-left:4px solid #e0a800;padding:.6rem .9rem;border-radius:6px;font-size:.92rem}
</style>""", unsafe_allow_html=True)

st.title("🌿 ESG-jelentés kisvállalkozásoknak")
st.caption("VSME alapmodul · beszállítói ESG-kérdőív · MKIK-ESG-2026 gépi formátum")
st.markdown(f'<div class="ai-szalag">🤖 <b>Mesterséges intelligenciával készül.</b> {FIGYELMEZTETES}</div>',
            unsafe_allow_html=True)
szint, szoveg = llm.adatkezeles_allapot()
(st.success if szint == "helyi" else st.warning)("🔒 " + szoveg)

# ---------------- 1. Feltöltés ----------------
st.header("1. Dokumentumok feltöltése")
bal, jobb = st.columns([2, 1])
with jobb:
    ceg_kod = st.selectbox("Cég", list(CEGEK), format_func=lambda k: f"{k} – {CEGEK[k]}", index=3)
    cegnev = st.text_input("Cégnév a jelentésben", CEGEK[ceg_kod])
with bal:
    feltoltott = st.file_uploader(
        "Húzza ide a cég dokumentumait egy ZIP-fájlban (számlák, Excel-táblák, nyilvántartások), "
        "vagy egyenként (PDF, kép, Excel).",
        type=["zip", "pdf", "png", "jpg", "jpeg", "xlsx", "csv", "md", "txt"], accept_multiple_files=True)

if feltoltott:
    kulcs = tuple((f.name, f.size) for f in feltoltott)
    if st.session_state.get("feltoltes_kulcs") != kulcs:
        mappa = Path(tempfile.mkdtemp(prefix="ceg_"))
        for f in feltoltott:
            if f.name.lower().endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(f.getvalue())) as z:
                    z.extractall(mappa)
            else:
                (mappa / f.name).write_bytes(f.getvalue())
        # ha a zip egyetlen gyökérmappát tartalmaz, abba lépünk be
        elemek = [p for p in mappa.iterdir() if not p.name.startswith(("__MACOSX", "."))]
        if len(elemek) == 1 and elemek[0].is_dir():
            mappa = elemek[0]
        st.session_state.update(feltoltes_kulcs=kulcs, mappa=str(mappa), eredmeny=None, alap=None, valaszok={})

if "mappa" not in st.session_state:
    st.info("Kezdje a dokumentumok feltöltésével.")
    st.stop()

# ---------------- 2. Feldolgozás és hiánypótló kérdések ----------------
if st.session_state.get("alap") is None:
    with st.spinner("Dokumentumok olvasása (szkennelt oldalaknál OCR), kinyerés és számítás…"):
        st.session_state.alap = feldolgoz(Path(st.session_state.mappa), ceg_kod, {})
        st.session_state.eredmeny = st.session_state.alap

alap = st.session_state.alap
nyitott = nyitott_kerdesek(alap)
st.header("2. Néhány kérdés, amit a dokumentumokból nem lehet kiolvasni")
st.caption(f"A dokumentumokból {sum(1 for k in MEZOK if k in alap.ertekek)} / 54 mutatót olvastunk ki vagy számoltunk. "
           "A maradékhoz egyszerű kérdések – ha valamit nem tud, hagyja üresen.")
valaszok = st.session_state.setdefault("valaszok", {})
if nyitott:
    with st.form("kerdesek"):
        oszlopok = st.columns(2)
        for i, k in enumerate(nyitott):
            with oszlopok[i % 2]:
                if k.tipus == "logikai":
                    v = st.radio(k.szoveg, ["—", "igen", "nem"], horizontal=True, key=f"q_{k.kulcs}", help=k.segitseg or None)
                    valaszok[k.kulcs] = None if v == "—" else v
                else:
                    valaszok[k.kulcs] = st.text_input(k.szoveg, key=f"q_{k.kulcs}", help=k.segitseg or None)
        if st.form_submit_button("▶ Válaszok rögzítése és jelentés frissítése", type="primary", width="stretch"):
            st.session_state.eredmeny = feldolgoz(Path(st.session_state.mappa), ceg_kod, valaszok)
else:
    st.success("Minden adat megvan a dokumentumokból.")

e = st.session_state.get("eredmeny")
if not e:
    st.stop()

# ---------------- Összefoglaló ----------------
def _v(k):
    x = e.ertekek.get(k)
    return float(x.ertek) if x and x.ertek is not None else None

st.header("Összefoglaló")
m = st.columns(5)
m[0].metric("Energiafelhasználás", f"{(_v('E08') or 0):,.1f} MWh".replace(",", " ").replace(".", ","))
m[1].metric("Kibocsátás (Scope 1+2)", f"{(_v('G03') or 0):,.1f} t CO₂e".replace(",", " ").replace(".", ","))
m[2].metric("Megújuló arány", f"{(_v('E11') or 0):.1f} %".replace(".", ","))
m[3].metric("Létszám", f"{int(_v('M01') or 0)} fő")
m[4].metric("Felismert buktató", f"{len(e.anomalia_kodok())} féle")
javaslatok = fejlesztesi_javaslatok(e)
if javaslatok:
    with st.expander(f"💡 Fejlesztési javaslatok ({len(javaslatok)})"):
        for j in javaslatok:
            st.markdown(f"- {j}")

# ---------------- 3. Ellenőrzés ----------------
st.header("3. Ellenőrzés és jóváhagyás")
st.caption("Minden szám mellett ott a forrásdokumentum és a képlet. Ha valami nem stimmel, írja át az „Érték” oszlopban – "
           "a javított érték „kézi javítás” jelöléssel kerül a jelentésbe.")
gyanus = {k for a in e.anomaliak for k in a.mezok}
sorok = []
for kod, m in MEZOK.items():
    ert = e.ertekek.get(kod)
    v = ert.ertek if ert else None
    allapot = "⚠️ hiányzik" if v is None else ("⚠️ ellenőrizze" if kod in gyanus else "✅")
    sorok.append({"Kód": kod, "Mutató": m.nev, "Érték": None if v is None else str(v), "Egység": m.egyseg,
                  "Állapot": allapot, "Forrás és képlet": ert.forras_szoveg() if ert else ""})
df = pd.DataFrame(sorok)
szerk = st.data_editor(df, disabled=["Kód", "Mutató", "Egység", "Állapot", "Forrás és képlet"],
                       hide_index=True, width="stretch", height=520, key="szerkeszto")
for _, s in szerk.iterrows():
    eredeti = df.loc[df["Kód"] == s["Kód"], "Érték"].iloc[0]
    uj = s["Érték"]
    if pd.isna(uj) or uj in ("", None) or (not pd.isna(eredeti) and str(uj) == str(eredeti)):
        continue
    if True:
        e.ertekek[s["Kód"]] = Ertek(s["Kód"], s["Érték"], "Kézi javítás a felületen", kezi=True)

st.subheader("⚠️ Amire figyeltünk a dokumentumokban")
st.caption("Ezeket az eltéréseket az eszköz automatikusan felismerte és a módszertan szerint kezelte – érdemes átnézni.")
if e.anomaliak:
    for kod in e.anomalia_kodok():
        lista = [a for a in e.anomaliak if a.kod == kod]
        with st.expander(f"**{kod}** – {LEIRASOK.get(kod, '')} ({len(lista)} dokumentum)"):
            for a in lista:
                st.markdown(f"- `{a.fajl}` – {a.leiras}")
else:
    st.write("Nem találtunk eltérést.")
if e.hianyzo_kerdesek:
    with st.expander(f"Nem sikerült kiolvasni ({len(e.hianyzo_kerdesek)})"):
        st.write("\n".join(f"- {h}" for h in e.hianyzo_kerdesek))

# ---------------- 4. Letöltés ----------------
st.header("4. Letöltés")
adat = kimenet_dict(e)
hibak = formatum_hibak(kimenet_dict(e, kitolt=False))
if hibak:
    st.warning("Hiányzó adatok – a gépi fájlban alapértelmezett (0 / nem) érték szerepel helyettük:\n\n"
               + "\n".join(f"- {h}" for h in hibak[:15]))
kimenet = Path(tempfile.mkdtemp(prefix="ki_"))
pdf_jelentes(e, cegnev, kimenet / "jelentes.pdf")
kerdoiv_xlsx(e, cegnev, kimenet / "kerdoiv.xlsx")
kerdoiv_pdf(e, cegnev, kimenet / "kerdoiv.pdf")
ment_csv(e, kimenet / "kimenet.csv")
c = st.columns(5)
c[0].download_button("📄 PDF-jelentés", (kimenet / "jelentes.pdf").read_bytes(), f"{ceg_kod}_vsme_jelentes.pdf")
c[1].download_button("📋 Kérdőív (Excel)", (kimenet / "kerdoiv.xlsx").read_bytes(), f"{ceg_kod}_kerdoiv.xlsx")
c[2].download_button("📋 Kérdőív (PDF)", (kimenet / "kerdoiv.pdf").read_bytes(), f"{ceg_kod}_kerdoiv.pdf")
c[3].download_button("🧾 Gépi JSON", json.dumps(adat, ensure_ascii=False, indent=2), f"{ceg_kod}_kimenet.json",
                     mime="application/json")
c[4].download_button("🧾 Gépi CSV", (kimenet / "kimenet.csv").read_bytes(), f"{ceg_kod}_kimenet.csv")
