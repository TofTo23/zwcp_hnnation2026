# HydroPlon – asystent wody na Twojej działce

**Zespół:** _[nazwa zespołu]_ · **Zadanie:** KOWR – „Zatrzymaj wodę, chroń plony” (HackNation 2026)

HydroPlon mówi rolnikowi, **ile wody jest w glebie na jego działce, jak ją zatrzymać i czy podlewać**.
Wystarczy numer działki albo kliknięcie na mapie – wynik dla dowolnej działki w Polsce i dowolnego dnia
z ostatnich 10 lat pojawia się po ok. 7–10 s (kolejne analizy tej samej działki: 1–3 s).

| | Co dostaje rolnik |
|---|---|
| 💧 **Stan wody dziś** | ryzyko suszy (kolor, ikona, tekst), wskaźnik „Zapas wody w glebie” 0–100 i przyczyny w liczbach |
| 🌾 **Jak zatrzymać wodę** | 3 sposoby dobrane do pory roku (np. listopad: ściernisko na zimę, zastawki, obornik do 30 XI) – każdy jako fiszka: co zrobić, korzyść w liczbach, dlaczego działa |
| 🚿 **Nawadnianie** | ile wody: dawka w mm, z deszczowni (ze stratami), m³ na działkę i na cały sezon – zależnie od uprawy |
| 📱 **Na polu** | kod QR otwiera wynik na telefonie (tryb mobilny w przeglądarce lub aplikacja Flutter) |

Aplikacja działa **bez logowania, bez bazy danych i bez zapisywania czegokolwiek w przeglądarce**. Każda liczba ma
źródło (IMGW, GUGiK, IUNG-PIB, Copernicus, NASA POWER), a brak danych to komunikat, nie zgadywanie.

---

## Spis treści

1. [Szybki start](#1-szybki-start)
2. [Jak korzystać](#2-jak-korzystać)
3. [Jak to działa](#3-jak-to-działa)
4. [Architektura i katalogi](#4-architektura-i-katalogi)
5. [Dane – źródła i daty pobrania](#5-dane--źródła-i-daty-pobrania)
6. [Biblioteki, licencje i narzędzia AI](#6-biblioteki-licencje-i-narzędzia-ai)
7. [Ograniczenia](#7-ograniczenia)
8. [Testy, skalowanie, bezpieczeństwo](#8-testy-skalowanie-bezpieczeństwo)
9. [Rozwój](#9-rozwój)

Szczegóły w osobnych dokumentach: [metodyka i jakość danych](docs/metodyka.md) ·
[model AI i benchmark](docs/model_ai.md) · [przegląd literatury](docs/przeglad_literatury.md)

---

## 1. Szybki start

Wybierz jeden sposób – od najprostszego:

### A. W przeglądarce, bez instalacji (GitHub Codespaces)

[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/TofTo23/zwcp_hnnation2026?quickstart=1)

Kliknij przycisk (wymagane konto GitHub) i zatwierdź **Create codespace**. Po ok. 2–3 min instalacji aplikacja
uruchamia się sama i otwiera w nowej karcie. Jeśli karta się nie otworzy: zakładka **Ports** → port 8000
„HydroPlon” → ikona globusa. Darmowy limit GitHub to 60 godzin miesięcznie na konto.

### B. Gotowy obraz Dockera (jedno polecenie)

```bash
docker run -p 8000:8000 ghcr.io/tofto23/zwcp_hnnation2026
```

Otwórz **http://localhost:8000**. Obraz buduje GitHub Actions przy każdej zmianie na `main` – nic nie kompiluje się
lokalnie. Budowanie z kodu: `docker compose up --build`.

### C. Windows z Pythonem

Wymagany Python 3.11+ (testowano 3.12). W katalogu repozytorium:

```powershell
.\run.ps1
```

Skrypt tworzy `.venv`, instaluje zależności i uruchamia serwer: **http://127.0.0.1:8000**.

<details>
<summary>Uruchomienie ręczne (bez skryptu)</summary>

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

</details>

We wszystkich sposobach przetworzone dane (archiwum IMGW, SoilGrids, progi KBW, model AI) są w repozytorium – nic
nie trzeba pobierać. Pierwsza analiza nowej działki trwa ok. 7–10 s (dane pobierane na żywo z IMGW, GUGiK,
Copernicus), kolejne 1–3 s.

**Test z telefonem** (kod QR z wyniku): przy sposobie C uruchom `.\run.ps1 -Lan` i otwórz stronę pod adresem
komputera w sieci Wi-Fi wypisanym w konsoli (np. `http://192.168.1.20:8000`).

**Aplikacja mobilna Flutter** (`mobile/`): plik APK buduje GitHub Actions przy każdej zmianie w `mobile/`
(artefakt `hydroplon-mobile-apk` w zakładce Actions). Lokalnie: `cd mobile && flutter pub get && flutter build apk`.

## 2. Jak korzystać

1. **Start.** Wpisz numer działki (np. `Zielonka 273/12` albo `040301_2.0010.273/12`), wybierz uprawę
   (domyślnie „Brak uprawy”, 5 najczęstszych upraw jako kafelki z ikonami, pozostałe pod „Zobacz więcej”) i datę
   (domyślnie dziś). Nie znasz numeru? „Wybierz działkę na mapie” – wpisz adres lub miejscowość.
2. **Mapa.** Zdjęcie lotnicze GUGiK, granice działek, GPS. Kliknięte pole pokazuje numer, powierzchnię, użytek,
   klasę bonitacyjną i obiekty cenne wodnie w sąsiedztwie. Przycisk **„Sprawdź wilgotność gleby”** uruchamia analizę –
   dane pobierają się już w tle po kliknięciu, więc wynik jest po 1–3 s.
3. **Wynik: mapa i 3 karty** – *Stan wody dziś*, *Jak zatrzymać wodę* (3 sposoby na teraz + lista pozostałych,
   każdy otwiera fiszkę), *Nawadnianie* (ilość wody). Mapa ma dwa widoki: **Spływ wody** (kierunki spływu, zagłębienia
   z pojemnością w m³, punkty odpływu) i **Kategorie gleb** (IUNG-PIB).
4. **Pasek u góry:** „Wyszukaj ponownie”, „Analiza szczegółowa”, „Pobierz krótki raport PDF” (jedna strona – to, co
   widać na ekranie) i „Otwórz w telefonie (kod QR)”.
5. **Analiza szczegółowa:** historia suszy z 10 lat, prognoza AI wilgotności strefy korzeniowej na 14 dni, lista
   wszystkich sposobów zatrzymania wody oraz źródła danych z datą, aktualnością i niepewnością. Eksport: pełny PDF i JSON.
6. **Na telefonie:** kod QR otwiera **tryb mobilny** w przeglądarce (ryzyko suszy, 3 najważniejsze działania jako
   fiszki z „Oznacz jako zrobione”, mapa z GPS „Tu jesteś”, krótki raport PDF). Ten sam kod czyta **aplikacja Flutter**:
   uprawa i działka, decyzja na dziś, dawka wody i pogoda. Kod QR zawiera tylko numer działki, uprawę i datę.

Interfejs stosuje zasady UX: mało wyborów na starcie (Hick), duże cele dotykowe ≥ 44–48 px (Fitts), 3 kluczowe
działania (Miller), szczegóły dopiero po rozwinięciu, stan sygnalizowany kolorem + ikoną + tekstem (WCAG),
etykiety ARIA i obsługa klawiaturą.

**API** (OpenAPI/Swagger): `http://127.0.0.1:8000/docs`, np.
`POST /api/analyze {"parcel_id": "...", "crop": "ziemniak", "date": "2025-07-10"}`
(opcjonalnie `"compaction": "none" | "moderate" | "strong"` – zagęszczenie gleby).

## 3. Jak to działa

| Problem rolnika | Odpowiedź HydroPlon |
|---|---|
| Dane o suszy są rozproszone i wymagają wiedzy GIS | jeden krok: numer działki lub kliknięcie → wynik w języku rolnika |
| Komunikaty suszowe nie mówią, co zrobić na **mojej** działce | zalecenia z gleby (IUNG, klasa bonitacyjna EGiB), rzeźby terenu, uprawy i jej fazy |
| Nie wiadomo, gdzie zatrzymać wodę | mapa zagłębień (m³), linii spływu i punktów odpływu z modelu terenu |
| Nawadnianie „na oko” | dawka z bilansu FAO-56 i prognozy 14 dni, zależna od uprawy (ziemniak – pełne dawki, zboża – tylko ratunkowe) |
| Nie wiadomo, co zrobić **teraz** | działania dobrane do okresu rolniczego z miesiącami wykonania |
| Brak zaufania do „czarnych skrzynek” | każda liczba ze źródłem, przedział niepewności wyniku, jawne braki danych |

Analiza ma trzy kroki (szczegóły i równania: [docs/metodyka.md](docs/metodyka.md)):

- **Krok 1 – stan wody.** Wskaźnik 0–100 z 5 niezależnych wskaźników: bilans wodny FAO-56 (korygowany radarem
  Sentinel-1), KBW 60 dni z progami rozporządzenia MRiRW, SPI-90, wilgotność strefy korzeniowej NASA POWER i anomalia
  NDMI Sentinel-2 – z pewnością oceny i przedziałem 90%. Do tego podatność z 10 sezonów: miesiące największego ryzyka,
  lata suszy, szacowany spadek plonu.
- **Krok 2 – zatrzymanie wody.** Działania retencyjne i agrotechniczne w 3 poziomach kosztów (gleba → krajobraz →
  inwestycja), Top 3 z korzyścią w liczbach, dobór upraw i płodozmianu; każde działanie z miesiącami wykonania.
- **Krok 3 – nawadnianie.** Decyzja i dawka (netto, brutto, m³ na działkę, potrzeby sezonowe) zależne od uprawy:
  wysokie zapotrzebowanie (ziemniak, warzywa, sady) – do 35 mm, średnie (kukurydza, burak) – do 30 mm,
  niskie (zboża, rzepak, strączkowe) – tylko dawka ratunkowa do 20 mm.

**Model AI** – Temporal Fusion Transformer (Lim i in. 2021) prognozuje wilgotność strefy korzeniowej na 14 dni
z przedziałem P10–P90. Na teście 2023–2025 (129 960 prognoz) MAE 0,0022 wobec 0,0159 dla prognozy „bez zmian”
(poprawa o 86%); wygrał porównanie 9 podejść (GBM, hybrydy z bilansem, sieci). Działa przez ONNX Runtime (ok. 3 MB,
ok. 2 ms na działkę na CPU). Model AI **uzupełnia** fizyczny bilans – dawki liczy interpretowalny model FAO-56.
Szczegóły, douczanie i pełna tabela wyników: [docs/model_ai.md](docs/model_ai.md).

### HydroPlon a wskaźnik wilgotności gleby IMGW-PIB

IMGW-PIB publikuje w serwisie [agrometeo](https://agrometeo.imgw.pl/monitoring/susza_glebowa) wskaźnik wilgotności
gleby (produkt EUMETSAT H SAF: satelita ASCAT w modelu ECMWF). Porównanie tego, co dostaje rolnik:

| | Wskaźnik IMGW-PIB (agrometeo) | HydroPlon |
|---|---|---|
| **Dla jakiego miejsca** | średnia dla powiatu (siatka źródłowa ok. 25 km) | konkretna działka: gleba IUNG (~5 m), klasa bonitacyjna EGiB, teren z NMT, Sentinel-2 (20 m), Sentinel-1 (10 m) |
| **Uprawa** | jeden wskaźnik dla wszystkich upraw | zależnie od uprawy i fazy rozwoju (Kc, głębokość korzeni, próg stresu) – 15 upraw |
| **Prognoza** | 7 dni, tylko mapy, bez archiwum | 14 dni z przedziałem niepewności P10–P90 i opublikowaną dokładnością (o 86% lepiej niż prognoza „bez zmian”) |
| **Co z tym zrobić** | wartość w % | decyzja „podlewać czy nie”, dawka w mm i m³ na działkę, sposoby zatrzymania wody na tę porę roku |
| **Historia** | od 2018 r., po powiatach | dowolny dzień z ostatnich 10 lat dla dowolnej działki + ryzyko suszy z 10 sezonów |
| **Dostęp** | regulamin zabrania systematycznego pobierania | otwarte REST API (OpenAPI), eksport JSON i PDF |

**Zgodność ocen.** Porównaliśmy wskaźnik IMGW-PIB z wilgotnością strefy korzeniowej NASA POWER (GWETROOT – wielkość,
którą prognozuje model AI HydroPlon) w 6 powiatach rolniczych, kwiecień–październik 2023–2025 (642 dni na powiat):

| Powiat | Korelacja (warstwa IMGW 28–100 cm) | Zgodność odchyleń od normy miesięcznej |
|---|---|---|
| głubczycki | 0,90 | 0,82 |
| kościański | 0,89 | 0,60 |
| pyrzycki | 0,89 | 0,71 |
| inowrocławski | 0,87 | 0,59 |
| płoński | 0,84 | 0,48 |
| hrubieszowski | 0,59 | 0,06 |

W 5 z 6 powiatów przebieg wilgotności w sezonie jest bardzo zbliżony (r = 0,84–0,90) – ocena HydroPlon nie odbiega
od oceny instytutu. To porównanie dwóch modeli, nie pomiarów z pola: w Polsce nie ma otwartych pomiarów wilgotności
gleby za 2023–2025, więc nie da się rozstrzygnąć, które źródło jest bliżej rzeczywistości. Przewaga HydroPlon to
dokładność przestrzenna, uwzględnienie uprawy, dłuższa prognoza z niepewnością i konkretne zalecenia – nie
dokładność samego wskaźnika wilgotności. Model AI liczy na siatce NASA POWER (~0,5°); do działki wynik dopasowuje
bilans wodny FAO-56 z lokalną glebą, uprawą i pogodą IMGW. Dane IMGW użyto wyłącznie do tego porównania (bez
redystrybucji).

## 4. Architektura i katalogi

```
 Przeglądarka (PWA: HTML/JS, Leaflet, Chart.js)                       ┌──────────── źródła na żywo ────────────┐
   start → mapa → wynik → analiza (PDF/JSON)                         │ ULDK GUGiK (działka), OSM (adresy)      │
            │  REST/JSON                                              │ IMGW API: synop, hydro, ostrzeżenia     │
 FastAPI (backend/app/main.py) – walidacja, limity zapytań, CSP      │ NASA POWER (meteo + wilgotność gleby)   │
            │                                                         │ Open-Meteo (prognoza 16 dni)            │
 pipeline.py ── asyncio, równolegle, budżet czasu ~20 s ─────────────►│ IUNG-PIB WMS (kategorie gleb)           │
   │   sources/*  (cache SQLite, timeouts, fallbacki)                 │ Sentinel-2 L2A COG (Earth Search STAC)  │
   │                                                                  │ NMT GUGiK WCS / Copernicus DEM COG      │
   │   dane przetworzone wcześniej: IMGW 2005–2026 (522 posterunki),  └─────────────────────────────────────────┘
   │   SoilGrids PL 1 km, progi KBW, model ONNX
   ├─ analysis/meteo_fusion  – IMGW > NASA POWER > Open-Meteo > klimatologia (proweniencja każdego dnia)
   ├─ analysis/waterbalance  – FAO-56 (2 zbiorniki, SCS-CN, śnieg, fazy wg sumy temperatur)
   ├─ analysis/indices       – KBW (okresy i progi SMSR), SPI (rozkład gamma)
   ├─ analysis/vegetation    – interpretacja NDVI/NDMI zależna od uprawy i fazy, Kc z NDVI
   ├─ sources/terrain        – Priority-Flood, D8, TWI → zagłębienia, spływ, odpływy (GeoJSON)
   ├─ analysis/assess        – indeks sytuacji, pewność, podatność 10 sezonów
   ├─ analysis/recommend     – rekomendacje z uzasadnieniem, dopasowane do pory roku
   ├─ analysis/dataquality   – aktualność, dokładność i jakość danych, przedział niepewności wyniku
   ├─ sources/geocode        – wyszukiwanie adresów (OpenStreetMap Nominatim / Photon)
   └─ ml/forecaster (ONNX)   – prognoza AI (TFT); mechanizm douczania na pomiarach w kodzie, w prototypie wyłączony
```

| Katalog | Zawartość |
|---|---|
| `backend/app` | API (FastAPI), źródła danych, analizy, uruchamianie modelu AI |
| `backend/scripts` | przygotowanie danych (archiwum IMGW, SoilGrids) |
| `backend/data` | dane przetworzone wcześniej i model ONNX |
| `backend/tests` | testy metod |
| `frontend` | aplikacja web/PWA (HTML/JS, Leaflet, Chart.js) |
| `mobile` | aplikacja mobilna Flutter (Android) |
| `ml` | budowa zbioru, trening, benchmark, notatniki Colab |
| `docs` | metodyka, model AI, przegląd literatury |

## 5. Dane – źródła i daty pobrania

| Kategoria | Źródło | Zakres / rozdzielczość | Tryb | Data pobrania |
|---|---|---|---|---|
| przestrzenne (działki) | ULDK GUGiK – GetParcelById/ByIdOrNr/ByXY | cała Polska, geometria EGiB | na żywo | – |
| przestrzenne (użytkowanie) | KIEG GUGiK – użytki gruntowe i kontury klasyfikacyjne EGiB (GetFeatureInfo), fallback: mapa użytkowania IUNG-PIB | punkty w obrębie działki | na żywo (cache 30 dni) | – |
| przestrzenne (mapa) | Ortofotomapa GUGiK (WMTS), Esri Light Gray (podkład przeglądowy), KIEG WMS (działki), IUNG WMS (gleby) | cała Polska | na żywo w przeglądarce | – |
| przestrzenne (adresy) | OpenStreetMap Nominatim (zapasowo Photon) – tylko wpisany tekst adresu, ograniczenie do Polski | cała Polska | na żywo (cache 30 dni) | – |
| meteorologiczne | **IMGW-PIB archiwum dobowe** (synop, klimat, opad) | 2005-01-01 – 2026-10-31; 522 stacje opadowe, 206 temperatur., 59 synop. (ET0 FAO-56 PM) | **pobrane wcześniej** (`backend/scripts/fetch_imgw_archive.py`) | 2026-11-21 |
| meteorologiczne | IMGW-PIB API: synop (bieżące), hydro (wodowskazy), ostrzeżenia hydro i meteo | bieżące | na żywo (dla daty bieżącej) | – |
| meteorologiczne + wilgotność gleby | NASA POWER (MERRA-2): opad, T, RH, wiatr, promieniowanie, GWETROOT, GWETTOP | 2004 – dziś−2 dni, ~0,5° | na żywo (cache 6 h) | – |
| meteorologiczne (prognoza) | Open-Meteo forecast (+ do 92 dni wstecz) | 16 dni | na żywo (cache 3 h) | – |
| glebowe | IUNG-PIB – kategorie podatności gleb na suszę (WMS `Susza:katgl_landuse2024`) + użytkowanie terenu | ~5 m, cała Polska | na żywo (cache 180 dni) | – |
| glebowe | Progi KBW (Rozporządzenie MRiRW 11.04.2019, tabela SMSR IUNG-PIB) | 14 grup upraw × 4 kategorie × 14 okresów | pobrane wcześniej (`backend/data/kbw_thresholds.json`) | 2026-11-21 |
| glebowe | ISRIC SoilGrids 2.0 – piasek, ił, C org., 6 głębokości | Polska, 1 km (agregat) | pobrane wcześniej (`fetch_soilgrids_poland.py`); fallback 250 m na żywo | 2026-11-21 |
| satelitarne | Copernicus Sentinel-2 L2A (Earth Search STAC, AWS Open Data) – B04, B8A, B11, SCL | 20 m; bieżący sezon (120 dni) + ten sam okres w 8 latach | na żywo (odczyt okien COG) | – |
| satelitarne (radar) | Copernicus Sentinel-1 RTC γ0 VV + VH (Microsoft Planetary Computer, anonimowy token SAS) | 10 m; od X 2014; wszystkie przeloty z 60 dni + do 16 na orbitę z 3 lat (ok. 100 scen, 2–5 s) | na żywo (statystyki działki liczone po stronie serwera; zapas: odczyt okien COG) | – |
| ukształtowanie terenu | NMT GUGiK (LiDAR 1 m, WCS) → fallback Copernicus DEM GLO-30 | ~5 m / 30 m | na żywo (cache; wolne odpowiedzi NMT kończone w tle) | – |
| hydrologiczne | IMGW hydro (stan wody, stany ostrzegawcze), ostrzeżenia „susza hydrologiczna”, wody/lasy z mapy IUNG (1 km), sieć spływu z NMT | – | na żywo | – |
| trening AI | NASA POWER 2005–2025 dla 120 punktów rolniczych (filtr IUNG) | – | pobrane wcześniej (`ml/build_dataset.py`) | 2026-11-21 |

**Wynik i zalecenia aplikacja oblicza w momencie zapytania** – nic nie jest przygotowane z góry dla konkretnej
działki. Raport pokazuje udział dni z pomiarów IMGW i z modeli. Jak oceniamy aktualność, dokładność i niepewność
każdego źródła: [docs/metodyka.md](docs/metodyka.md#jakość-danych-aktualność-i-niepewność-wyniku).

## 6. Biblioteki, licencje i narzędzia AI

| Komponent | Licencja |
|---|---|
| FastAPI, Starlette, Pydantic | MIT |
| Uvicorn, httpx | BSD-3 |
| NumPy, SciPy, pandas | BSD-3 |
| rasterio (GDAL) | BSD-3 (GDAL: MIT/X) |
| pyproj (PROJ) | MIT |
| Shapely (GEOS) | BSD-3 (GEOS: LGPL-2.1, biblioteka dynamiczna) |
| ONNX Runtime, ONNX | MIT / Apache-2.0 |
| PyTorch (tylko trening) | BSD-3 |
| LightGBM (benchmark) | MIT |
| XGBoost, CatBoost (benchmark) | Apache-2.0 |
| Leaflet 1.9.4 | BSD-2 |
| qrcode-generator 1.4.4 (K. Arase) – kod QR generowany lokalnie | MIT |
| Chart.js 4.4.4 | MIT |
| Dane: IMGW-PIB | dane publiczne – wymagane podanie źródła „IMGW-PIB” i informacji o przetworzeniu |
| Dane: GUGiK (ULDK, KIEG, ortofotomapa, NMT) | dane udostępniane bezpłatnie (PZGiK, ustawa Prawo geodezyjne i kartograficzne) |
| Dane: IUNG-PIB (kategorie gleb, progi KBW) | serwis publiczny SMSR; progi – akt prawny |
| Dane: ISRIC SoilGrids 2.0 | CC BY 4.0 |
| Dane: Copernicus Sentinel-2, Copernicus DEM | licencja Copernicus (wolny dostęp, wymagane przypisanie) |
| Dane: Copernicus Sentinel-1 RTC (Microsoft Planetary Computer) | dane Copernicus (wolny dostęp); przetworzenie RTC i API statystyk – warunki Planetary Computer |
| Dane: NASA POWER | dane otwarte NASA (prośba o cytowanie) |
| Dane: Open-Meteo | CC BY 4.0; API bezpłatne do użytku niekomercyjnego (komercyjnie – płatny klucz, zmienna `OPENMETEO_API_KEY`) |
| Mapa: OpenStreetMap, wyszukiwarka adresów Nominatim / Photon | ODbL (© OpenStreetMap contributors); polityka użycia Nominatim (≤ 1 zapytanie/s, cache) |
| Mapa: Esri Light Gray Canvas (podkład przy dużym oddaleniu) | warunki Esri (z przypisaniem źródła) |

**Narzędzia sztucznej inteligencji:** (1) własny model prognozy wilgotności gleby – Temporal Fusion Transformer
([docs/model_ai.md](docs/model_ai.md)); (2) przy tworzeniu kodu i dokumentacji zespół korzystał z asystenta
programistycznego AI (Claude Code, Anthropic) – kod został przejrzany i przetestowany przez zespół. Aplikacja nie
wysyła danych do zewnętrznych modeli językowych.

## 7. Ograniczenia

Najważniejsze (pełna lista: [docs/metodyka.md](docs/metodyka.md#znane-ograniczenia-pełna-lista)):

- Bilans zakłada jednorodną glebę w obrębie działki i nie modeluje wód gruntowych ani drenowania.
- Kalendarz uprawy jest typowy dla Polski (skorygowany sumą temperatur); datę siewu przyjmuje tylko API (`planting_date`).
- Archiwum IMGW ma opóźnienie 1–5 miesięcy; ostatnie tygodnie uzupełniają NASA POWER i Open-Meteo.
- Sentinel-2 wymaga bezchmurnej sceny; radar Sentinel-1 widzi tylko wierzchnie ok. 5 cm gleby.
- Model AI uczony na reanalizie MERRA-2, nie na pomiarach z pola – dlatego tylko uzupełnia bilans fizyczny.
- Usługi GUGiK czasowo blokują adres IP przy wielu zapytaniach – aplikacja podaje wtedy komunikat o blokadzie.

## 8. Testy, skalowanie, bezpieczeństwo

**Testy:** `python -m pytest backend/tests -q` (27 testów: ET0 vs przykład FAO-56, bilans masy, progi KBW, gleba
Saxton–Rawls, klasy EGiB, jakość danych i niepewność, kalendarz działań, dawki zależne od uprawy). Porównanie z danymi
referencyjnymi (SMSR IUNG-PIB, mapa IUNG, Copernicus Browser, hydro.imgw.pl): [docs/metodyka.md](docs/metodyka.md#weryfikacja-wyników).

**Szybkość i skalowanie:** analiza „na zimno” 7–10 s, po wskazaniu działki (`POST /api/prepare`) 1–3 s, powtórzenie
natychmiast (cache 30 min). Pamięć podręczna SQLite dla danych publicznych, archiwum IMGW i SoilGrids lokalnie,
zapytania równoległe z budżetem czasu i zapasowymi źródłami. Na skalę kraju: Redis, kolejka zadań, PostGIS,
prekomputacja Sentinel-2 na kafle; koszt rzędu 1–2 tys. zł/mies. Gotowe REST API (OpenAPI) do wpięcia w systemy
ARiMR/ODR/KOWR.

**Bezpieczeństwo i prywatność:** brak kont i bazy danych użytkowników – serwer nie zapisuje raportów ani pomiarów,
strona nie zapisuje niczego w przeglądarce. Walidacja wejścia (Pydantic), limit zapytań per IP, nagłówki
bezpieczeństwa (CSP, X-Frame-Options, nosniff, Referrer-Policy), CORS domyślnie wyłączony, escaping HTML, kontener bez roota.

## 9. Rozwój

Powiadomienia „czas nawadniać”, czujniki IoT z douczaniem modelu (mechanizm gotowy w kodzie), model ONNX na telefonie
i tryb offline, rowy i cieki z MPHP/BDOT10k, wody gruntowe PIG-PIB, plan retencji dla całego gospodarstwa, eksport do
wniosków o dofinansowanie retencji. Plan zmian na podstawie aktualnych badań: [docs/przeglad_literatury.md](docs/przeglad_literatury.md).
