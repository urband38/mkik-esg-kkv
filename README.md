# {green.intelligence} – ESG-jelentés kisvállalkozásoknak (MKIK AI hackathon 2026)

Magyar nyelvű webes eszköz, amely egy kisvállalkozás számláiból és nyilvántartásaiból félautomatikusan
elkészíti a **VSME alapmodul szerinti jelentést**, a **kitöltött beszállítói ESG-kérdőívet** és az
**MKIK-ESG-2026 gépi kimenetet** – úgy, hogy minden szám visszavezethető a forrásdokumentumra és a képletre.

> ⚠️ Az eszköz mesterséges intelligenciát is használhat, a kimenete **nem szakértői tanácsadás**.
> Csak a verseny fiktív adataival használtuk.

## Indítás (egy parancs)

```bash
docker compose up --build
```

Majd böngészőben: <http://localhost:8501>

Helyben futó nyílt nyelvi modellel (opcionális, Ollama):

```bash
LLM_URL=http://ollama:11434/v1 LLM_MODELL=qwen2.5:7b-instruct docker compose --profile llm up --build
docker compose exec ollama ollama pull qwen2.5:7b-instruct
```

EU-s felhőmodellel (pl. Mistral): `LLM_URL=https://api.mistral.ai/v1 LLM_MODELL=mistral-small-latest LLM_KULCS=...`
– a felület ilyenkor **sárga figyelmeztetéssel jelzi**, hogy adat harmadik félhez kerül.

## Adatvédelem és helyi futtatás

- **Alapértelmezés: nincs nyelvi modell, nincs külső adatküldés.** A kinyerés szabályalapú (pdfplumber, helyi Tesseract OCR),
  a számítás determinisztikus Python-kód – a teljes feldolgozás a saját gépen, Docker-konténerben fut.
- **Nyelvi modell csak tartalékként**, ha egy számla szerkezetét a szabályok nem ismerik fel – és csak a dokumentumban
  *szó szerint* szereplő sort fogadjuk el (hallucináció-szűrő). Konfigurációval cserélhető (`LLM_URL`, `LLM_MODELL`, `LLM_KULCS`,
  bármely OpenAI-kompatibilis végpont): helyben futó Ollama, vagy EU-s szolgáltató (pl. Mistral).
- **A felület jelzi**, ha adat harmadik félhez kerül (sárga figyelmeztetés a külső végpont nevével); helyi modellnél zöld jelzés.
- Az eszköz minden oldalon jelzi, hogy **mesterséges intelligenciát használó eszköz**, és a kimenet **nem szakértői tanácsadás**.
- A nyilvános Railway-demó csak a verseny fiktív adataival használandó; éles adatokhoz a helyi (Docker) futtatás javasolt.

## Használat

1. **Feltöltés** – a cég dokumentumai ZIP-ben (mappaszerkezettel) vagy egyenként: PDF- és képszámlák, Excel-táblák.
2. **Hiánypótló kérdések** – egyszerű magyar kérdések arra, ami a dokumentumokból nem olvasható ki (árbevétel, terület, szabályzatok…).
3. **Ellenőrzés** – minden mutató értéke, forrása és képlete egy táblázatban; javítható; a gyanús és hiányzó értékek jelölve, a felismert buktatók anomáliakóddal.
4. **Letöltés** – PDF-jelentés, kérdőív (Excel és PDF), gépi JSON és CSV.

Parancssorból:

```bash
python futtat.py <cég_mappa> 04 --valaszok valaszok.json --ki kimenetek/
```

## Felépítés

| Modul | Feladat |
|---|---|
| `motor/olvaso.py` | PDF-szöveg, szkennelt dokumentum OCR (tesseract, magyar), Excel, CSV |
| `motor/kinyeres.py` | dokumentumtípus-felismerés, szabályalapú kinyerés |
| `motor/anomaliak.py` | buktatók: hiányzó/helyesbítő számla, átnyúló időszak, kiugró érték, MJ/GJ/tonna/palack, flottaváltozás, minimálbér |
| `motor/szamitas.py` | mutatószámítás a `modszertan.md` szerint; a tényezők az `adatok/tenyezok.json`-ból jönnek, **nem a nyelvi modellből** |
| `motor/kerdesek.py` | hiánypótló párbeszéd |
| `motor/export.py` | MKIK-ESG-2026 JSON/CSV és formátumellenőrzés |
| `motor/jelentes.py` | PDF-jelentés és kérdőív |
| `motor/llm.py` | cserélhető nyelvi modell (OpenAI-kompatibilis API), alapból kikapcsolva |

**Elvek:** a számítás determinisztikus, közbenső értéket nem kerekítünk; minden érték `{érték, forrás, képlet, anomáliák}`
rekordként utazik; a tulajdonosi válaszokat az eszköz kérdezi, nem olvassa be fájlból.

## Eredmény a mintacégeken

A versenycsomag `ellenorzo.py`-jával mérve (a tulajdonosi kérdésekre adott válaszokkal):

| Cég | Egyező mezők | Pont | Felismert anomáliák |
|---|---|---|---|
| 01 Kovászos Kenyér Kft. | 54/54 | 30/30 | 2/2 |
| 02 Precízfém Kft. | 54/54 | 30/30 | 4/4 |
| 03 Tiszaút Trans Kft. (szkennelt kivonattal) | 54/54 | 30/30 | 4/4 |

```bash
python tests/osszevet.py <versenyzoi_csomag_mappa>
```

A szkennelt üzemanyag-kivonatnál az OCR-t tranzakciónként ellenőrizzük: a *mennyiség × egységár = bruttó összeg*
összefüggésből a legkevesebb számjegy-javítással konzisztens olvasatot választjuk, így a félreolvasott számjegyek is
javíthatók – a javított sorok forrása „OCR-tranzakció” jelöléssel szerepel.

## Tesztek

```bash
pip install -r requirements.txt
pytest -q
```

## Licenc

MIT – © Magyar Kereskedelmi és Iparkamara, bármely vállalkozó szabadon használhatja.
