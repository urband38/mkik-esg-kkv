"""S-03: óriás oldal OCR-felbontása korlátozott. S-06: az LLM értéke csak akkor fogadható el, ha az idézetben szerepel."""
from types import SimpleNamespace

from motor import llm
from motor.olvaso import _ocr_felbontas


def test_a4_marad_300_dpi():
    assert _ocr_felbontas(SimpleNamespace(width=595, height=842)) == 300


def test_oriasi_oldal_kisebb_felbontas():
    dpi = _ocr_felbontas(SimpleNamespace(width=14400, height=14400))
    assert (14400 / 72 * dpi) ** 2 <= 40_000_000 * 1.01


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
