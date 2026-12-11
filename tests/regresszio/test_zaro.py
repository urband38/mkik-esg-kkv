"""Záróellenőrzés regressziói (N1–N13): gáz egység elöl, 'előző … óta', távhő zárójeles egység Ft-sorban, MJ/m³ hőérték."""
from pathlib import Path

import pytest

from motor.kinyeres import foldgaz, tavho, villamos
from motor.modell import Eredmeny
from motor.olvaso import Dokumentum

IDO = "Elszámolási időszak 2025.01.01. – 2025.01.31.\n"
GAZ = round(151012 / 3.6, 1)


def _m(f, szoveg):
    e = Eredmeny("04")
    f(Dokumentum(ut=Path("a.pdf"), rel="a.pdf", szoveg=IDO + szoveg), e)
    return [round(t.mennyiseg, 1) for t in e.tetelek]


@pytest.mark.parametrize("f,szoveg,vart", [
    (foldgaz, "Elfogyasztott gázmennyiség 4 395 m³\nElszámolási hőérték 34,36 MJ/m³\n"
              "Elszámolt energia (MJ) = 4 395 m³ × 34,36 MJ/m³ = 151 012\n", round(4395 * 34.36 / 3.6, 1)),
    (foldgaz, "Elfogyasztott gázmennyiség 4 395 m³\nElszámolási hőérték 34,36 MJ/m³\n"
              "Elszámolt energia (MJ) 2025.01.01–2025.12.31 151 012\n", round(4395 * 34.36 / 3.6, 1)),
    (foldgaz, "Elszámolt mennyiség (MJ) gázmérő 81234567: 151 012\n", None),
    (foldgaz, "Gázmennyiség 4 395 m³\nHőérték 34,36 MJ/m³\nEnergia (MJ) hőérték 34,36 MJ/m³ alapján: 151 012\n", round(4395 * 34.36 / 3.6, 1)),
    (villamos, "Fogyasztás az előző számla óta: 38 894 kWh\n", 38894.0),
    (villamos, "Előző számlázás óta fogyasztott mennyiség: 38 894 kWh\n", 38894.0),
    (tavho, "Hőfogyasztás 182,4 GJ\nElszámolt hőenergia (GJ) díja 6 500 Ft/GJ × 182,4 = 1 185 600 Ft\n", round(182.4 * 277.78, 1)),
    (tavho, "Fűtés hőfogyasztás 150,0 GJ\nHMV hőfogyasztás 32,4 GJ\nÖsszesen (GJ) nettó 1 185 600 Ft\n", round(182.4 * 277.78, 1)),
])
def test_zaro(f, szoveg, vart):
    assert _m(f, szoveg) == ([vart] if vart is not None else [])


@pytest.mark.parametrize("szoveg", ["Elszámolt energia (MJ) = 4 395 m³ × 34,36 MJ/m³ = 151 012\n",
                                    "Elszámolt energia (MJ) 2025.01.01–2025.12.31 151 012\n"])
def test_zaro_ketertelmu_sor_nem_ad_rossz_szamot(szoveg):
    assert _m(foldgaz, szoveg) == []  # inkább kérdez, mint hogy a hőértéket/dátumot olvassa ki
