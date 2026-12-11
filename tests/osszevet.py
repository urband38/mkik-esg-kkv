"""Fejlesztői önellenőrzés: a 01–03 mintacégek kimenete a referenciákkal összevetve (ellenorzo.py szabálya)."""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from motor.folyamat import feldolgoz
from motor.export import kimenet_dict

CSOMAG = Path(sys.argv[1] if len(sys.argv) > 1 else "../verseny/MKIK_ESG_versenyzoi_csomag")
for kod in ["01", "02", "03"]:
    mappa = next((CSOMAG / "mintacegek").glob(f"{kod}_*"))
    val = json.loads((Path(__file__).parent / "valaszok" / f"{kod}.json").read_text())
    e = feldolgoz(mappa, kod, val)
    ki = Path(f"/tmp/ki_{kod}.json"); ki.write_text(json.dumps(kimenet_dict(e), ensure_ascii=False))
    ref = next((CSOMAG / "fejlesztesi_referencia").glob(f"{kod}_*"))
    r = subprocess.run([sys.executable, str(CSOMAG / "kimeneti_formatum/ellenorzo.py"), str(ki), str(ref)], capture_output=True, text=True)
    print(f"===== {kod}"); print(r.stdout[-2500:], r.stderr[-800:])
    if e.hianyzo_kerdesek: print("  nem kiolvasott:", e.hianyzo_kerdesek[:5])
