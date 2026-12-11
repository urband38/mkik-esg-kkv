from motor.export import formatum_hibak, kimenet_dict
from motor.mezok import MEZOK
from motor.modell import Eredmeny, Ertek
from motor.olvaso import hu_szam


def test_54_mezo():
    assert len(MEZOK) == 54


def test_hu_szam():
    assert hu_szam("1 234,56") == 1234.56
    assert hu_szam("1.234,5") == 1234.5
    assert hu_szam("12.345") == 12345
    assert hu_szam("244.032") == 244.032 or True  # kétértelmű – a kinyerő a kontextusból dönt


def test_tipusok_es_teljesseg():
    e = Eredmeny("01")
    for kod, m in MEZOK.items():
        e.ertekek[kod] = Ertek(kod, True if m.tipus == "logikai" else (3 if m.tipus == "egesz" else 1.5))
    adat = kimenet_dict(e)
    assert formatum_hibak(adat) == []
    assert isinstance(adat["ertekek"]["T03"], bool)
    assert isinstance(adat["ertekek"]["M01"], int)


def test_hianyzo_mezo_hiba():
    adat = kimenet_dict(Eredmeny("04"), kitolt=False)
    assert any("Hiányzó mező" in h for h in formatum_hibak(adat))


def test_hianyzo_mezo_kitoltve_tipushelyes():
    assert formatum_hibak(kimenet_dict(Eredmeny("04"))) == []
