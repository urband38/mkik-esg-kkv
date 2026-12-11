"""Cserélhető nyelvi modell (OpenAI-kompatibilis API: Ollama helyben, Mistral EU-ban, bármi más).

Alapértelmezés: KI VAN KAPCSOLVA – a számítás determinisztikus, a modell csak tartalék kinyerésre
és magyarázatra kell. Környezeti változók:
  LLM_URL      pl. http://ollama:11434/v1  vagy  https://api.mistral.ai/v1
  LLM_MODELL   pl. qwen2.5:7b-instruct    vagy  mistral-small-latest
  LLM_KULCS    API-kulcs (helyi modellhez üres)
"""
from __future__ import annotations

import json
import re
import os
import urllib.request
from urllib.parse import urlparse

HELYI_HOSTOK = {"localhost", "127.0.0.1", "ollama", "host.docker.internal", "::1"}


def beallitas() -> dict:
    url = os.getenv("LLM_URL", "").strip()
    return {"url": url, "modell": os.getenv("LLM_MODELL", ""), "kulcs": os.getenv("LLM_KULCS", "")}


def aktiv() -> bool:
    return bool(beallitas()["url"])


def adatkezeles_allapot() -> tuple[str, str]:
    """(szint, magyar szöveg) – a felület ezt mutatja, hogy a felhasználó tudja, hova kerül az adat."""
    b = beallitas()
    if not b["url"]:
        return "helyi", "Nyelvi modell kikapcsolva – a dokumentumok nem kerülnek külső MI-szolgáltatóhoz (a számítás szabályalapú)."
    host = urlparse(b["url"]).hostname or ""
    if host in HELYI_HOSTOK:
        return "helyi", f"Helyben futó nyelvi modell ({b['modell']}) – az adat nem hagyja el a gépet."
    return "harmadik_fel", (f"Figyelem: a dokumentumrészletek külső szolgáltatóhoz ({host}) kerülnek "
                            f"feldolgozásra ({b['modell']}).")


def kerdez(rendszer: str, uzenet: str, json_valasz: bool = False) -> str:
    b = beallitas()
    torzs = {"model": b["modell"], "temperature": 0,
             "messages": [{"role": "system", "content": rendszer}, {"role": "user", "content": uzenet}]}
    if json_valasz:
        torzs["response_format"] = {"type": "json_object"}
    req = urllib.request.Request(b["url"].rstrip("/") + "/chat/completions", data=json.dumps(torzs).encode(),
                                 headers={"Content-Type": "application/json",
                                          **({"Authorization": f"Bearer {b['kulcs']}"} if b["kulcs"] else {})})
    with urllib.request.urlopen(req, timeout=120) as v:
        return json.loads(v.read())["choices"][0]["message"]["content"]


def kinyer_ertek(dokumentum_szoveg: str, mit: str) -> dict | None:
    """Tartalék kinyerés: csak a dokumentumban szó szerint szereplő számot adhatja vissza, idézettel."""
    if not aktiv():
        return None
    rendszer = ("Számlákból adatot nyersz ki. Csak olyan számot adj vissza, ami szó szerint szerepel a szövegben. "
                'Válasz JSON: {"ertek": szám vagy null, "egyseg": "...", "idezet": "a sor szó szerint"}')
    try:
        adat = json.loads(kerdez(rendszer, f"Keresd meg: {mit}\n\n---\n{dokumentum_szoveg[:12000]}", True))
    except Exception:
        return None
    # Hallucináció-szűrő: az idézetnek tényleg szerepelnie kell a dokumentumban.
    if not isinstance(adat, dict) or not isinstance(adat.get("idezet"), str) or adat["idezet"].strip() not in dokumentum_szoveg:
        return None
    # …és a visszaadott számnak szerepelnie kell az idézett sorban (prompt injection / tévesztés ellen).
    from .olvaso import _SZAM, hu_szam
    if isinstance(adat.get("ertek"), bool):
        return None
    try:
        ertek = float(adat.get("ertek"))
    except (TypeError, ValueError):
        return None
    szamok = []
    for m in re.finditer(_SZAM, adat["idezet"]):
        try:
            szamok.append(hu_szam(m.group(0)))
        except ValueError:
            pass
    if not any(abs(sz - ertek) < 1e-9 for sz in szamok):
        return None
    adat["ertek"] = ertek
    return adat
