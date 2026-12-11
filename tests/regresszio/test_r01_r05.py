"""2. kör regressziói: R-01 egységáras tételsor, R-02/R-03 távhő sorválasztás, R-04 PB-gáz, R-05 dátum + szám."""
from pathlib import Path

import pytest

from motor.kinyeres import foldgaz, lpg, tavho, villamos, viz
from motor.modell import Eredmeny
from motor.olvaso import Dokumentum

IDO = "Elszámolási időszak 2025.01.01. – 2025.01.31.\n"
GJ = 277.78


def _m(f, szoveg):
    e = Eredmeny("04")
    f(Dokumentum(ut=Path("a.pdf"), rel="a.pdf", szoveg=IDO + szoveg), e)
    return [round(t.mennyiseg, 4) for t in e.tetelek]


def test_r01_tetelsor_egysegarral():
    assert _m(foldgaz, "Nyitó mérőállás 232 096 m³\nFöldgáz energiadíj 140 019 MJ 5,94 Ft/MJ 831 713\n") == [round(140019 / 3.6, 4)]
    assert _m(villamos, "Fogyasztás 6 617 kWh 48,60 Ft/kWh 321 586\n") == [6617]
    assert _m(viz, "Ivóvíz 60 m³ 450 Ft/m³ 27 000\n") == [60]


@pytest.mark.parametrize("szoveg", [
    "Hőfogyasztás 45,433 GJ\n1. oldal\nHőfogyasztás 45,433 GJ\n",
    "Hőmennyiség 45,433 GJ\nFűtés hőfogyasztás 45,433 GJ\n",
    "Hőmennyiség 45,433 GJ\nHőfogyasztás kWh-ban 12 620 kWh\n",
    "Hőfogyasztás 45,433 GJ\nElőző időszak fogyasztása 50,100 GJ\n",
    "Elszámolt hőmennyiség 45,433 GJ\nÖsszes fogyasztás az év elejétől 120,500 GJ\n",
    "Elszámolt hőmennyiség 45,433 GJ\nÖsszesen fizetendő 400 000 Ft\n",
])
def test_r02_r03_tavho_nem_duplaz(szoveg):
    assert _m(tavho, szoveg) == [round(45.433 * GJ, 4)]


def test_r04_pb_betetdij_nelkul_marad():
    assert _m(lpg, "PB-gáz 11,5 kg palackcsere (betétdíj nélkül) 8 db\n") == [92.0]
    assert _m(lpg, "PB-gáz 11,5 kg palack, kiszállítással 8 db\n") == [92.0]


def test_r05_datum_nem_olvad_ossze():
    assert _m(tavho, "Hőmennyiség 2025.01.31 123,4 GJ\n") == [round(123.4 * GJ, 4)]
