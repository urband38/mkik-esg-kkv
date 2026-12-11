from pathlib import Path

from motor.kinyeres import foldgaz, tavho, villamos
from motor.modell import Eredmeny
from motor.ocr_uzemanyag import ertelmez_sor
from motor.olvaso import Dokumentum


def dok(szoveg, rel="szamlak/x/a.pdf"):
    return Dokumentum(ut=Path(rel), rel=rel, szoveg=szoveg)


def test_gaz_mj():
    e = Eredmeny("04")
    foldgaz(dok("Elszámolási időszak 2025.01.01. – 2025.01.31.\nElszámolt energia 151 012 MJ\n"), e)
    assert abs(e.tetelek[0].mennyiseg - 151012 / 3.6) < 1e-9
    assert "MERTEKEGYSEG_MJ" in e.anomalia_kodok()


def test_gaz_m3_hoertek():
    e = Eredmeny("04")
    foldgaz(dok("Elszámolási időszak 2025.02.01. – 2025.02.28.\nElfogyasztott gázmennyiség 4 117 m³\n"
                "Elszámolási hőérték 34,01 MJ/m³\n"), e)
    assert abs(e.tetelek[0].mennyiseg - 4117 * 34.01 / 3.6) < 1e-9


def test_tavho_gj():
    e = Eredmeny("04")
    tavho(dok("Elszámolási időszak 2025.01.01. – 2025.01.31.\nElszámolt hőmennyiség 45,6 GJ\n"), e)
    assert abs(e.tetelek[0].mennyiseg - 45.6 * 277.78) < 1e-9
    assert "MERTEKEGYSEG_GJ" in e.anomalia_kodok()


def test_atnyulo_idoszak():
    e = Eredmeny("04")
    villamos(dok("Elszámolási időszak 2024.12.16. – 2025.01.15.\nElszámolt fogyasztás 3 100 kWh\n"), e)
    assert abs(e.tetelek[0].mennyiseg - 3100 * 15 / 31) < 1e-9
    assert "IDOSZAK_ATNYULIK" in e.anomalia_kodok()


def test_ocr_javitas():
    r = ertelmez_sor("2025.08.12. | Hegyeshalom hatar MNT-305 | Gazola} 278,08) (611,33 (370244")
    assert r["mennyiseg"] == 278.48
    r = ertelmez_sor("2025.08.09. | Kecskemét MNT-307 | Gazolaj 342,811 /605,97 | 207 490")
    assert r["mennyiseg"] == 342.41


def test_ocr_olvashatatlan_mennyiseg_osszegbol():
    # magyar OCR: „244,41” → „Z4441I”; a mennyiség = összeg / egységár, ha a számjegyei a sorban vannak
    r = ertelmez_sor("|2025.08.24. (MO Gyál pihenő MNT-310 — [Gázolaj Z4441I [596,07 | 145 687")
    assert r["mennyiseg"] == 244.41 and r["megbizhato"]
