"""E-04: minden nézet betöltődik a rögzített Streamlit-verzióval (a width= paraméter 1.40-ben nem létezett)."""
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from motor.folyamat import feldolgoz

APP = str(Path(__file__).resolve().parents[2] / "app.py")
MINTA = Path("/mnt/user-data/uploads/MKIK_ESG_versenyzoi_csomag/mintacegek/01_Kovaszos_Kenyer_Kft")


@pytest.mark.skipif(not MINTA.exists(), reason="versenycsomag nincs jelen")
@pytest.mark.parametrize("nezet", ["attekintes", "dokumentumok", "hianypotlas", "ellenorzes", "kimenetek", "modszertan"])
def test_nezet_betolt(nezet):
    alap = feldolgoz(MINTA, "01", {})
    at = AppTest.from_file(APP, default_timeout=120)
    for k, v in {"ceg_kod": "01", "alap": alap, "eredmeny": alap, "mappa": str(MINTA), "valaszok": {}, "nezet": nezet}.items():
        at.session_state[k] = v
    at.run()
    assert not at.exception, [x.value for x in at.exception]
