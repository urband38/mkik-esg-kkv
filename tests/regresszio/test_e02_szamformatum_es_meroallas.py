"""E-02: tizedespont / pontos ezres tagolás és a mérőállás-sor ne torzítsa a kiolvasott mennyiséget."""
from pathlib import Path

from motor.kinyeres import foldgaz, tavho, villamos
from motor.modell import Eredmeny
from motor.olvaso import Dokumentum

IDO = "Elszámolási időszak 2025.01.01. – 2025.01.31.\n"


def _menny(f, szoveg):
    e = Eredmeny("04")
    f(Dokumentum(ut=Path("a.pdf"), rel="a.pdf", szoveg=IDO + szoveg), e)
    return [t.mennyiseg for t in e.tetelek]


def test_tavho_tizedespont():
    assert _menny(tavho, "Elszámolt hőmennyiség 45.6 GJ\n") == [45.6 * 277.78]


def test_tavho_pontos_ezres():
    assert _menny(tavho, "Elszámolt hőmennyiség 1.234,5 GJ\n") == [1234.5 * 277.78]


def test_tavho_meroallas_nem_fogyasztas():
    m = _menny(tavho, "Hőfogyasztásmérő nyitó állása 1 200,0 GJ\nHőfogyasztásmérő záró állása 1 245,6 GJ\n"
                      "Elszámolt hőmennyiség 45,6 GJ\n")
    assert m == [45.6 * 277.78]


def test_gaz_mj_pontos_ezres():
    assert abs(_menny(foldgaz, "Elszámolt energia 151.012 MJ\n")[0] - 151012 / 3.6) < 1e-9


def test_villamos_pontos_ezres():
    assert _menny(villamos, "Elszámolt fogyasztás 12.345 kWh\n") == [12345]
