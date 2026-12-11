"""E-01: hiányzó gázhónap pótlásakor a m³-es mérőállás-különbséget kWh-ra kell váltani."""
from motor.modell import Eredmeny, Forras, Tetel
from motor.szamitas import hianyzo_honapok


def _gaz(tol, ig, kwh, ny, z):
    return Tetel("foldgaz", kwh, "kWh", tol, ig, Forras(f"{tol}.pdf", "Elszámolt energia", ""),
                 {"nyers_mennyiseg": kwh, "nyito": ny, "zaro": z})


def test_gaz_potlas_kwh_ban():
    e = Eredmeny("01")
    e.tetelek += [_gaz("2025-06-01", "2025-06-30", 28_000, 246_241, 249_241),   # 3000 m³ → 9,333 kWh/m³
                  _gaz("2025-08-01", "2025-08-31", 31_000, 252_308, 255_608)]   # 3300 m³ → 9,394 kWh/m³
    hianyzo_honapok(e)
    potolt = [t for t in e.tetelek if t.meta.get("potolt")]
    assert len(potolt) == 1
    arany = (28_000 / 3000 + 31_000 / 3300) / 2
    assert abs(potolt[0].mennyiseg - 3067 * arany) < 1e-6      # nem 3067 „kWh”


def test_villamos_potlas_valtozatlan():
    e = Eredmeny("01")
    e.tetelek += [Tetel("villamos_halozat", 3000, "kWh", "2025-04-01", "2025-04-30", Forras("a", "", ""),
                        {"nyers_mennyiseg": 3000, "nyito": 10_000, "zaro": 13_000}),
                  Tetel("villamos_halozat", 3100, "kWh", "2025-06-01", "2025-06-30", Forras("b", "", ""),
                        {"nyers_mennyiseg": 3100, "nyito": 16_200, "zaro": 19_300})]
    hianyzo_honapok(e)
    assert [t.mennyiseg for t in e.tetelek if t.meta.get("potolt")] == [3200]
