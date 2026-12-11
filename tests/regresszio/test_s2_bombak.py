"""S2-02/S2-03: kép- és XLSX-bomba nem fogyaszthatja el a memóriát; hibaként jelenik meg, a futás megy tovább."""
import zipfile

from PIL import Image

from motor.olvaso import beolvas_mappa


def test_oriasi_kep_hibakent(tmp_path):
    Image.new("1", (13000, 13000)).save(tmp_path / "nagy.png")
    d = beolvas_mappa(tmp_path)
    assert d[0].hiba and "túl nagy" in d[0].hiba


def test_xlsx_bomba_hibakent(tmp_path):
    with zipfile.ZipFile(tmp_path / "bomba.xlsx", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("xl/worksheets/sheet1.xml", "0" * (60 * 1024 * 1024))
    d = beolvas_mappa(tmp_path)
    assert d[0].hiba and "Excel" in d[0].hiba
