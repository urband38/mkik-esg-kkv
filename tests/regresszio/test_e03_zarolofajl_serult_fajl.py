"""E-03: Office-zárolófájl (~$…xlsx) és sérült fájl ne állítsa le a teljes feldolgozást."""
from motor.folyamat import feldolgoz
from motor.olvaso import beolvas_mappa


def test_zarolofajl_kihagyva_serult_jelezve(tmp_path):
    (tmp_path / "hulladek").mkdir()
    (tmp_path / "hulladek" / "~$hulladekatadasi_igazolasok_2025.xlsx").write_bytes(b"\x00" * 165)
    (tmp_path / "szamlak").mkdir()
    (tmp_path / "szamlak" / "serult.pdf").write_bytes(b"nem pdf")
    doks = beolvas_mappa(tmp_path)
    assert [d.rel for d in doks] == ["szamlak/serult.pdf"]
    assert doks[0].hiba
    e = feldolgoz(tmp_path, "04", {})
    assert any("serult.pdf" in k and "nem olvasható" in k for k in e.hianyzo_kerdesek)
