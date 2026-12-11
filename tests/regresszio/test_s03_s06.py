"""S-03: óriás oldal OCR-felbontása korlátozott. S-06: az LLM értéke csak akkor fogadható el, ha az idézetben szerepel."""
from types import SimpleNamespace

from motor import llm
from motor.olvaso import _ocr_felbontas


def test_a4_marad_300_dpi():
    assert _ocr_felbontas(SimpleNamespace(width=595, height=842)) == 300


def test_oriasi_oldal_kisebb_felbontas():
    dpi = _ocr_felbontas(SimpleNamespace(width=5000, height=5000))
    assert dpi >= 50 and (5000 / 72 * dpi) ** 2 <= 40_000_000 * 1.01


def test_szabvanyon_kivuli_oldal_hiba():  # S2-01
    import pytest
    for w in (14400, 200_000):
        with pytest.raises(ValueError):
            _ocr_felbontas(SimpleNamespace(width=w, height=w))


def _valasz(monkeypatch, valasz):
    monkeypatch.setattr(llm, "aktiv", lambda: True)
    monkeypatch.setattr(llm, "kerdez", lambda *a, **k: valasz)


def test_llm_ertek_nincs_az_idezetben(monkeypatch):
    _valasz(monkeypatch, '{"ertek": 999999, "egyseg": "kWh", "idezet": "Elszámolt fogyasztás 3 100 kWh"}')
    assert llm.kinyer_ertek("Elszámolt fogyasztás 3 100 kWh\n", "fogyasztás") is None


def test_llm_ertek_az_idezetben(monkeypatch):
    _valasz(monkeypatch, '{"ertek": 3100, "egyseg": "kWh", "idezet": "Elszámolt fogyasztás 3 100 kWh"}')
    assert llm.kinyer_ertek("Elszámolt fogyasztás 3 100 kWh\n", "fogyasztás")["ertek"] == 3100


def test_llm_nem_szam_ertek(monkeypatch):
    _valasz(monkeypatch, '{"ertek": "sok", "egyseg": "kWh", "idezet": "Elszámolt fogyasztás 3 100 kWh"}')
    assert llm.kinyer_ertek("Elszámolt fogyasztás 3 100 kWh\n", "fogyasztás") is None


def test_s2_07_llm_egyseg_az_idezetben(monkeypatch):
    from pathlib import Path

    from motor.kinyeres import llm_tartalek
    from motor.modell import Eredmeny
    from motor.olvaso import Dokumentum
    _valasz(monkeypatch, '{"ertek": 3100, "egyseg": "GJ", "idezet": "Hőfogyasztás 3 100 kWh"}')
    e = Eredmeny("04")
    d = Dokumentum(ut=Path("a"), rel="a", szoveg="Hőfogyasztás 3 100 kWh\n")
    assert llm_tartalek(d, e, "tavho", "hő", "kWh") is False and not e.tetelek
    _valasz(monkeypatch, '{"ertek": true, "egyseg": "kWh", "idezet": "Hőfogyasztás 3 100 kWh"}')
    assert llm.kinyer_ertek("Hőfogyasztás 3 100 kWh\n", "hő") is None
