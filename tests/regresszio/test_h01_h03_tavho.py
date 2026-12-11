"""H-01..H-03: távhő – mérőállás a pótláshoz, fűtés+HMV bontás, egység a szám előtt, MJ, díjsor-tartalék."""
from pathlib import Path

import pytest

from motor.kinyeres import tavho
from motor.modell import Eredmeny
from motor.olvaso import Dokumentum
from motor.szamitas import hianyzo_honapok

GJ = 277.78


def _e(szoveg, tol="2025.01.01.", ig="2025.01.31."):
    e = Eredmeny("04")
    tavho(Dokumentum(ut=Path("a.pdf"), rel=f"szamlak/tavho/{tol}.pdf",
                     szoveg=f"Elszámolási időszak {tol} – {ig}\n" + szoveg), e)
    return e


@pytest.mark.parametrize("szoveg,gj", [
    ("Fűtési hőfogyasztás 40,000 GJ\nHasználati melegvíz hőfogyasztás 5,500 GJ\n", 45.5),
    ("Fűtési hőfogyasztás 40,000 GJ\nHMV hőfogyasztás 5,500 GJ\nÖsszes hőfogyasztás 45,500 GJ\n", 45.5),
    ("Elszámolt hőmennyiség 45,5 GJ\nebből fűtés 40 GJ\nebből HMV 5,5 GJ\n", 45.5),
    ("Elszámolt hőmennyiség (GJ) 45,5\n", 45.5),
    ("Elszámolt hőmennyiség 163 800 MJ\n", 163800 / 3.6 / GJ),
    ("Hődíj 45,5 GJ 7 000 Ft/GJ 318 500\n", 45.5),
])
def test_tavho_formak(szoveg, gj):
    e = _e(szoveg)
    assert len(e.tetelek) == 1 and abs(e.tetelek[0].mennyiseg - gj * GJ) < 1e-6


def test_tavho_hianyzo_honap_meroallasbol():
    e = Eredmeny("04")
    for tol, ig, ny, z in [("2025.05.01.", "2025.05.31.", "1 000,0", "1 020,0"), ("2025.07.01.", "2025.07.31.", "1 035,0", "1 050,0")]:
        tavho(Dokumentum(ut=Path("a"), rel=f"{tol}.pdf", szoveg=f"Elszámolási időszak {tol} – {ig}\nNyitó mérőállás {ny} GJ\n"
                         f"Záró mérőállás {z} GJ\nElszámolt hőmennyiség {float(z.replace(' ','').replace(',','.')) - float(ny.replace(' ','').replace(',','.')):.1f} GJ\n".replace(".", ",", 0)), e)
    hianyzo_honapok(e)
    potolt = [t for t in e.tetelek if t.meta.get("potolt")]
    assert len(potolt) == 1 and abs(potolt[0].mennyiseg - 15 * GJ) < 1e-6
