"""H-04 MJ-os helyesbítő gázszámla, H-05 tagadó származási garancia, H-06 'Gázolaj B7', H-13 PB-palack betétdíj."""
from pathlib import Path

from motor.kinyeres import foldgaz, lpg, termek_tipus, villamos
from motor.modell import Eredmeny
from motor.olvaso import Dokumentum

IDO = "Elszámolási időszak 2025.03.01. – 2025.03.31.\n"


def _e(f, szoveg):
    e = Eredmeny("04")
    f(Dokumentum(ut=Path("a.pdf"), rel="a.pdf", szoveg=IDO + szoveg), e)
    return e


def test_helyesbito_mj():
    e = _e(foldgaz, "Helyesbítő számla (földgáz)\nEredetileg elszámolt 160 000 MJ\nHelyes mennyiség 151 012 MJ\n")
    assert e.tetelek[0].meta.get("helyesbito") and abs(e.tetelek[0].mennyiseg - 151012 / 3.6) < 1e-9
    assert "HELYESBITO_SZAMLA" in e.anomalia_kodok()


def test_szarmazasi_garancia_tagadva():
    e = _e(villamos, "Elszámolt fogyasztás 6 694 kWh\nSzármazási garancia: nem tartalmaz\n")
    assert e.tetelek[0].meta["megujulo"] is False
    e = _e(villamos, "Elszámolt fogyasztás 6 694 kWh\nSzármazási garanciával igazolt 100% megújuló\n")
    assert e.tetelek[0].meta["megujulo"] is True


def test_gazolaj_valtozatok():
    assert termek_tipus("Gázolaj B7") == "gazolaj"
    assert termek_tipus("Motorolaj 5W30") is None
    assert termek_tipus("Olaj 1 l") is None


def test_pb_betetdij_nem_gaz():
    e = _e(lpg, "PB-gáz palack 11,5 kg (töltetcsere) 23 db 9 850,00 Ft/db 226 550\nPB-gáz palack betétdíj 2 db 15 000 Ft/db 30 000\n")
    assert [round(t.mennyiseg, 3) for t in e.tetelek] == [264.5]
