"""PDF-jelentés (VSME alapmodul) és kitöltött beszállítói kérdőív (XLSX + PDF)."""
from __future__ import annotations

import html

from datetime import date
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from .anomaliak import LEIRASOK
from .mezok import MEZOK, kerdoiv_kod
from .modell import Eredmeny


def _x(szoveg) -> str:
    """Dokumentumból jövő szöveg ReportLab-markup nélkül (egy '<' a fájlnévben vagy számlasorban ne törje el a PDF-et)."""
    return html.escape(str(szoveg), quote=False)


FIGYELMEZTETES = ("Ezt a dokumentumot mesterséges intelligenciát is használó eszköz készítette "
                  "a feltöltött dokumentumokból. Nem minősül szakértői tanácsadásnak; "
                  "beküldés előtt az értékeket a cég felelős vezetőjének jóvá kell hagynia.")

FEJEZETEK = [
    ("B2 – Szabályzatok és gyakorlatok", "P"),
    ("B3 – Energia és üvegházhatású gázok", "EG"),
    ("B5 – Biodiverzitás, telephely", "T"),
    ("B6 – Víz", "V"),
    ("B7 – Hulladék", "H"),
    ("B8 – Munkavállalók", "M"),
    ("B9 – Munkahelyi egészség és biztonság", "S"),
    ("B10 – Javadalmazás, képzés", "J"),
    ("B11 – Korrupció és vesztegetés", "C"),
]


def _betuk():
    for nev, fajl in [("DejaVu", "DejaVuSans.ttf"), ("DejaVu-Bold", "DejaVuSans-Bold.ttf")]:
        for mappa in ["/usr/share/fonts/truetype/dejavu", "/usr/share/fonts/dejavu", "/Library/Fonts"]:
            ut = Path(mappa) / fajl
            if ut.exists():
                pdfmetrics.registerFont(TTFont(nev, str(ut)))
                break


def formaz(kod: str, v) -> str:
    m = MEZOK[kod]
    if v is None:
        return "—"
    if m.tipus == "logikai":
        return "igen" if v else "nem"
    if m.tipus == "egesz":
        return f"{int(round(float(v))):,}".replace(",", " ")
    return f"{float(v):,.{m.tizedes}f}".replace(",", " ").replace(".", ",")


def _stilusok():
    _betuk()
    s = getSampleStyleSheet()
    alap = ParagraphStyle("alap", parent=s["Normal"], fontName="DejaVu", fontSize=8.5, leading=11)
    return {
        "alap": alap,
        "kicsi": ParagraphStyle("kicsi", parent=alap, fontSize=7, leading=9, textColor=colors.HexColor("#555555")),
        "cim": ParagraphStyle("cim", parent=alap, fontName="DejaVu-Bold", fontSize=18, leading=22, textColor=colors.HexColor("#0b2545")),
        "fej": ParagraphStyle("fej", parent=alap, fontName="DejaVu-Bold", fontSize=11, leading=14, spaceBefore=8,
                              textColor=colors.HexColor("#0b2545")),
        "figy": ParagraphStyle("figy", parent=alap, backColor=colors.HexColor("#fff4ce"), borderPadding=5),
    }


def _tabla(sorok, szelessegek):
    t = Table(sorok, colWidths=szelessegek, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0b2545")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#cccccc")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f3f6fa")]),
    ]))
    return t


def fejlesztesi_javaslatok(e: Eredmeny) -> list[str]:
    """Egyszerű, szabályalapú javaslatok a mutatók alapján (nem szakértői tanácsadás)."""
    v = lambda k: float(e.ertekek[k].ertek) if k in e.ertekek and e.ertekek[k].ertek is not None else None
    j = []
    if (v("E02") or 0) == 0 and (v("E01") or 0) > 20:
        j.append("Saját napelemes rendszer: a hálózati villamosenergia-vételezés egy része kiváltható, ami a Scope 2 "
                 "kibocsátást és a költségeket is csökkenti. Érdemes megnézni az aktuális KKV-energiahatékonysági pályázatokat.")
    if v("E03") and v("E08") and v("E03") / v("E08") > 0.3:
        j.append("A földgáz adja az energiafelhasználás jelentős részét: hőszivattyú, hővisszanyerés vagy "
                 "épületszigetelés vizsgálata javasolt.")
    if v("E05") and v("E08") and v("E05") / v("E08") > 0.3:
        j.append("A gázolaj a legnagyobb kibocsátási tétel: flottaoptimalizálás, takarékos vezetési tréning és "
                 "alternatív hajtás (pl. elektromos, LNG) mérlegelése javasolt.")
    if v("H07") is not None and v("H07") < 50 and (v("H01") or 0) > 0:
        j.append("Az újrahasznosítási arány 50% alatt van: szelektív gyűjtés bővítése, hasznosító átvevő keresése.")
    for kod, szoveg in [("P01", "írásos környezetvédelmi szabályzat"), ("P04", "etikai kódex / korrupcióellenes szabályzat"),
                        ("P06", "beszállítói magatartási kódex")]:
        if kod in e.ertekek and e.ertekek[kod].ertek is False:
            j.append(f"Hiányzik: {szoveg}. Egyszerű, 1–2 oldalas dokumentummal pótolható, és a nagyvállalati vevők "
                     "beszállítói kérdőívei rendszeresen rákérdeznek.")
    return j


def pdf_jelentes(e: Eredmeny, cegnev: str, cel: Path) -> None:
    st = _stilusok()
    doc = SimpleDocTemplate(str(cel), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=15 * mm, bottomMargin=15 * mm, title=f"VSME jelentés – {cegnev}")
    elemek = [Paragraph(f"Fenntarthatósági jelentés – VSME alapmodul", st["cim"]),
              Paragraph(f"{_x(cegnev)} · tárgyév: 2025 · készült: {date.today():%Y.%m.%d.}", st["alap"]),
              Spacer(1, 4 * mm), Paragraph(FIGYELMEZTETES, st["figy"]), Spacer(1, 3 * mm)]

    for cim, prefixek in FEJEZETEK:
        kodok = [k for k in MEZOK if k[0] in prefixek]
        elemek.append(Paragraph(cim, st["fej"]))
        sorok = [[Paragraph("<b>Kód</b>", st["alap"]), Paragraph("<b>Mutató</b>", st["alap"]),
                  Paragraph("<b>Érték</b>", st["alap"]), Paragraph("<b>Forrás és képlet</b>", st["alap"])]]
        for k in kodok:
            ert = e.ertekek.get(k)
            m = MEZOK[k]
            egys = "" if m.egyseg == "–" else f" {m.egyseg}"
            sorok.append([Paragraph(k, st["alap"]), Paragraph(m.nev, st["alap"]),
                          Paragraph(formaz(k, ert.ertek if ert else None) + egys, st["alap"]),
                          Paragraph(_x(ert.forras_szoveg()) if ert else "Hiányzó adat", st["kicsi"])])
        elemek.append(_tabla(sorok, [12 * mm, 60 * mm, 32 * mm, 76 * mm]))

    javaslatok = fejlesztesi_javaslatok(e)
    if javaslatok:
        elemek.append(Paragraph("Fejlesztési javaslatok (tájékoztató jellegű)", st["fej"]))
        for j in javaslatok:
            elemek.append(Paragraph("• " + _x(j), st["alap"]))

    elemek.append(Paragraph("Felismert eltérések és buktatók", st["fej"]))
    if e.anomaliak:
        sorok = [[Paragraph("<b>Kód</b>", st["alap"]), Paragraph("<b>Leírás</b>", st["alap"]), Paragraph("<b>Dokumentum</b>", st["alap"])]]
        for a in e.anomaliak:
            sorok.append([Paragraph(a.kod, st["kicsi"]), Paragraph(_x(a.leiras or LEIRASOK.get(a.kod, "")), st["alap"]),
                          Paragraph(_x(a.fajl), st["kicsi"])])
        elemek.append(_tabla(sorok, [42 * mm, 80 * mm, 58 * mm]))
    else:
        elemek.append(Paragraph("Nem találtunk eltérést.", st["alap"]))
    doc.build(elemek)


KERDOIV_SABLON = Path(__file__).resolve().parent.parent / "adatok" / "kerdoiv_sablon.json"


def kerdoiv_sorok(e: Eredmeny, sablon: Path = KERDOIV_SABLON) -> list[tuple[str, str, str, str]]:
    """A kérdőív a konfigurálható sablonból (adatok/kerdoiv_sablon.json) épül; a kérdés–mező
    hozzárendelést a mezőkatalógus kérdőív-hivatkozása adja (pl. E08 · kérdőív K03)."""
    import json
    hozzarendeles = {kerdoiv_kod(m): kod for kod, m in MEZOK.items() if kerdoiv_kod(m)}
    kerdesek = json.loads(sablon.read_text(encoding="utf-8"))["kerdesek"]
    sorok = []
    for k in kerdesek:
        kod = hozzarendeles.get(k["id"])
        if kod:
            ert = e.ertekek.get(kod)
            valasz = formaz(kod, ert.ertek if ert else None)
        elif k["id"] == "K20":  # elítélés vagy bírság a C01/C02 mezőkből
            c1, c2 = e.ertekek.get("C01"), e.ertekek.get("C02")
            if c1 is None and c2 is None:
                valasz = "—"
            else:
                valasz = "igen" if ((c1 and c1.ertek) or (c2 and c2.ertek)) else "nem"
        else:
            valasz = "—"
        sorok.append((k["id"], k["kerdes"], valasz, k.get("mertekegyseg", "")))
    return sorok


def kerdoiv_xlsx(e: Eredmeny, cegnev: str, cel: Path) -> None:
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Beszállítói ESG-kérdőív"
    ws.append([f"Beszállítói ESG-kérdőív – {cegnev} – 2025"])
    ws.append([FIGYELMEZTETES])
    ws.append([])
    ws.append(["Kérdés", "Megnevezés", "Válasz", "Mértékegység"])
    for c in ws[4]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0B2545")
    for s in kerdoiv_sorok(e):
        ws.append(list(s))
    ws["A1"].font = Font(bold=True, size=14)
    for oszlop, sz in zip("ABCD", (10, 55, 18, 16)):
        ws.column_dimensions[oszlop].width = sz
    wb.save(cel)


def kerdoiv_pdf(e: Eredmeny, cegnev: str, cel: Path) -> None:
    st = _stilusok()
    doc = SimpleDocTemplate(str(cel), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm)
    sorok = [[Paragraph(f"<b>{h}</b>", st["alap"]) for h in ("Kérdés", "Megnevezés", "Válasz", "Egység")]]
    sorok += [[Paragraph(_x(x), st["alap"]) for x in s] for s in kerdoiv_sorok(e)]
    doc.build([Paragraph(f"Beszállítói ESG-kérdőív – {_x(cegnev)}", st["cim"]), Spacer(1, 3 * mm),
               Paragraph(FIGYELMEZTETES, st["figy"]), Spacer(1, 4 * mm),
               _tabla(sorok, [18 * mm, 100 * mm, 35 * mm, 27 * mm])])
