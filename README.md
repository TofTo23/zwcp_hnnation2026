# HydroPlon – asystent wody na Twojej działce

**Zespół:** _[nazwa zespołu]_ · **Zadanie:** KOWR – „Zatrzymaj wodę, chroń plony” (HackNation 2026)

HydroPlon to aplikacja webowa (PWA, gotowa do opakowania jako aplikacja mobilna), która dla **dowolnej działki
ewidencyjnej w Polsce** i **dowolnej daty z ostatnich 10 lat** w ok. 20 s:

1. **ocenia stan wilgotności** – bieżący (bilans wody w glebie dzień po dniu, KBW wg progów rozporządzenia MRiRW,
   SPI, wilgotność strefy korzeniowej z modelu, Sentinel-2 NDVI/NDMI interpretowane zależnie od uprawy i fazy) oraz
   **podatność historyczną** (symulacja 10 sezonów, lata suszy wg KBW, miesiące największego ryzyka),
2. na tej podstawie **rekomenduje działania retencyjne i agrotechniczne** – z mapą konkretnych miejsc na działce
   (zagłębienia do zatrzymania wody, linie spływu, punkty odpływu), wynikającą z numerycznego modelu terenu,
3. **planuje nawadnianie** – czy, kiedy i ile (dawka netto/brutto, m³/ha, plan na 14 dni), z prognozą AI
   wilgotności gleby i przedziałem niepewności, który **douczą pomiary rolnika**.

Każda rekomendacja ma sekcję **„Dlaczego (dane z Twojej działki)”** z liczbami, efekt i podstawę naukową/prawną.
Raport zawiera źródła, daty danych, ograniczenia i poziom niepewności; można go zapisać w systemie (link),
wydrukować / zapisać jako PDF lub pobrać jako JSON.

---

## 1. Problem i wartość dla rolnika

| Problem | Jak odpowiada HydroPlon |
|---|---|
| Dane o suszy są rozproszone (IMGW, IUNG, GUGiK, Copernicus) i wymagają wiedzy GIS | Jeden krok: numer działki lub kliknięcie na mapie → raport w języku rolnika |
| Ogólne komunikaty suszowe nie mówią, co zrobić na **mojej** działce | Rekomendacje wynikają z gleby (kat. IUNG), rzeźby terenu działki, uprawy i jej fazy |
| Niewiadomo, gdzie zatrzymać wodę | Mapa zagłębień (pojemność m³), linii spływu i punktów odpływu z NMT |
| Nawadnianie „na oko” | Dawka i termin z bilansu FAO-56 + prognozy 14 dni; ograniczenie dawki do RAW (bez strat na przesiąkanie) |
| Młode rośliny vs. pełnia sezonu | Zapotrzebowanie zależy od **uprawy i fazy** (Kc, głębokość korzeni rośnie w czasie, frakcja p, wrażliwość Ky); np. młode ziemniaki – mały zapas wody w płytkiej strefie korzeni → częstsze, mniejsze dawki |
| Brak zaufania do „czarnych skrzynek” | Każda liczba ma źródło; składowe indeksu i ich zgodność są pokazane; brak danych = komunikat, nie zgadywanie |

## 2. Uruchomienie

### Windows (zalecane dla jury)
Wymagany Python 3.11+ (testowano 3.12). W katalogu repozytorium:
```powershell
.\run.ps1
```
Skrypt tworzy `.venv`, instaluje zależności i uruchamia serwer: **http://127.0.0.1:8000** (Chrome, Edge, Firefox,
Safari, Opera – bez instalowania czegokolwiek po stronie użytkownika). Przetworzone dane (archiwum IMGW, SoilGrids,
progi KBW, model AI) są w repozytorium – pierwsze uruchomienie nie wymaga ich pobierania.

Ręcznie:
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

### Docker (Linux/serwer)
```bash
docker compose up --build    # http://localhost:8000
```

### Użycie (widok domyślny – maksymalnie prosty)
Domyślnie widać tylko **mapę, wybór uprawy i zalecenie podlewania na dziś** (czy podlać, ile mm, ile m³ na
działkę, kiedy następny raz). Wszystkie pozostałe informacje (ocena wody w glebie, susza KBW, historia 10 lat,
retencja na polu, mapa terenu, AI, źródła, raport do druku) są w zwijanym panelu **„Zaawansowane”**.

1. Wpisz identyfikator działki (np. `040708_2.0017.173/4`) lub „obręb numer” (np. `Zielonka 273/12`), albo
   przybliż mapę i kliknij działkę (granice działek z KIEG pojawiają się od powiększenia 15).
   Aplikacja działa dla **dowolnej działki ewidencyjnej w Polsce**. Od razu sprawdza użytek gruntu (użytki EGiB
   z KIEG GUGiK: R, Ł, Ps, S…; gdy powiat ich nie publikuje – mapa użytkowania IUNG-PIB) i jeśli działka nie
   jest rolna (zabudowa, las, droga, woda), pokazuje **ostrzeżenie** – analiza i tak jest wykonywana. Jednocześnie
   w tle pobierane są dane dla wybranej daty, więc wynik po wyborze uprawy jest po ~1–3 s.
2. Wybierz uprawę (14 grup zgodnych z systemem SMSR IUNG-PIB + ziemniak wczesny) → „Sprawdź, czy podlewać”.
3. Opcjonalnie w „Zaawansowanych ustawieniach”: data siewu/sadzenia oraz data analizy archiwalnej (ostatnie
   10 lat – wymagana do weryfikacji przez jury; domyślnie zawsze dzisiaj).

API (OpenAPI/Swagger): `http://127.0.0.1:8000/docs` – np. `POST /api/analyze {"parcel_id": "...", "crop": "ziemniak", "date": "2025-07-10"}`.

## 3. Funkcjonalności

- **Wskazanie działki**: wyszukiwanie po identyfikatorze lub obrębie i numerze (ULDK GUGiK), kliknięcie na
  ortofotomapie, „moja lokalizacja”; warstwy: ortofotomapa, granice działek (KIEG), kategorie gleb IUNG.
- **Krok 1 – ocena stanu wilgotności**
  - indeks sytuacji wodnej 0–100 = średnia ważona 5 niezależnych wskaźników (bilans FAO-56, KBW 60 dni,
    SPI-90, wilgotność strefy korzeniowej NASA POWER, anomalia NDMI Sentinel-2) + **pewność oceny** z rozrzutu
    wskaźników; wskaźnik niedostępny jest jawnie wyłączany (np. NDMI poza sezonem uprawy),
  - przyczyny niedoboru opisane liczbami (opad vs norma, ET0 vs norma, retencja gleby, faza uprawy, spływ,
    ostrzeżenia IMGW),
  - KBW dla okresów sześciodekadowych z **oficjalnymi progami suszy** dla uprawy i kategorii gleby,
  - Sentinel-2: NDVI vs **NDVI oczekiwane dla fazy uprawy**, NDMI interpretowane tylko dla zwartego łanu,
    anomalia względem tego samego okresu w latach ubiegłych, mapa zmienności NDMI w obrębie pola,
  - **podatność 10 sezonów**: deficyt ETc−ETa, dni stresu, szacowany spadek plonu (FAO-33), potrzeby nawadniania,
    lata suszy wg KBW, prawdopodobieństwo stresu w poszczególnych miesiącach, ranking upraw wg częstości suszy.
- **Krok 2 – retencja i agrotechnika** (tylko z wyników kroku 1): zatrzymanie wody w zagłębieniach (pojemność),
  spowolnienie spływu (punkt odpływu, kierunek spadku), sterowany odpływ z drenowania/rowów, ochrona gleb
  organicznych, zadrzewienia, materia organiczna (efekt ilościowy), mulcz/uprawa uproszczona, zalecenia
  specyficzne dla uprawy (np. odmiany ziemniaka tolerujące suszę, stres cieplny w okresie tuberyzacji).
- **Krok 3 – nawadnianie**: decyzja (nawadniaj teraz / jeszcze nie / poza sezonem), dawka netto/brutto, m³/ha i
  na działkę, plan 14 dni, sezonowe zapotrzebowanie (mediana, rok suchy P80) → wielkość źródła wody, informacja
  o pozwoleniu wodnoprawnym, opłacalność dla zbóż.
- **AI**: prognoza 14-dniowa wilgotności strefy korzeniowej (P10/P50/P90) + **douczanie na pomiarach rolnika**.
- **Raport**: zapis w systemie (trwały link `?report=…`), druk/PDF (styl wydruku A4), JSON; lista „Zapisane raporty”.
- **Mobilnie**: responsywny układ, PWA (manifest, service worker), duże przyciski.

## 4. Architektura

```
 Przeglądarka (PWA: HTML/JS, Leaflet, Chart.js)                       ┌──────────── źródła na żywo ────────────┐
   kreator → mapa → raport (druk/PDF/JSON)                           │ ULDK GUGiK (działka)                    │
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
   ├─ analysis/recommend     – rekomendacje z uzasadnieniem
   ├─ ml/forecaster (ONNX)   – prognoza AI + douczanie (ridge na osadzeniu)
   └─ reports.py (SQLite)    – zapis raportów i pomiarów rolnika (bez danych osobowych)
```

Struktura katalogów: `backend/app` (API, źródła, analizy, ML runtime), `backend/scripts` (przygotowanie danych),
`backend/data` (dane przetworzone, model), `frontend` (aplikacja web/PWA), `ml` (budowa zbioru, model, trening, Colab).

## 5. Dane: źródła, zakresy, tryb pobrania

| Kategoria | Źródło | Zakres / rozdzielczość | Tryb | Data pobrania |
|---|---|---|---|---|
| przestrzenne (działki) | ULDK GUGiK – GetParcelById/ByIdOrNr/ByXY | cała Polska, geometria EGiB | na żywo | – |
| przestrzenne (użytkowanie) | KIEG GUGiK – użytki gruntowe i kontury klasyfikacyjne EGiB (GetFeatureInfo), fallback: mapa użytkowania IUNG-PIB | punkty w obrębie działki | na żywo (cache 30 dni) | – |
| przestrzenne (mapa) | Geoportal ortofotomapa WMS, KIEG WMS (działki) | cała Polska | na żywo w przeglądarce | – |
| meteorologiczne | **IMGW-PIB archiwum dobowe** (synop, klimat, opad) | 2005-01-01 – 2026-10-31; 522 stacje opadowe, 206 temperatur., 59 synop. (ET0 FAO-56 PM) | **pobrane wcześniej** (`backend/scripts/fetch_imgw_archive.py`) | 2026-11-21 |
| meteorologiczne | IMGW-PIB API: synop (bieżące), hydro (wodowskazy), ostrzeżenia hydro i meteo | bieżące | na żywo (dla daty bieżącej) | – |
| meteorologiczne + wilgotność gleby | NASA POWER (MERRA-2): opad, T, RH, wiatr, promieniowanie, GWETROOT, GWETTOP | 2004 – dziś−2 dni, ~0,5° | na żywo (cache 6 h) | – |
| meteorologiczne (prognoza) | Open-Meteo forecast (+ do 92 dni wstecz) | 16 dni | na żywo (cache 3 h) | – |
| glebowe | IUNG-PIB – kategorie podatności gleb na suszę (WMS `Susza:katgl_landuse2024`) + użytkowanie terenu | ~5 m, cała Polska | na żywo (cache 180 dni) | – |
| glebowe | Progi KBW (Rozporządzenie MRiRW 11.04.2019, tabela SMSR IUNG-PIB) | 14 grup upraw × 4 kategorie × 14 okresów | pobrane wcześniej (`backend/data/kbw_thresholds.json`) | 2026-11-21 |
| glebowe | ISRIC SoilGrids 2.0 – piasek, ił, C org., 6 głębokości | Polska, 1 km (agregat) | pobrane wcześniej (`fetch_soilgrids_poland.py`); fallback 250 m na żywo | 2026-11-21 |
| satelitarne | Copernicus Sentinel-2 L2A (Earth Search STAC, AWS Open Data) – B04, B8A, B11, SCL | 20 m; bieżący sezon (120 dni) + ten sam okres w 8 latach | na żywo (odczyt okien COG) | – |
| ukształtowanie terenu | NMT GUGiK (LiDAR 1 m, WCS) → fallback Copernicus DEM GLO-30 | ~5 m / 30 m | na żywo (cache; wolne odpowiedzi NMT kończone w tle) | – |
| hydrologiczne | IMGW hydro (stan wody, stany ostrzegawcze), ostrzeżenia „susza hydrologiczna”, wody/lasy z mapy IUNG (1 km), sieć spływu z NMT | – | na żywo | – |
| trening AI | NASA POWER 2005–2025 dla 120 punktów rolniczych (filtr IUNG) | – | pobrane wcześniej (`ml/build_dataset.py`) | 2026-11-21 |

**Wynik i rekomendacje oblicza aplikacja w momencie zapytania** z powyższych danych (nic nie jest
przygotowane z góry dla konkretnej działki). Raport wskazuje udział dni z pomiarów IMGW vs. modeli dla opadu i ET0.

## 6. Metodyka (zgodność z aktualną wiedzą)

- **ET0**: FAO-56 Penman-Monteith (Allen i in. 1998), procedury dla brakujących danych (rozdz. 3); walidacja
  z przykładem 18 FAO-56 (3,88 vs 3,9 mm/d).
- **Bilans wodny**: FAO-56 rozdz. 8 (Dr, TAW, RAW, Ks, p skorygowane o ETc), dwa zbiorniki (strefa korzeni rośnie
  z fazą), spływ SCS-CN (USDA TR-55, korekta nachylenia Williams 1995, warunki wilgotnościowe AMC), model śniegu
  stopniodniowy. Fazy rozwoju wg FAO-56 skalowane **sumą temperatur** względem normy (rok ciepły = szybszy rozwój).
- **Zapotrzebowanie zależne od uprawy i fazy**: Kc (ini/mid/end), głębokość korzeni, p, Ky dla 15 upraw
  (`backend/app/analysis/crops.py`). Przykład – ziemniak: Kc 0,5 → 1,15 → 0,75; korzenie 0,2 → 0,6 m; p = 0,35;
  okres krytyczny: zawiązywanie i przyrost bulw. Młode rośliny zużywają mniej wody dziennie (niższe Kc), ale mają
  bardzo mały zapas w płytkiej strefie korzeni i wysoką wrażliwość w okresie tuberyzacji → częstsze, mniejsze
  dawki; w pełni sezonu dzienne zużycie jest największe (Kc 1,15).
- **Ziemniak – wnioski z Zinta i in. 2022 (Front. Plant Sci. 13:926214)**: płytki system korzeniowy; spadek
  fotosyntezy już przy −0,3…−0,5 MPa → niska frakcja p; tuberyzacja ograniczana przy nocach > 20 °C i
  zahamowana > 25 °C → alert stresu cieplnego z prognozy; odmiany o wydłużonych korzeniach tolerują suszę
  (Gwiazda, Tajfun vs Oberon, Cekin – Boguszewska-Mańkowska i in. 2020) → rekomendacja doboru odmian.
- **Gleba**: kategoria IUNG (mapa glebowo-rolnicza, WOD I < 127,5 mm … IV > 202,5 mm) + profil SoilGrids →
  pedotransfer Saxton & Rawls (2006); suma WOD 0–100 cm ograniczona do przedziału kategorii (średnia ważona dla
  działek niejednorodnych).
- **Susza**: KBW = P − ET0 dla okresów sześciodekadowych 21.III–30.IX i progów z rozporządzenia MRiRW
  (11.04.2019); SPI-30/90 (McKee 1993, WMO-No. 1090) z rozkładem gamma na 20 latach danych.
- **Satelita**: NDVI, NDMI (Gao 1996), maska chmur SCL; oczekiwane NDVI z krzywej Kc; Kc z NDVI
  (Allen & Pereira 2009) koryguje prognozę bilansu, gdy zdjęcie ma ≤12 dni.
- **Teren**: Priority-Flood (Barnes i in. 2014), D8, TWI (Beven & Kirkby 1979).
- **Plon**: FAO-33 (Doorenbos & Kassam 1979) – sezonowe Ky.
- **Materia organiczna**: Minasny & McBratney 2018 (+1 pkt % C org. ≈ +1,2 mm wody użytecznej / 10 cm).

## 7. Model AI (prognoza wilgotności gleby) i douczanie

**Architektura (propozycja ulepszająca DLinear / LSTM-attention):** hybryda
`DLinear` (dekompozycja trend/sezonowość historii wilgotności) **+** koder `LSTM` zmiennych z przeszłości **+**
dekoder z **uwagą czasową**, którego zapytaniami są **znane przyszłe zmienne** (prognoza opadu, ET0, temperatury
i fizyczna projekcja bilansu wodnego), warunkowanie cechami statycznymi (kategoria gleby, położenie), wyjście
**kwantylowe** P10/P50/P90 (strata pinball, monotoniczne kwantyle). Dlaczego hybryda:
DLinear nie potrafi użyć prognozy pogody (a wilgotność gleby jest wymuszana pogodą), czysty LSTM-attention słabo
wykorzystuje silną persystencję; cecha fizyczna (bilans FAO-56) czyni model *physics-guided*. Lżejsze alternatywy
rozważane: TiDE, TSMixer; cięższe (TFT, PatchTST) nie dają przewagi przy tej wielkości danych.

- Rozmiar: **40 623 parametry**, eksport ONNX (~200 kB) → wnioskowanie w ms na CPU, także na telefonie
  (ONNX Runtime Mobile) – gotowe pod aplikację mobilną.
- Dane: NASA POWER 2005–2025, 120 punktów rolniczych w Polsce; cel: GWETROOT (wilgotność strefy korzeniowej).
- Podział czasowy: trening 2005–2019, walidacja 2020–2022, test 2023–2025 (bez przecieku).
- Wyniki na zbiorze testowym 2023–2025 (model z repozytorium, 10 epok na GPU w Google Colab):
  MAE mediany **0,0065** vs **0,0159** dla prognozy „bez zmian” (persystencja) → **poprawa o 59%**;
  dzień 1: 0,0041 vs 0,0040 (na 1 dzień persystencja jest równie dobra), dzień 14: 0,0084 vs 0,0249 – przewaga
  rośnie z horyzontem; pokrycie przedziału P10–P90: 71% (nominalnie 80% – przedział nieco za wąski, co raport
  uczciwie podaje). Szczegóły: `backend/data/model/model_meta.json`.
- **Prognoza lokalna** powstaje przy ponownym uruchomieniu analizy po zebraniu co najmniej trzech
  użytecznych dni pomiarów wilgotności na działce. Od sześciu dni aplikacja porównuje ostatni pomiar,
  historyczną średnią i kalibrację liniową mediany sieci. Gdy przed pierwszym dniem oceny dostępnych
  jest co najmniej 30 dni treningowych, dołącza regresja na osadzeniu dekodera. Sieć ONNX pozostaje
  zamrożona. Wszystkie metody oceniane są na tych samych ostatnich 3–14 dniach pomiarowych, kolejno
  na podstawie wcześniejszych odczytów. Wygrywa najmniejszy jednodniowy RMSE w punktach procentowych.
  Zwycięska metoda wykorzystuje następnie wszystkie dostępne odczyty do prognozy. Porównanie używa
  historycznej pogody i ocenia horyzont jednodniowy. Plan dawek wody wyznacza bilans FAO-56.
- Trening: `python ml/build_dataset.py --n 120 && python ml/train.py --device auto` (CPU ~20 min, Colab T4 kilka
  minut) lub notatnik `ml/train_colab.ipynb`.

Model AI **uzupełnia** fizyczny bilans FAO-56 (zgodność kierunku zmian obu modeli jest raportowana jako miara
wiarygodności); decyzje o dawkach liczy model fizyczny – jest interpretowalny i działa dla każdej uprawy.

## 8. Biblioteki, komponenty, usługi i narzędzia AI (licencje)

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
| Leaflet 1.9.4 | BSD-2 |
| Chart.js 4.4.4 | MIT |
| Dane: IMGW-PIB | dane publiczne – wymagane podanie źródła „IMGW-PIB” i informacji o przetworzeniu |
| Dane: GUGiK (ULDK, KIEG, ortofotomapa, NMT) | dane udostępniane bezpłatnie (PZGiK, ustawa Prawo geodezyjne i kartograficzne) |
| Dane: IUNG-PIB (kategorie gleb, progi KBW) | serwis publiczny SMSR; progi – akt prawny |
| Dane: ISRIC SoilGrids 2.0 | CC BY 4.0 |
| Dane: Copernicus Sentinel-2, Copernicus DEM | licencja Copernicus (wolny dostęp, wymagane przypisanie) |
| Dane: NASA POWER | dane otwarte NASA (prośba o cytowanie) |
| Dane: Open-Meteo | CC BY 4.0; API bezpłatne do użytku niekomercyjnego (komercyjnie – płatny klucz, zmienna `OPENMETEO_API_KEY`) |
| Mapa: OpenStreetMap | ODbL (© OpenStreetMap contributors) |

**Narzędzia sztucznej inteligencji:** (1) własny model `HybridForecaster` (opis w pkt 7); (2) przy tworzeniu kodu
i dokumentacji zespół korzystał z asystenta programistycznego AI (Claude Code, Anthropic) – kod został
przejrzany i przetestowany przez zespół. Aplikacja nie wysyła danych do zewnętrznych modeli językowych.

## 9. Znane ograniczenia

- Bilans wodny zakłada jednorodną glebę w obrębie działki i nie modeluje podsiąku z płytkich wód gruntowych ani
  pracy drenowania (na glebach organicznych/hydrogenicznych niedobór może być przeszacowany).
- Kalendarz uprawy jest typowy dla Polski (skorygowany sumą temperatur); podanie daty siewu poprawia wynik.
- KBW liczony z ET0 FAO-56 PM; SMSR stosuje formułę Penmana – możliwe różnice rzędu kilku–kilkunastu mm.
- Archiwum IMGW jest publikowane z opóźnieniem 1–5 miesięcy – ostatnie tygodnie uzupełnia NASA POWER/Open-Meteo
  (udział źródeł jest w raporcie).
- SoilGrids lokalnie w 1 km (szczegół zapewnia mapa IUNG ~5 m); brak danych o głębokości wód gruntowych.
- NMT GUGiK bywa wolny – wtedy analiza terenu na Copernicus DEM 30 m (DSM), a dokładny model kończy się w tle
  i jest użyty przy kolejnej analizie tej działki.
- Sentinel-2 wymaga bezchmurnej sceny; porównania historyczne obejmują inne uprawy w płodozmianie.
- Dla dat historycznych nie ma archiwalnych prognoz pogody i ostrzeżeń – 14 dni po dacie liczone z obserwacji
  (analiza retrospektywna, oznaczona w raporcie).
- Model AI jest uczony na reanalizie (MERRA-2), nie na pomiarach in situ – dlatego pełni rolę uzupełniającą,
  a personalizacja wymaga pomiarów rolnika.
- Rowy melioracyjne i cieki nie są jeszcze pobierane z MPHP/BDOT10k (planowane); spływ i zagłębienia wynikają z NMT.

## 10. Weryfikacja wyników

- **Testy metod**: ET0 vs przykład FAO-56 (3,88 vs 3,9 mm/d); bilans – zamknięcie bilansu masy; KBW – progi
  i okresy 1:1 z tabeli SMSR.
- **Porównanie z danymi referencyjnymi**: KBW i ocena suszy vs komunikaty SMSR IUNG-PIB dla gminy; kategoria
  gleby vs mapa IUNG; NDVI/NDMI vs przeglądarka Copernicus Browser; stan wody vs hydro.imgw.pl.
- **Model AI**: metryki testowe 2023–2025 w `model_meta.json` i w raporcie (vs persystencja, pokrycie przedziału).
- **Użytkownik**: pomiary z czujnika w sekcji „Douczaj model” – raport pokazuje wyniki porównania modeli dla działki.
- Każdy raport zawiera czasy obliczeń, status każdego źródła i listę ograniczeń.

## 11. Skalowanie na całą Polskę

- **Limity źródeł**: cache SQLite (działki 30 dni, gleba 180 dni, sceny Sentinel-2 bez limitu, NASA POWER 6 h
  per komórka 0,25°, prognoza 3 h per komórka 0,01°); archiwum IMGW i SoilGrids lokalnie (zero zapytań);
  równoległe zapytania z budżetem czasu i fallbackami; wolne odpowiedzi NMT kończone w tle.
- **Produkcja**: Redis zamiast SQLite, kolejka zadań (Celery/RQ) dla analiz, nocna aktualizacja archiwum IMGW
  (cron `fetch_imgw_archive.py`), prekomputacja wskaźników Sentinel-2 na kafle (np. openEO/CDSE) zamiast odczytów
  per działka, PostGIS na wyniki i geometrie, CDN dla frontu, klucz komercyjny Open-Meteo lub własna instancja
  (open-source), ograniczenie zapytań per IP (już jest).
- **Szybkość** (pomiary dla nowych działek, bez cache): analiza „na zimno” **7–10 s** (dziś lub data archiwalna);
  gdy działka i data są wskazane wcześniej (`POST /api/prepare` – pobieranie w tle) – **~1–3 s** po wyborze
  uprawy; powtórzenie – natychmiast (cache raportów 30 min). Czasy poszczególnych źródeł są zapisywane w raporcie
  (`timings_s.sources_s`). Główne koszty: odczyt scen Sentinel-2 z AWS (USA) 3–8 s, oczekiwanie na NMT GUGiK
  (max 6 s, potem Copernicus DEM liczony równolegle, a NMT kończy się w tle), NASA POWER ~2 s; obliczenia < 1 s.
- **Koszty (szacunek)**: 1 VM 4 vCPU/8 GB (~150–250 zł/mies.) obsłuży kilka tysięcy analiz dziennie z cache;
  przy skali krajowej 2–4 instancje + Redis + PostGIS (~1–2 tys. zł/mies.); Open-Meteo komercyjnie od ~30 €/mies.;
  pozostałe źródła bezpłatne.
- **Integracje**: REST API (OpenAPI) – gotowe do wpięcia w systemy ARiMR/ODR/KOWR, eksport JSON; model ONNX
  przenośny na urządzenia mobilne.

## 12. Bezpieczeństwo i prywatność

- Brak kont i danych osobowych; zapisywane są wyłącznie: identyfikator działki, uprawa, data, wynik, opcjonalne
  pomiary (wartości liczbowe). Pomiary rolnika są powiązane z anonimowym, losowym kluczem urządzenia
  (128 bitów, przechowywany tylko w przeglądarce) – inny użytkownik nie może ich odczytać ani usunąć.
- Walidacja wejścia (Pydantic, zakresy współrzędnych, wzorce identyfikatorów), limit zapytań per IP, nagłówki
  bezpieczeństwa (CSP, X-Frame-Options, nosniff, Referrer-Policy), CORS domyślnie wyłączony, brak wykonywania
  danych zewnętrznych, escaping HTML w raporcie, ukrywanie szczegółów błędów serwera, kontener bez roota.

## 13. Rozwój

Aplikacja mobilna (PWA → Capacitor/React Native, model ONNX na urządzeniu, tryb offline dla terenu),
powiadomienia push „czas nawadniać”, integracja czujników IoT (douczanie automatyczne), rowy i cieki z MPHP/BDOT10k,
wody gruntowe PIG-PIB, Sentinel-1 (wilgotność gleby niezależna od chmur), plan retencji dla całego gospodarstwa
(wiele działek), eksport do wniosków o dofinansowanie retencji.

## Bibliografia
Allen R.G. i in. 1998, FAO-56 · Doorenbos J., Kassam A.H. 1979, FAO-33 · Steduto P. i in. 2012, FAO-66 ·
Saxton K.E., Rawls W.J. 2006, SSSAJ 70:1569 · USDA-NRCS TR-55 (1986) · Williams J.R. 1995 (SWAT/EPIC CN) ·
Barnes R. i in. 2014, Comput. Geosci. 62:117 · Beven K., Kirkby M. 1979 · McKee T.B. i in. 1993 · WMO-No. 1090
(2012) · Gao B.-C. 1996, RSE 58:257 · Allen R.G., Pereira L.S. 2009, Irrig. Sci. 28:17 · Minasny B., McBratney A.
2018, EJSS 69:39 · Zinta R. i in. 2022, Front. Plant Sci. 13:926214 · Boguszewska-Mańkowska D. i in. 2020,
Am. J. Potato Res. 97:54 · Zeng A. i in. 2023 (DLinear), AAAI · Rozporządzenie MRiRW z 11.04.2019 (progi KBW) ·
Ślusarczyk E. 1979 (WOD) · Poggio L. i in. 2021, SOIL 7:217 (SoilGrids 2.0).
# HydroPlon – asystent wody na Twojej działce

**Zespół:** _[nazwa zespołu]_ · **Zadanie:** KOWR – „Zatrzymaj wodę, chroń plony” (HackNation 2026)

HydroPlon to aplikacja webowa (PWA, gotowa do opakowania jako aplikacja mobilna), która dla **dowolnej działki
ewidencyjnej w Polsce** i **dowolnej daty z ostatnich 10 lat** w ok. 20 s:

1. **ocenia stan wilgotności** – bieżący (bilans wody w glebie dzień po dniu, KBW wg progów rozporządzenia MRiRW,
   SPI, wilgotność strefy korzeniowej z modelu, Sentinel-2 NDVI/NDMI interpretowane zależnie od uprawy i fazy) oraz
   **podatność historyczną** (symulacja 10 sezonów, lata suszy wg KBW, miesiące największego ryzyka),
2. na tej podstawie **rekomenduje działania retencyjne i agrotechniczne** – z mapą konkretnych miejsc na działce
   (zagłębienia do zatrzymania wody, linie spływu, punkty odpływu), wynikającą z numerycznego modelu terenu,
3. **planuje nawadnianie** – czy, kiedy i ile (dawka netto/brutto, m³/ha, plan na 14 dni), z prognozą AI
   wilgotności gleby i przedziałem niepewności, który **douczą pomiary rolnika**.

Każda rekomendacja ma sekcję **„Dlaczego (dane z Twojej działki)”** z liczbami, efekt i podstawę naukową/prawną.
Raport zawiera źródła, daty danych, ograniczenia i poziom niepewności; można go zapisać w systemie (link),
wydrukować / zapisać jako PDF lub pobrać jako JSON.

---

## 1. Problem i wartość dla rolnika

| Problem | Jak odpowiada HydroPlon |
|---|---|
| Dane o suszy są rozproszone (IMGW, IUNG, GUGiK, Copernicus) i wymagają wiedzy GIS | Jeden krok: numer działki lub kliknięcie na mapie → raport w języku rolnika |
| Ogólne komunikaty suszowe nie mówią, co zrobić na **mojej** działce | Rekomendacje wynikają z gleby (kat. IUNG), rzeźby terenu działki, uprawy i jej fazy |
| Niewiadomo, gdzie zatrzymać wodę | Mapa zagłębień (pojemność m³), linii spływu i punktów odpływu z NMT |
| Nawadnianie „na oko” | Dawka i termin z bilansu FAO-56 + prognozy 14 dni; ograniczenie dawki do RAW (bez strat na przesiąkanie) |
| Młode rośliny vs. pełnia sezonu | Zapotrzebowanie zależy od **uprawy i fazy** (Kc, głębokość korzeni rośnie w czasie, frakcja p, wrażliwość Ky); np. młode ziemniaki – mały zapas wody w płytkiej strefie korzeni → częstsze, mniejsze dawki |
| Brak zaufania do „czarnych skrzynek” | Każda liczba ma źródło; składowe indeksu i ich zgodność są pokazane; brak danych = komunikat, nie zgadywanie |

## 2. Uruchomienie

### Windows (zalecane dla jury)
Wymagany Python 3.11+ (testowano 3.12). W katalogu repozytorium:
```powershell
.\run.ps1
```
Skrypt tworzy `.venv`, instaluje zależności i uruchamia serwer: **http://127.0.0.1:8000** (Chrome, Edge, Firefox,
Safari, Opera – bez instalowania czegokolwiek po stronie użytkownika). Przetworzone dane (archiwum IMGW, SoilGrids,
progi KBW, model AI) są w repozytorium – pierwsze uruchomienie nie wymaga ich pobierania.

Ręcznie:
```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --port 8000
```

### Docker (Linux/serwer)
```bash
docker compose up --build    # http://localhost:8000
```

### Użycie (widok domyślny – maksymalnie prosty)
Domyślnie widać tylko **mapę, wybór uprawy i zalecenie podlewania na dziś** (czy podlać, ile mm, ile m³ na
działkę, kiedy następny raz). Wszystkie pozostałe informacje (ocena wody w glebie, susza KBW, historia 10 lat,
retencja na polu, mapa terenu, AI, źródła, raport do druku) są w zwijanym panelu **„Zaawansowane”**.

1. Wpisz identyfikator działki (np. `040708_2.0017.173/4`) lub „obręb numer” (np. `Zielonka 273/12`), albo
   przybliż mapę i kliknij działkę (granice działek z KIEG pojawiają się od powiększenia 15).
   Aplikacja działa dla **dowolnej działki ewidencyjnej w Polsce**. Od razu sprawdza użytek gruntu (użytki EGiB
   z KIEG GUGiK: R, Ł, Ps, S…; gdy powiat ich nie publikuje – mapa użytkowania IUNG-PIB) i jeśli działka nie
   jest rolna (zabudowa, las, droga, woda), pokazuje **ostrzeżenie** – analiza i tak jest wykonywana. Jednocześnie
   w tle pobierane są dane dla wybranej daty, więc wynik po wyborze uprawy jest po ~1–3 s.
2. Wybierz uprawę (14 grup zgodnych z systemem SMSR IUNG-PIB + ziemniak wczesny) → „Sprawdź, czy podlewać”.
3. Opcjonalnie w „Zaawansowanych ustawieniach”: data siewu/sadzenia oraz data analizy archiwalnej (ostatnie
   10 lat – wymagana do weryfikacji przez jury; domyślnie zawsze dzisiaj).

API (OpenAPI/Swagger): `http://127.0.0.1:8000/docs` – np. `POST /api/analyze {"parcel_id": "...", "crop": "ziemniak", "date": "2025-07-10"}`.

## 3. Funkcjonalności

- **Wskazanie działki**: wyszukiwanie po identyfikatorze lub obrębie i numerze (ULDK GUGiK), kliknięcie na
  ortofotomapie, „moja lokalizacja”; warstwy: ortofotomapa, granice działek (KIEG), kategorie gleb IUNG.
- **Krok 1 – ocena stanu wilgotności**
  - indeks sytuacji wodnej 0–100 = średnia ważona 5 niezależnych wskaźników (bilans FAO-56, KBW 60 dni,
    SPI-90, wilgotność strefy korzeniowej NASA POWER, anomalia NDMI Sentinel-2) + **pewność oceny** z rozrzutu
    wskaźników; wskaźnik niedostępny jest jawnie wyłączany (np. NDMI poza sezonem uprawy),
  - przyczyny niedoboru opisane liczbami (opad vs norma, ET0 vs norma, retencja gleby, faza uprawy, spływ,
    ostrzeżenia IMGW),
  - KBW dla okresów sześciodekadowych z **oficjalnymi progami suszy** dla uprawy i kategorii gleby,
  - Sentinel-2: NDVI vs **NDVI oczekiwane dla fazy uprawy**, NDMI interpretowane tylko dla zwartego łanu,
    anomalia względem tego samego okresu w latach ubiegłych, mapa zmienności NDMI w obrębie pola,
  - **podatność 10 sezonów**: deficyt ETc−ETa, dni stresu, szacowany spadek plonu (FAO-33), potrzeby nawadniania,
    lata suszy wg KBW, prawdopodobieństwo stresu w poszczególnych miesiącach, ranking upraw wg częstości suszy.
- **Krok 2 – retencja i agrotechnika** (tylko z wyników kroku 1): zatrzymanie wody w zagłębieniach (pojemność),
  spowolnienie spływu (punkt odpływu, kierunek spadku), sterowany odpływ z drenowania/rowów, ochrona gleb
  organicznych, zadrzewienia, materia organiczna (efekt ilościowy), mulcz/uprawa uproszczona, zalecenia
  specyficzne dla uprawy (np. odmiany ziemniaka tolerujące suszę, stres cieplny w okresie tuberyzacji).
- **Krok 3 – nawadnianie**: decyzja (nawadniaj teraz / jeszcze nie / poza sezonem), dawka netto/brutto, m³/ha i
  na działkę, plan 14 dni, sezonowe zapotrzebowanie (mediana, rok suchy P80) → wielkość źródła wody, informacja
  o pozwoleniu wodnoprawnym, opłacalność dla zbóż.
- **AI**: prognoza 14-dniowa wilgotności strefy korzeniowej (P10/P50/P90) + **douczanie na pomiarach rolnika**.
- **Raport**: zapis w systemie (trwały link `?report=…`), druk/PDF (styl wydruku A4), JSON; lista „Zapisane raporty”.
- **Mobilnie**: responsywny układ, PWA (manifest, service worker), duże przyciski.

## 4. Architektura

```
 Przeglądarka (PWA: HTML/JS, Leaflet, Chart.js)                       ┌──────────── źródła na żywo ────────────┐
   kreator → mapa → raport (druk/PDF/JSON)                           │ ULDK GUGiK (działka)                    │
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
   ├─ analysis/recommend     – rekomendacje z uzasadnieniem
   ├─ ml/forecaster (ONNX)   – prognoza AI + douczanie (ridge na osadzeniu)
   └─ reports.py (SQLite)    – zapis raportów i pomiarów rolnika (bez danych osobowych)
```

Struktura katalogów: `backend/app` (API, źródła, analizy, ML runtime), `backend/scripts` (przygotowanie danych),
`backend/data` (dane przetworzone, model), `frontend` (aplikacja web/PWA), `ml` (budowa zbioru, model, trening, Colab).

## 5. Dane: źródła, zakresy, tryb pobrania

| Kategoria | Źródło | Zakres / rozdzielczość | Tryb | Data pobrania |
|---|---|---|---|---|
| przestrzenne (działki) | ULDK GUGiK – GetParcelById/ByIdOrNr/ByXY | cała Polska, geometria EGiB | na żywo | – |
| przestrzenne (użytkowanie) | KIEG GUGiK – użytki gruntowe i kontury klasyfikacyjne EGiB (GetFeatureInfo), fallback: mapa użytkowania IUNG-PIB | punkty w obrębie działki | na żywo (cache 30 dni) | – |
| przestrzenne (mapa) | Geoportal ortofotomapa WMS, KIEG WMS (działki) | cała Polska | na żywo w przeglądarce | – |
| meteorologiczne | **IMGW-PIB archiwum dobowe** (synop, klimat, opad) | 2005-01-01 – 2026-10-31; 522 stacje opadowe, 206 temperatur., 59 synop. (ET0 FAO-56 PM) | **pobrane wcześniej** (`backend/scripts/fetch_imgw_archive.py`) | 2026-11-21 |
| meteorologiczne | IMGW-PIB API: synop (bieżące), hydro (wodowskazy), ostrzeżenia hydro i meteo | bieżące | na żywo (dla daty bieżącej) | – |
| meteorologiczne + wilgotność gleby | NASA POWER (MERRA-2): opad, T, RH, wiatr, promieniowanie, GWETROOT, GWETTOP | 2004 – dziś−2 dni, ~0,5° | na żywo (cache 6 h) | – |
| meteorologiczne (prognoza) | Open-Meteo forecast (+ do 92 dni wstecz) | 16 dni | na żywo (cache 3 h) | – |
| glebowe | IUNG-PIB – kategorie podatności gleb na suszę (WMS `Susza:katgl_landuse2024`) + użytkowanie terenu | ~5 m, cała Polska | na żywo (cache 180 dni) | – |
| glebowe | Progi KBW (Rozporządzenie MRiRW 11.04.2019, tabela SMSR IUNG-PIB) | 14 grup upraw × 4 kategorie × 14 okresów | pobrane wcześniej (`backend/data/kbw_thresholds.json`) | 2026-11-21 |
| glebowe | ISRIC SoilGrids 2.0 – piasek, ił, C org., 6 głębokości | Polska, 1 km (agregat) | pobrane wcześniej (`fetch_soilgrids_poland.py`); fallback 250 m na żywo | 2026-11-21 |
| satelitarne | Copernicus Sentinel-2 L2A (Earth Search STAC, AWS Open Data) – B04, B8A, B11, SCL | 20 m; bieżący sezon (120 dni) + ten sam okres w 8 latach | na żywo (odczyt okien COG) | – |
| ukształtowanie terenu | NMT GUGiK (LiDAR 1 m, WCS) → fallback Copernicus DEM GLO-30 | ~5 m / 30 m | na żywo (cache; wolne odpowiedzi NMT kończone w tle) | – |
| hydrologiczne | IMGW hydro (stan wody, stany ostrzegawcze), ostrzeżenia „susza hydrologiczna”, wody/lasy z mapy IUNG (1 km), sieć spływu z NMT | – | na żywo | – |
| trening AI | NASA POWER 2005–2025 dla 120 punktów rolniczych (filtr IUNG) | – | pobrane wcześniej (`ml/build_dataset.py`) | 2026-11-21 |

**Wynik i rekomendacje oblicza aplikacja w momencie zapytania** z powyższych danych (nic nie jest
przygotowane z góry dla konkretnej działki). Raport wskazuje udział dni z pomiarów IMGW vs. modeli dla opadu i ET0.

## 6. Metodyka (zgodność z aktualną wiedzą)

- **ET0**: FAO-56 Penman-Monteith (Allen i in. 1998), procedury dla brakujących danych (rozdz. 3); walidacja
  z przykładem 18 FAO-56 (3,88 vs 3,9 mm/d).
- **Bilans wodny**: FAO-56 rozdz. 8 (Dr, TAW, RAW, Ks, p skorygowane o ETc), dwa zbiorniki (strefa korzeni rośnie
  z fazą), spływ SCS-CN (USDA TR-55, korekta nachylenia Williams 1995, warunki wilgotnościowe AMC), model śniegu
  stopniodniowy. Fazy rozwoju wg FAO-56 skalowane **sumą temperatur** względem normy (rok ciepły = szybszy rozwój).
- **Zapotrzebowanie zależne od uprawy i fazy**: Kc (ini/mid/end), głębokość korzeni, p, Ky dla 15 upraw
  (`backend/app/analysis/crops.py`). Przykład – ziemniak: Kc 0,5 → 1,15 → 0,75; korzenie 0,2 → 0,6 m; p = 0,35;
  okres krytyczny: zawiązywanie i przyrost bulw. Młode rośliny zużywają mniej wody dziennie (niższe Kc), ale mają
  bardzo mały zapas w płytkiej strefie korzeni i wysoką wrażliwość w okresie tuberyzacji → częstsze, mniejsze
  dawki; w pełni sezonu dzienne zużycie jest największe (Kc 1,15).
- **Ziemniak – wnioski z Zinta i in. 2022 (Front. Plant Sci. 13:926214)**: płytki system korzeniowy; spadek
  fotosyntezy już przy −0,3…−0,5 MPa → niska frakcja p; tuberyzacja ograniczana przy nocach > 20 °C i
  zahamowana > 25 °C → alert stresu cieplnego z prognozy; odmiany o wydłużonych korzeniach tolerują suszę
  (Gwiazda, Tajfun vs Oberon, Cekin – Boguszewska-Mańkowska i in. 2020) → rekomendacja doboru odmian.
- **Gleba**: kategoria IUNG (mapa glebowo-rolnicza, WOD I < 127,5 mm … IV > 202,5 mm) + profil SoilGrids →
  pedotransfer Saxton & Rawls (2006); suma WOD 0–100 cm ograniczona do przedziału kategorii (średnia ważona dla
  działek niejednorodnych).
- **Susza**: KBW = P − ET0 dla okresów sześciodekadowych 21.III–30.IX i progów z rozporządzenia MRiRW
  (11.04.2019); SPI-30/90 (McKee 1993, WMO-No. 1090) z rozkładem gamma na 20 latach danych.
- **Satelita**: NDVI, NDMI (Gao 1996), maska chmur SCL; oczekiwane NDVI z krzywej Kc; Kc z NDVI
  (Allen & Pereira 2009) koryguje prognozę bilansu, gdy zdjęcie ma ≤12 dni.
- **Teren**: Priority-Flood (Barnes i in. 2014), D8, TWI (Beven & Kirkby 1979).
- **Plon**: FAO-33 (Doorenbos & Kassam 1979) – sezonowe Ky.
- **Materia organiczna**: Minasny & McBratney 2018 (+1 pkt % C org. ≈ +1,2 mm wody użytecznej / 10 cm).

## 7. Model AI (prognoza wilgotności gleby) i douczanie

**Architektura (propozycja ulepszająca DLinear / LSTM-attention):** hybryda
`DLinear` (dekompozycja trend/sezonowość historii wilgotności) **+** koder `LSTM` zmiennych z przeszłości **+**
dekoder z **uwagą czasową**, którego zapytaniami są **znane przyszłe zmienne** (prognoza opadu, ET0, temperatury
i fizyczna projekcja bilansu wodnego), warunkowanie cechami statycznymi (kategoria gleby, położenie), wyjście
**kwantylowe** P10/P50/P90 (strata pinball, monotoniczne kwantyle). Dlaczego hybryda:
DLinear nie potrafi użyć prognozy pogody (a wilgotność gleby jest wymuszana pogodą), czysty LSTM-attention słabo
wykorzystuje silną persystencję; cecha fizyczna (bilans FAO-56) czyni model *physics-guided*. Porównanie z
gradient boostingiem, hybrydą „bilans wodny + GBM” i Temporal Fusion Transformerem na tych samych danych –
podrozdział [7a](#7a-porównanie-podejść-predykcyjnych-benchmark).

- Rozmiar: **40 623 parametry**, eksport ONNX (~200 kB) → wnioskowanie w ms na CPU, także na telefonie
  (ONNX Runtime Mobile) – gotowe pod aplikację mobilną.
- Dane: NASA POWER 2005–2025, 120 punktów rolniczych w Polsce; cel: GWETROOT (wilgotność strefy korzeniowej).
- Podział czasowy: trening 2005–2019, walidacja 2020–2022, test 2023–2025 (bez przecieku).
- Wyniki na zbiorze testowym 2023–2025 (model z repozytorium, 10 epok na GPU w Google Colab):
  MAE mediany **0,0065** vs **0,0159** dla prognozy „bez zmian” (persystencja) → **poprawa o 59%**;
  dzień 1: 0,0041 vs 0,0040 (na 1 dzień persystencja jest równie dobra), dzień 14: 0,0084 vs 0,0249 – przewaga
  rośnie z horyzontem; pokrycie przedziału P10–P90: 71% (nominalnie 80% – przedział nieco za wąski, co raport
  uczciwie podaje). Szczegóły: `backend/data/model/model_meta.json`.
- **Douczanie na danych rolnika** (w aplikacji, sekcja „Douczaj model”): sieć zamrożona, dopasowanie warstwy
  wyjściowej w formie zamkniętej (regresja grzbietowa): < 30 pomiarów → kalibracja liniowa `a + b·prognoza`;
  ≥ 30 pomiarów → regresja na 32-wymiarowym osadzeniu dekodera. Raport pokazuje błąd LOO, więc widać, czy
  personalizacja pomaga. Pełne douczanie sieci: `ml/train.py` startując z `hydroplon_forecaster.pt`.
- Trening: `python ml/build_dataset.py --n 120 && python ml/train.py --device auto` (CPU ~20 min, Colab T4 kilka
  minut) lub notatnik `ml/train_colab.ipynb`.

Model AI **uzupełnia** fizyczny bilans FAO-56 (zgodność kierunku zmian obu modeli jest raportowana jako miara
wiarygodności); decyzje o dawkach liczy model fizyczny – jest interpretowalny i działa dla każdej uprawy.

### 7a. Porównanie podejść predykcyjnych (benchmark)

Wszystkie podejścia liczone na **identycznych** danych, podziale, wejściach i horyzoncie: 120 punktów rolniczych,
prognoza GWETROOT na 1–14 dni, trening 2005–2019, walidacja 2020–2022 (wczesne zatrzymanie, kalibracja
przedziałów), test 2023–2025 = **129 840 prognoz × 14 dni** (każdy dzień wydania, każdy punkt).
Kod: [`ml/benchmark.py`](ml/benchmark.py), TFT: [`ml/tft.py`](ml/tft.py), wyniki:
[`ml/results/benchmark_quick.md`](ml/results/benchmark_quick.md) (+ `.json` z RMSE wg horyzontu i lokalizacji).

| Podejście | Co dokładnie |
|---|---|
| Hybryda: bilans wodny + LightGBM / CatBoost | prognoza bilansu wodnego FAO-56 startującego z bieżącego stanu wilgotności (asymilacja), kalibracja liniowa na punkt; GBM uczy się **reszty** bilansu (cechy: meteo, opóźnienia, klimatologia, stan i projekcja bilansu); kwantyle 0,1/0,5/0,9 |
| Samodzielny GBM (LightGBM / XGBoost / CatBoost) | te same cechy meteo/opóźnień/klimatologii **bez fizyki**; cel: zmiana wilgotności względem dnia wydania; kwantyle 0,1/0,5/0,9 (XGBoost i CatBoost: jeden model wielokwantylowy) |
| Temporal Fusion Transformer | pełna architektura Lim i in. (2021): sieci selekcji zmiennych, enkoder statyczny, LSTM enkoder-dekoder, interpretowalna atencja wielogłowicowa, wyjście kwantylowe; wejścia jak model produkcyjny |
| DLinear + LSTM + atencja | obecny model aplikacji (wagi produkcyjne) i ten sam model trenowany w benchmarku |
| Bazowe | persystencja („bez zmian”) i sam bilans wodny FAO-56 |

**Metryki** (skala GWETROOT 0–1, wszystkie horyzonty łącznie): RMSE; MAPE z mianownikiem `max(|y|, 0,01)`
(zabezpieczenie przed dzieleniem przez zero); MASE (skala: błąd prognozy naiwnej 1-dniowej w okresie uczącym,
osobno dla punktu); NSE i KGE (Gupta i in. 2009) liczone per punkt, podana mediana; Pinball (średnia z kwantyli
0,1/0,5/0,9); PICP i MPIW przedziału 80 % – surowe i po kalibracji konforemnej CQR na walidacji (Romano i in. 2019,
ta sama procedura dla każdego modelu); Recall i F1 klasy **„wysokie ryzyko suszy”** = wilgotność poniżej
20. percentyla wieloletniego (2005–2019) dla danego dnia roku ±15 dni w tym punkcie (≈ USDM D1+; 16,7 % przypadków
w teście), decyzja z mediany prognozy; czas treningu i inferencji jednej prognozy działki na CPU.

Wyniki – profil `quick` (CPU, 8 rdzeni; GBM na co 6. oknie × 3 losowe horyzonty, sieci 4 epoki na co 6. oknie):

| Model | RMSE | MAPE [%] | MASE | NSE | KGE | Pinball | PICP (80 %) | MPIW | PICP po CQR | MPIW po CQR | Recall susza | F1 susza | Skill RMSE vs pers. | Trening [s] | Inferencja [ms/działkę] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Hybryda: bilans wodny + LightGBM** | **0,0080** | **1,21** | **1,47** | **0,995** | **0,993** | **0,00183** | 0,697 | 0,0144 | 0,805 | 0,0179 | 0,978 | 0,904 | **65,7 %** | 52 | 3,5 |
| Hybryda: bilans wodny + CatBoost | 0,0081 | 1,22 | 1,49 | 0,994 | 0,992 | 0,00186 | 0,678 | 0,0137 | **0,799** | 0,0178 | 0,978 | 0,904 | 65,3 % | 141 | 4,6 |
| CatBoost (samodzielny) | 0,0081 | 1,23 | 1,49 | 0,994 | 0,993 | 0,00187 | 0,687 | 0,0141 | 0,796 | 0,0178 | 0,978 | 0,907 | 65,2 % | 116 | 2,8 |
| LightGBM (samodzielny) | 0,0082 | 1,24 | 1,51 | 0,995 | 0,992 | 0,00185 | 0,707 | 0,0149 | 0,802 | 0,0180 | 0,976 | 0,904 | 64,6 % | 35 | 1,6 |
| XGBoost (samodzielny) | 0,0084 | 1,26 | 1,53 | 0,994 | 0,992 | 0,00188 | 0,676 | **0,0135** | 0,803 | **0,0177** | 0,977 | 0,901 | 64,1 % | 111 | 5,2 |
| Temporal Fusion Transformer | 0,0088 | 1,33 | 1,63 | 0,993 | 0,990 | 0,00207 | 0,727 | 0,0161 | 0,794 | 0,0192 | **0,979** | 0,898 | 62,2 % | 1447 | 21,6 |
| DLinear + LSTM + atencja (wagi produkcyjne) | 0,0092 | 1,37 | 1,71 | 0,991 | 0,986 | 0,00208 | 0,713 | 0,0174 | 0,810 | 0,0210 | 0,973 | **0,925** | 60,4 % | GPU T4¹ | 5,9 |
| DLinear + LSTM + atencja (trening w profilu quick) | 0,0142 | 2,16 | 2,72 | 0,983 | 0,980 | 0,00354 | 0,599 | 0,0213 | 0,806 | 0,0334 | 0,964 | 0,844 | 39,0 % | 235 | 4,3 |
| Bilans wodny FAO-56 (sam) | 0,0215 | 3,19 | 3,81 | 0,951 | 0,971 | 0,00482 | 0,829 | 0,0479 | 0,829 | 0,0479 | 0,817 | 0,801 | 7,6 % | 1 | 0,7 |
| Persystencja | 0,0233 | 3,53 | 4,21 | 0,942 | 0,971 | 0,00523 | 0,836 | 0,0536 | 0,836 | 0,0536 | 0,783 | 0,779 | 0 % | 0 | 0,0 |

¹ trening poza benchmarkiem (`ml/train.py`, 10 epok na pełnych danych, Colab T4).

RMSE wg horyzontu (dzień 1 / 7 / 14): hybryda + LightGBM 0,0049 / 0,0078 / **0,0102**; LightGBM 0,0050 / 0,0079 /
0,0108; CatBoost 0,0052 / 0,0078 / 0,0105; TFT 0,0051 / 0,0084 / 0,0117; model produkcyjny 0,0053 / 0,0090 / 0,0119;
persystencja 0,0076 / 0,0223 / 0,0328. **Test znaków po 120 punktach**: hybryda + LightGBM ma niższe RMSE niż
samodzielny LightGBM w 95/120 punktów (p = 8·10⁻¹¹), niż hybryda + CatBoost w 80/120 (p = 3·10⁻⁴), niż model
produkcyjny w 95/120 (p = 8·10⁻¹¹).

**Wybór: hybryda „bilans wodny FAO-56 + LightGBM”.** Uzasadnienie:
1. **Dokładność** – najlepsza w RMSE, MAPE, MASE, NSE, KGE i Pinball; poprawa RMSE o 66 % względem persystencji;
   przewaga jest mała, ale systematyczna (test znaków po punktach: p < 0,001 względem każdego GBM i modelu
   produkcyjnego).
2. **Fizyka tam, gdzie ma znaczenie** – baza z bilansu wodnego daje największy zysk na dalszych horyzontach (dzień 14:
   0,0102 vs 0,0108 bez fizyki), a model uczy się tylko poprawki do bilansu. Poza zakresem danych uczących
   (rekordowa susza, ulewa) prognoza zachowuje się jak bilans wodny. Czyste drzewa decyzyjne nie ekstrapolują,
   tylko „przycinają” prognozę do znanych wartości.
3. **Lekkość i douczanie** – trening 35–52 s na zwykłym CPU, bez GPU; douczanie na pomiarach gospodarstwa to
   dobudowanie kilkudziesięciu drzew na resztach (`init_model`) albo kalibracja liniowa – w sekundach, na serwerze;
   inferencja 2–4 ms na działkę (wymóg < 30 s z dużym zapasem).
4. **Niepewność** – po kalibracji CQR przedział 80 % ma pokrycie 0,805 (nominalnie 0,80) przy szerokości 0,018,
   węższej niż TFT (0,019) i model produkcyjny (0,021).
5. **Alternatywy** – hybryda z CatBoost ma praktycznie tę samą dokładność przy 2,7× dłuższym treningu; samodzielne
   GBM są nieco gorsze i bez interpretacji fizycznej; **TFT** jest gorszy, ma 28× dłuższy trening, 6× wolniejszą
   inferencję i 188 tys. parametrów, a do pełnego treningu potrzebuje GPU – przy 120 szeregach jego pojemność nie
   daje przewagi. Obecna sieć DLinear + LSTM + atencja ma **najwyższe F1 dla suszy (0,925; precyzja 0,88 vs 0,84)**,
   dlatego pozostaje jako drugi, niezależny model (zgodność prognoz jako miara wiarygodności).

Jak czytać metryki: MASE > 1 jest oczekiwane, bo skalą jest błąd prognozy naiwnej na **1 dzień**, a horyzont
sięga 14 dni (persystencja: 4,21). NSE i KGE są wysokie dla wszystkich modeli, bo wilgotność gleby ma silną
sezonowość i bezwładność, więc słabo różnicują modele – lepiej różnicuje RMSE/skill. Recall ≈ 0,97 wynika z tego,
że susza glebowa trwa tygodniami, a stan bieżący jest znany; modele różnią się głównie precyzją. W teście przyszła
pogoda = obserwowana (idealna prognoza) dla wszystkich modeli; w działaniu błąd prognozy Open-Meteo zwiększa
niepewność jednakowo. Cel to reanaliza MERRA-2, nie pomiar in situ.

**Profil pełny na GPU (Google Colab Pro)** – [`ml/benchmark_colab.ipynb`](ml/benchmark_colab.ipynb): GBM na
co 2. oknie × 4 horyzonty (1,3 mln wierszy), sieci do 25 epok na wszystkich oknach, TFT z d = 64; wyniki trafiają do
`ml/results/benchmark_full.md` i potwierdzają (lub korygują) wybór z profilu skróconego. Na własnej karcie
NVIDIA (np. 16 GB VRAM, Windows): `powershell -ExecutionPolicy Bypass -File ml
un_benchmark_gpu.ps1 -Push`. Lokalnie na CPU:
`python ml/benchmark.py --profile quick` (ok. 40 min na 8 rdzeniach, z czego TFT 24 min).
W aplikacji nadal działa model DLinear + LSTM + atencja (ONNX); wdrożenie hybrydy w backendzie to następny krok.

## 8. Biblioteki, komponenty, usługi i narzędzia AI (licencje)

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
| Chart.js 4.4.4 | MIT |
| Dane: IMGW-PIB | dane publiczne – wymagane podanie źródła „IMGW-PIB” i informacji o przetworzeniu |
| Dane: GUGiK (ULDK, KIEG, ortofotomapa, NMT) | dane udostępniane bezpłatnie (PZGiK, ustawa Prawo geodezyjne i kartograficzne) |
| Dane: IUNG-PIB (kategorie gleb, progi KBW) | serwis publiczny SMSR; progi – akt prawny |
| Dane: ISRIC SoilGrids 2.0 | CC BY 4.0 |
| Dane: Copernicus Sentinel-2, Copernicus DEM | licencja Copernicus (wolny dostęp, wymagane przypisanie) |
| Dane: NASA POWER | dane otwarte NASA (prośba o cytowanie) |
| Dane: Open-Meteo | CC BY 4.0; API bezpłatne do użytku niekomercyjnego (komercyjnie – płatny klucz, zmienna `OPENMETEO_API_KEY`) |
| Mapa: OpenStreetMap | ODbL (© OpenStreetMap contributors) |

**Narzędzia sztucznej inteligencji:** (1) własny model `HybridForecaster` (opis w pkt 7); (2) przy tworzeniu kodu
i dokumentacji zespół korzystał z asystenta programistycznego AI (Claude Code, Anthropic) – kod został
przejrzany i przetestowany przez zespół. Aplikacja nie wysyła danych do zewnętrznych modeli językowych.

## 9. Znane ograniczenia

- Bilans wodny zakłada jednorodną glebę w obrębie działki i nie modeluje podsiąku z płytkich wód gruntowych ani
  pracy drenowania (na glebach organicznych/hydrogenicznych niedobór może być przeszacowany).
- Kalendarz uprawy jest typowy dla Polski (skorygowany sumą temperatur); podanie daty siewu poprawia wynik.
- KBW liczony z ET0 FAO-56 PM; SMSR stosuje formułę Penmana – możliwe różnice rzędu kilku–kilkunastu mm.
- Archiwum IMGW jest publikowane z opóźnieniem 1–5 miesięcy – ostatnie tygodnie uzupełnia NASA POWER/Open-Meteo
  (udział źródeł jest w raporcie).
- SoilGrids lokalnie w 1 km (szczegół zapewnia mapa IUNG ~5 m); brak danych o głębokości wód gruntowych.
- NMT GUGiK bywa wolny – wtedy analiza terenu na Copernicus DEM 30 m (DSM), a dokładny model kończy się w tle
  i jest użyty przy kolejnej analizie tej działki.
- Sentinel-2 wymaga bezchmurnej sceny; porównania historyczne obejmują inne uprawy w płodozmianie.
- Dla dat historycznych nie ma archiwalnych prognoz pogody i ostrzeżeń – 14 dni po dacie liczone z obserwacji
  (analiza retrospektywna, oznaczona w raporcie).
- Model AI jest uczony na reanalizie (MERRA-2), nie na pomiarach in situ – dlatego pełni rolę uzupełniającą,
  a personalizacja wymaga pomiarów rolnika.
- Rowy melioracyjne i cieki nie są jeszcze pobierane z MPHP/BDOT10k (planowane); spływ i zagłębienia wynikają z NMT.

## 10. Weryfikacja wyników

- **Testy metod**: ET0 vs przykład FAO-56 (3,88 vs 3,9 mm/d); bilans – zamknięcie bilansu masy; KBW – progi
  i okresy 1:1 z tabeli SMSR.
- **Porównanie z danymi referencyjnymi**: KBW i ocena suszy vs komunikaty SMSR IUNG-PIB dla gminy; kategoria
  gleby vs mapa IUNG; NDVI/NDMI vs przeglądarka Copernicus Browser; stan wody vs hydro.imgw.pl.
- **Model AI**: metryki testowe 2023–2025 w `model_meta.json` i w raporcie (vs persystencja, pokrycie przedziału);
  porównanie 9 podejść na identycznym teście – pkt 7a, `ml/results/benchmark_*.md`.
- **Użytkownik**: pomiary z czujnika w sekcji „Douczaj model” – raport pokazuje błąd LOO prognozy.
- Każdy raport zawiera czasy obliczeń, status każdego źródła i listę ograniczeń.

## 11. Skalowanie na całą Polskę

- **Limity źródeł**: cache SQLite (działki 30 dni, gleba 180 dni, sceny Sentinel-2 bez limitu, NASA POWER 6 h
  per komórka 0,25°, prognoza 3 h per komórka 0,01°); archiwum IMGW i SoilGrids lokalnie (zero zapytań);
  równoległe zapytania z budżetem czasu i fallbackami; wolne odpowiedzi NMT kończone w tle.
- **Produkcja**: Redis zamiast SQLite, kolejka zadań (Celery/RQ) dla analiz, nocna aktualizacja archiwum IMGW
  (cron `fetch_imgw_archive.py`), prekomputacja wskaźników Sentinel-2 na kafle (np. openEO/CDSE) zamiast odczytów
  per działka, PostGIS na wyniki i geometrie, CDN dla frontu, klucz komercyjny Open-Meteo lub własna instancja
  (open-source), ograniczenie zapytań per IP (już jest).
- **Szybkość** (pomiary dla nowych działek, bez cache): analiza „na zimno” **7–10 s** (dziś lub data archiwalna);
  gdy działka i data są wskazane wcześniej (`POST /api/prepare` – pobieranie w tle) – **~1–3 s** po wyborze
  uprawy; powtórzenie – natychmiast (cache raportów 30 min). Czasy poszczególnych źródeł są zapisywane w raporcie
  (`timings_s.sources_s`). Główne koszty: odczyt scen Sentinel-2 z AWS (USA) 3–8 s, oczekiwanie na NMT GUGiK
  (max 6 s, potem Copernicus DEM liczony równolegle, a NMT kończy się w tle), NASA POWER ~2 s; obliczenia < 1 s.
- **Koszty (szacunek)**: 1 VM 4 vCPU/8 GB (~150–250 zł/mies.) obsłuży kilka tysięcy analiz dziennie z cache;
  przy skali krajowej 2–4 instancje + Redis + PostGIS (~1–2 tys. zł/mies.); Open-Meteo komercyjnie od ~30 €/mies.;
  pozostałe źródła bezpłatne.
- **Integracje**: REST API (OpenAPI) – gotowe do wpięcia w systemy ARiMR/ODR/KOWR, eksport JSON; model ONNX
  przenośny na urządzenia mobilne.

## 12. Bezpieczeństwo i prywatność

- Brak kont i danych osobowych; zapisywane są wyłącznie: identyfikator działki, uprawa, data, wynik, opcjonalne
  pomiary (wartości liczbowe). Pomiary rolnika są powiązane z anonimowym, losowym kluczem urządzenia
  (128 bitów, przechowywany tylko w przeglądarce) – inny użytkownik nie może ich odczytać ani usunąć.
- Walidacja wejścia (Pydantic, zakresy współrzędnych, wzorce identyfikatorów), limit zapytań per IP, nagłówki
  bezpieczeństwa (CSP, X-Frame-Options, nosniff, Referrer-Policy), CORS domyślnie wyłączony, brak wykonywania
  danych zewnętrznych, escaping HTML w raporcie, ukrywanie szczegółów błędów serwera, kontener bez roota.

## 13. Rozwój

Aplikacja mobilna (PWA → Capacitor/React Native, model ONNX na urządzeniu, tryb offline dla terenu),
powiadomienia push „czas nawadniać”, integracja czujników IoT (douczanie automatyczne), rowy i cieki z MPHP/BDOT10k,
wody gruntowe PIG-PIB, Sentinel-1 (wilgotność gleby niezależna od chmur), plan retencji dla całego gospodarstwa
(wiele działek), eksport do wniosków o dofinansowanie retencji.

## Bibliografia
Allen R.G. i in. 1998, FAO-56 · Doorenbos J., Kassam A.H. 1979, FAO-33 · Steduto P. i in. 2012, FAO-66 ·
Saxton K.E., Rawls W.J. 2006, SSSAJ 70:1569 · USDA-NRCS TR-55 (1986) · Williams J.R. 1995 (SWAT/EPIC CN) ·
Barnes R. i in. 2014, Comput. Geosci. 62:117 · Beven K., Kirkby M. 1979 · McKee T.B. i in. 1993 · WMO-No. 1090
(2012) · Gao B.-C. 1996, RSE 58:257 · Allen R.G., Pereira L.S. 2009, Irrig. Sci. 28:17 · Minasny B., McBratney A.
2018, EJSS 69:39 · Zinta R. i in. 2022, Front. Plant Sci. 13:926214 · Boguszewska-Mańkowska D. i in. 2020,
Am. J. Potato Res. 97:54 · Zeng A. i in. 2023 (DLinear), AAAI · Rozporządzenie MRiRW z 11.04.2019 (progi KBW) ·
Ślusarczyk E. 1979 (WOD) · Poggio L. i in. 2021, SOIL 7:217 (SoilGrids 2.0) · Lim B. i in. 2021, Int. J.
Forecast. 37:1748 (TFT) · Ke G. i in. 2017, NeurIPS (LightGBM) · Chen T., Guestrin C. 2016, KDD (XGBoost) ·
Prokhorenkova L. i in. 2018, NeurIPS (CatBoost) · Romano Y. i in. 2019, NeurIPS (CQR) · Gupta H.V. i in. 2009,
J. Hydrol. 377:80 (KGE) · Nash J.E., Sutcliffe J.V. 1970, J. Hydrol. 10:282 (NSE) · Hyndman R.J., Koehler A.B.
2006, Int. J. Forecast. 22:679 (MASE) · Svoboda M. i in. 2002, BAMS 83:1181 (USDM).
