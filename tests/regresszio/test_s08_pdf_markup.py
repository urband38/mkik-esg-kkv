"""S-08: '<' a fájlnévben / forrássorban ne törje el a PDF-jelentést."""
from motor.jelentes import kerdoiv_pdf, pdf_jelentes
from motor.modell import Eredmeny, Ertek, Forras


def test_pdf_kisebb_jel(tmp_path):
    e = Eredmeny("04")
    e.ertekek["E01"] = Ertek("E01", 1.0, "képlet", [Forras("szamla<x.pdf", "sor < 20 kW", "")])
    e.anomalia("HIANYZO_SZAMLA", "leírás <b", "szamla<x.pdf")
    pdf_jelentes(e, "Próba & Társa <Kft>", tmp_path / "j.pdf")
    kerdoiv_pdf(e, "Próba <Kft>", tmp_path / "k.pdf")
    assert (tmp_path / "j.pdf").stat().st_size > 1000
