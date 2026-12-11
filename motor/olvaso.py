"""Dokumentumok szövegének kiolvasása: PDF, szkennelt PDF/kép (OCR), Excel, CSV, Markdown."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pdfplumber

KEP_KITERJESZTES = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


@dataclass
class Dokumentum:
    ut: Path
    rel: str                       # a cég mappájához képesti út – ez kerül a forráshivatkozásba
    szoveg: str = ""
    oldalak: list[str] = field(default_factory=list)
    tablak: dict[str, list[list]] = field(default_factory=dict)   # Excel: munkalap -> sorok
    szkennelt: bool = False
    hiba: str = ""                 # ha a fájl nem olvasható: az ok (a futás ettől nem áll le)


def _ocr(kep) -> str:
    import pytesseract
    nyelv = "hun+eng"
    try:
        return pytesseract.image_to_string(kep, lang=nyelv)
    except pytesseract.TesseractError:
        return pytesseract.image_to_string(kep, lang="eng")


OCR_MAX_OLDAL = 40
OCR_MAX_PIXEL = 40_000_000  # ~A4 300 dpi-n 8,7 M pixel; ennél sokkal nagyobb oldal csak kisebb felbontással


PDF_MAX_PT = 14_400          # a PDF-szabvány legnagyobb oldalmérete (200 hüvelyk)
XLSX_MAX_BAJT = 50 * 1024 * 1024


def _ocr_felbontas(oldal) -> int:
    """300 dpi, de egy óriási oldal ne fogyassza el a memóriát renderelés közben. Szabványon kívüli vagy
    csak 50 dpi alatt renderelhető oldalnál hibát dobunk (a fájl hibaként jelenik meg, a futás megy tovább)."""
    w, h = float(oldal.width), float(oldal.height)
    if w <= 0 or h <= 0 or w > PDF_MAX_PT or h > PDF_MAX_PT:
        raise ValueError(f"szabványon kívüli PDF-oldalméret ({w:.0f}×{h:.0f} pt)")
    dpi = min(300, int((OCR_MAX_PIXEL / (w * h / 72 ** 2)) ** 0.5))
    if dpi < 50:
        raise ValueError(f"túl nagy PDF-oldal az OCR-hez ({w:.0f}×{h:.0f} pt)")
    return dpi


def zip_gyanus(z, max_bajt: int, max_fajl: int = 2000) -> bool:
    """Zip-bomba szűrő (ZIP és XLSX): fájlszám, kibontott összméret, tömörítési arány."""
    tagok = z.infolist()
    return (len(tagok) > max_fajl or sum(t.file_size for t in tagok) > max_bajt
            or any(t.compress_size and t.file_size / t.compress_size > 200 for t in tagok))


def olvas_pdf(dok: Dokumentum) -> None:
    with pdfplumber.open(dok.ut) as pdf:
        for oldal in pdf.pages:
            dok.oldalak.append(oldal.extract_text() or "")
        if sum(len(o.strip()) for o in dok.oldalak) < 40:
            # Nincs szövegréteg → szkennelt dokumentum, OCR kell.
            dok.szkennelt = True
            dok.oldalak = [_ocr(o.to_image(resolution=_ocr_felbontas(o)).original) for o in pdf.pages[:OCR_MAX_OLDAL]]
    dok.szoveg = "\n".join(dok.oldalak)


def olvas_kep(dok: Dokumentum) -> None:
    from PIL import Image
    dok.szkennelt = True
    with Image.open(dok.ut) as kep:  # a méret dekódolás nélkül ismert
        if kep.width * kep.height > 4 * OCR_MAX_PIXEL:
            raise ValueError(f"túl nagy kép ({kep.width}×{kep.height} px)")
        if kep.width * kep.height > OCR_MAX_PIXEL:
            k = (OCR_MAX_PIXEL / (kep.width * kep.height)) ** 0.5  # arányos kicsinyítés (álló/keskeny kép is)
            kep.thumbnail((max(1, int(kep.width * k)), max(1, int(kep.height * k))))
        dok.szoveg = _ocr(kep)
    dok.oldalak = [dok.szoveg]


def olvas_excel(dok: Dokumentum) -> None:
    import zipfile

    import openpyxl
    with zipfile.ZipFile(dok.ut) as z:
        if zip_gyanus(z, XLSX_MAX_BAJT):
            raise ValueError("túl nagy vagy gyanúsan tömörített Excel-fájl")
    wb = openpyxl.load_workbook(dok.ut, data_only=True)
    reszek = []
    for ws in wb.worksheets:
        sorok = [list(r) for r in ws.iter_rows(values_only=True) if any(c is not None for c in r)]
        dok.tablak[ws.title] = sorok
        reszek.append(f"## {ws.title}\n" + "\n".join(";".join("" if c is None else str(c) for c in r) for r in sorok))
    dok.szoveg = "\n".join(reszek)


def olvas_csv(dok: Dokumentum) -> None:
    import csv
    szoveg = dok.ut.read_text(encoding="utf-8-sig", errors="replace")
    elval = ";" if szoveg.count(";") > szoveg.count(",") else ","
    dok.tablak["csv"] = [r for r in csv.reader(szoveg.splitlines(), delimiter=elval)]
    dok.szoveg = szoveg


def beolvas(ut: Path, gyoker: Path) -> Dokumentum:
    dok = Dokumentum(ut=ut, rel=str(ut.relative_to(gyoker)).replace("\\", "/"))
    ext = ut.suffix.lower()
    if ext == ".pdf":
        olvas_pdf(dok)
    elif ext in KEP_KITERJESZTES:
        olvas_kep(dok)
    elif ext in {".xlsx", ".xlsm"}:
        olvas_excel(dok)
    elif ext == ".csv":
        olvas_csv(dok)
    elif ext in {".md", ".txt", ".json", ".xml"}:
        dok.szoveg = ut.read_text(encoding="utf-8", errors="replace")
    return dok


def beolvas_mappa(gyoker: Path) -> list[Dokumentum]:
    """Egy cég összes dokumentuma. A tulajdonosi_valaszok.md-t szándékosan kihagyja (szabály)."""
    doks = []
    for ut in sorted(gyoker.rglob("*")):
        if (not ut.is_file() or ut.name.startswith((".", "~$", "~")) or ut.name == "tulajdonosi_valaszok.md"
                or "__MACOSX" in ut.parts):
            continue  # rejtett, Office-zárolófájl (~$…), macOS-ZIP-maradvány, tulajdonosi válaszok
        try:
            doks.append(beolvas(ut, gyoker))
        except Exception as hiba:  # egy sérült fájl ne állítsa le a cég teljes feldolgozását
            doks.append(Dokumentum(ut=ut, rel=str(ut.relative_to(gyoker)).replace("\\", "/"),
                                   hiba=f"{type(hiba).__name__}: {hiba}"))
    return doks


# ---------- számkezelés magyar formátumhoz ----------

_SZAM = r"-?\d{1,3}(?:[  .]\d{3})*(?:,\d+)?|-?\d+(?:[.,]\d+)?"


def hu_szam(s: str) -> float:
    """'1 234,56' / '1.234,56' / '1234.56' → float."""
    s = s.strip().replace(" ", " ").replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    elif s.count(".") > 1 or re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")
    return float(s)


def keres_szam(szoveg: str, cimke_minta: str, egyseg_minta: str = "") -> tuple[float, str] | None:
    """Megkeresi a címke utáni első számot (opcionálisan mértékegységgel). Visszaadja (szám, találat sora)."""
    minta = rf"(?i){cimke_minta}[^\d\n-]{{0,60}}({_SZAM})\s*{egyseg_minta}"
    m = re.search(minta, szoveg)
    if not m:
        return None
    sor = szoveg[szoveg.rfind("\n", 0, m.start()) + 1: szoveg.find("\n", m.end()) if szoveg.find("\n", m.end()) > 0 else None]
    return hu_szam(m.group(1)), sor.strip()
