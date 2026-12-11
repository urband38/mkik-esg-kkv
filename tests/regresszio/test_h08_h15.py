"""H-08..H-15: munkaerő-, hulladék-, baleset-, tankolás-, napelem- és kerekítési robusztusság."""
from pathlib import Path

from motor import szamitas as sz
from motor.export import _tipusos
from motor.kinyeres import kinyer, uzemanyag
from motor.modell import Eredmeny
from motor.olvaso import Dokumentum

H = ['Törzsszám', 'Nem', 'Születési év', 'Munkakör', 'Belépés dátuma', 'Kilépés dátuma', 'Munkaszerződés',
     'Heti munkaóra', 'Havi bruttó alapbér (Ft)', 'Képzési órák 2025', 'Kollektív szerződés hatálya alá tartozik']


def _doc(rel, tablak):
    s = "\n".join(";".join("" if c is None else str(c) for c in r) for rows in tablak.values() for r in rows)
    return Dokumentum(ut=Path("/x/" + rel), rel=rel, szoveg=s, tablak=tablak)


def _hr(sorok):
    e = Eredmeny("04")
    kinyer(_doc("hr/berszamfejtesi_letszam_osszesito_2025.xlsx", {"M": [H] + sorok}), e)
    sz.munkaero(e)
    return {k: v.ertek for k, v in e.ertekek.items()}


def test_h08_szoveges_szamok_es_nulla_ora():
    r = _hr([['E1', 'férfi', 1980, 'x', '2015-01-01', None, 'határozatlan', '40 óra', '400 000 Ft', 10, 'nem'],
             ['E2', 'nő', 1980, 'x', '2016-01-01', None, 'határozatlan', 0, 380000, 10, 'nem']])
    assert r["M01"] == 2 and abs(r["J02"] - 5.0) < 1e-9


def test_h12_h15_datumok():
    r = _hr([['E1', 'férfi', 1980, 'x', None, None, 'határozatlan', 40, 400000, 10, 'nem'],
             ['E2', 'nő', 1980, 'x', '2016.01.01.', '30/06/2025', 'határozatlan', 40, 380000, 10, 'nem'],
             ['E3', 'nő', 1980, 'x', '2016-01-01', None, 'határozatlan', 40, 380000, 10, 'nem']])
    assert r["M01"] == 2 and r["M09"] == 1 and abs(r["M10"] - 40.0) < 1e-9


def test_h09_hulladek_osszesen_ev_kilogramm():
    e = Eredmeny("04")
    fej = ['Sorszám', 'Átadás dátuma', 'Hulladék megnevezése', 'Hulladékkód', 'Mennyiség', 'Mértékegység', 'Kezelési kód']
    kinyer(_doc("hulladek/hulladekatadasi_igazolasok_2025.xlsx", {"H": [fej,
        ['1', '2025-03-01', 'papír', '15 01 01', 1500, 'kilogramm', 'R3'],
        ['2', '2024-12-20', 'papír', '15 01 01', 1, 't', 'R3'],
        ['Összesen', None, None, None, 2.5, 't', None]]}), e)
    assert abs(sum(t.mennyiseg for t in e.tetelek if t.tipus == "hulladek") - 1.5) < 1e-9


def test_h10_nem_targyevi_tankolas():
    e = Eredmeny("04")
    uzemanyag(Dokumentum(ut=Path("a"), rel="a", szoveg="2024.12.30. M1 pihenő MNT-203 Gázolaj 45,62 l 626,52 28 582\n"
                         "2025.01.04. M1 pihenő MNT-203 Gázolaj 40,00 l 626,52 25 061\n"), e)
    assert [t.mennyiseg for t in e.tetelek] == [40.0]


def test_h11_napelem_termeles_minusz_betaplalas():
    e = Eredmeny("04")
    kinyer(_doc("egyeb/napelem_termeles_2025.xlsx", {"N": [['Hónap', 'Termelés (kWh)', 'Hálózatba betáplált (kWh)'],
                                                          ['január', 1000, 200]]}), e)
    assert [t.mennyiseg for t in e.tetelek if t.tipus == "napelem_sajat"] == [800.0]


def test_h14_kerekites_fel_felfele():
    assert _tipusos("V01", 2.5) == 3 and _tipusos("T01", 1850.7) == 1851
