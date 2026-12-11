"""3. kör: R3-01 Ft-tal végződő tételsor, R3-02 előző időszaki összehasonlító sor, G5 gáz egység elöl, R3-03 kicsinyítés."""
from pathlib import Path

import pytest
from PIL import Image

from motor.kinyeres import foldgaz, tavho, villamos
from motor.modell import Eredmeny
from motor.olvaso import Dokumentum, beolvas

IDO = "Elszámolási időszak 2025.01.01. – 2025.12.31.\n"
GJ = 277.78


def _m(f, szoveg):
    e = Eredmeny("04")
    f(Dokumentum(ut=Path("a.pdf"), rel="a.pdf", szoveg=IDO + szoveg), e)
    return [round(t.mennyiseg, 2) for t in e.tetelek]


@pytest.mark.parametrize("szoveg,gj", [
    ("Hőenergia-fogyasztás (fűtés) 150,0 GJ 975 000 Ft\nHőenergia-fogyasztás (HMV) 32,4 GJ 210 600 Ft\n", 182.4),
    ("Fűtés hőmennyiség 540 000 MJ 1 053 000 Ft\nHMV hőmennyiség 116 640 MJ 227 448 Ft\n", 656640 / 3.6 / GJ),
    ("Előző évi hőfogyasztás 190,0 GJ\nElszámolt hőmennyiség 182,4 GJ 6 500 Ft/GJ 1 185 600 Ft\n", 182.4),
    ("Tárgyévi hőfogyasztás 182,4 GJ (előző év: 190,0 GJ)\n", 182.4),
    ("Év eleje óta halmozott 182,4 GJ\nTárgyhavi hőfogyasztás 22,1 GJ\n", 22.1),
])
def test_tavho_r3(szoveg, gj):
    assert _m(tavho, szoveg) == [round(gj * GJ, 2)]


def test_gaz_villamos_elozo_sor():
    assert _m(foldgaz, "Előző időszaki mennyiség 150 000 MJ\nElszámolt mennyiség 140 019 MJ\n") == [round(140019 / 3.6, 2)]
    assert _m(villamos, "Előző év azonos időszakának fogyasztása: 41 200 kWh\nFogyasztás: 38 894 kWh\n") == [38894]


def test_gaz_egyseg_elol():
    assert _m(foldgaz, "Elszámolt energia (MJ) 140 019\n") == [round(140019 / 3.6, 2)]


def test_r3_03_aranyos_kicsinyites(tmp_path, monkeypatch):
    import motor.olvaso as o
    lat = {}
    monkeypatch.setattr(o, "_ocr", lambda kep: lat.setdefault("meret", kep.size) and "")
    Image.new("1", (1700, 25000)).save(tmp_path / "nyugta.png")
    beolvas(tmp_path / "nyugta.png", tmp_path)
    w, h = lat["meret"]
    assert w > 1000 and w * h <= o.OCR_MAX_PIXEL * 1.01
