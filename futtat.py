"""Parancssori futtatás egy cégre – ugyanazt a motort használja, mint a felület.

  python futtat.py <cég_mappa> <cégkód> [--valaszok valaszok.json] [--ki kimenetek/]

A valaszok.json a hiánypótló kérdésekre adott válaszokat tartalmazza (kulcs: ARBEVETEL, T01, P01, ...).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from motor.export import ment_csv, ment_json
from motor.folyamat import feldolgoz, nyitott_kerdesek
from motor.jelentes import kerdoiv_pdf, kerdoiv_xlsx, pdf_jelentes

CEGEK = {"01": "Kovászos Kenyér Kft.", "02": "Precízfém Kft.", "03": "Tiszaút Trans Kft.", "04": "PapírPont Nyomda Kft."}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("mappa", type=Path)
    p.add_argument("ceg")
    p.add_argument("--valaszok", type=Path)
    p.add_argument("--ki", type=Path, default=Path("kimenetek"))
    a = p.parse_args()

    valaszok = json.loads(a.valaszok.read_text(encoding="utf-8")) if a.valaszok else {}
    e = feldolgoz(a.mappa, a.ceg, valaszok)
    a.ki.mkdir(parents=True, exist_ok=True)
    nev = CEGEK.get(a.ceg, a.ceg)
    hibak = ment_json(e, a.ki / f"{a.ceg}_kimenet.json")
    ment_csv(e, a.ki / f"{a.ceg}_kimenet.csv")
    pdf_jelentes(e, nev, a.ki / f"{a.ceg}_vsme_jelentes.pdf")
    kerdoiv_xlsx(e, nev, a.ki / f"{a.ceg}_kerdoiv.xlsx")
    kerdoiv_pdf(e, nev, a.ki / f"{a.ceg}_kerdoiv.pdf")
    print(f"Kész: {a.ki}/  · anomáliák: {', '.join(e.anomalia_kodok()) or '—'}")
    for h in hibak:
        print("  FIGYELEM:", h)
    for h in e.hianyzo_kerdesek:
        print("  NEM KIOLVASOTT:", h)
    for d in e.dokumentumok:
        if d["tipus"] in ("egyeb", "olvashatatlan") or (not d["tetelek"] and d["tipus"] not in ("flotta", "cegadatok", "hr")):
            print(f"  ELLENŐRIZENDŐ DOKUMENTUM: {d['fajl']} (típus: {d['tipus']}, kiolvasott tétel: {d['tetelek']})")
    nyitott = [k.kulcs for k in nyitott_kerdesek(e)]
    if nyitott:
        print("  MEGVÁLASZOLATLAN HIÁNYPÓTLÓ KÉRDÉS:", ", ".join(nyitott))


if __name__ == "__main__":
    main()
