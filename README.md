# HydroPlon – asystent wody na Twojej działce

**Zespół:** _[nazwa zespołu]_ · **Zadanie:** KOWR – „Zatrzymaj wodę, chroń plony” (HackNation 2026)

HydroPlon to aplikacja webowa (PWA, gotowa do opakowania jako aplikacja mobilna), która dla **dowolnej działki
ewidencyjnej w Polsce** i **dowolnej daty z ostatnich 10 lat** w ok. 7–10 s (pierwsza analiza działki; kolejne 1–3 s):

1. **ocenia stan wilgotności** – bieżący (bilans wody w glebie dzień po dniu, KBW wg progów rozporządzenia MRiRW,
   SPI, wilgotność strefy korzeniowej z modelu, Sentinel-2 NDVI/NDMI interpretowane zależnie od uprawy i fazy) oraz
   **podatność historyczną** (symulacja 10 sezonów, lata suszy wg KBW, miesiące największego ryzyka),
2. na tej podstawie **rekomenduje działania retencyjne i agrotechniczne** – z mapą konkretnych miejsc na działce
   (zagłębienia do zatrzymania wody, linie spływu, punkty odpływu), wynikającą z numerycznego modelu terenu,
3. **planuje nawadnianie** (opcjonalnie) – czy i ile wody (mm, m³ na działkę, woda na cały sezon), z dawkami
   zależnymi od uprawy i prognozą AI wilgotności gleby z przedziałem niepewności.

Rekomendacje są dobrane do **pory roku** („Teraz” / „Zaplanuj: miesiące”), a każda ma fiszkę: co zrobić teraz,
korzyść w liczbach, dlaczego to działa i co pokazały dane tej działki. Raport (analiza szczegółowa) zawiera źródła
danych ze stronami i datami, aktualność i dokładność danych, przedział niepewności wyniku, jawne braki danych i
czynniki nieuwzględnione; można go pobrać jako PDF lub JSON. Aplikacja działa **bez logowania i bez bazy danych**.

---

## 1. Problem i wartość dla rolnika

| Problem | Jak odpowiada HydroPlon |
|---|---|
| Dane o suszy są rozproszone (IMGW, IUNG, GUGiK, Copernicus) i wymagają wiedzy GIS | Jeden krok: numer działki lub kliknięcie na mapie → raport w języku rolnika |
| Ogólne komunikaty suszowe nie mówią, co zrobić na **mojej** działce | Rekomendacje wynikają z gleby (kat. IUNG), rzeźby terenu działki, uprawy i jej fazy |
| Niewiadomo, gdzie zatrzymać wodę | Mapa zagłębień (pojemność m³), linii spływu i punktów odpływu z NMT |
| Nawadnianie „na oko” | Dawka z bilansu FAO-56 + prognozy 14 dni, zależna od uprawy (ziemniak – pełne dawki, zboża – tylko ratunkowe); ograniczenie dawki do RAW (bez strat na przesiąkanie) |
| Nie wiadomo, co można zrobić **teraz** | Działania dobrane do okresu rolniczego (np. listopad: ściernisko na zimę, zastawki, obornik do 30 XI) |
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

Aplikacja mobilna (kod QR z wyniku analizy) potrzebuje serwera widocznego w sieci Wi-Fi: uruchom
`.\run.ps1 -Lan` i otwórz stronę pod adresem komputera wypisanym w konsoli (np. `http://192.168.1.20:8000`).
Mapa obejmuje tylko Polskę – kafle spoza kraju nie są pobierane.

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

### Użycie

**Start – „Zatrzymaj wodę na swoim polu.”** Jedno pole „Numer działki” (z nazwą obrębu, np. `Zielonka 273/12`, albo
pełny identyfikator, np. `040301_2.0010.273/12`), „Uprawa” – pięć najczęstszych upraw w Polsce i „Brak
uprawy” (pole bez roślin) jako przyciski z ikonami (zboża ozime, zboża jare, kukurydza, rzepak, ziemniak) i odnośnik **„Zobacz więcej”**, który
otwiera okno w stylu fiszki z pozostałymi uprawami pogrupowanymi według kategorii,
**„Data analizy”** (domyślnie dziś; dowolny dzień z ostatnich 10 lat = analiza archiwalna) i przycisk **„Sprawdź
wilgotność gleby”** w prawym dolnym rogu. Domyślnie zaznaczony jest pierwszy kafelek „Brak uprawy” – liczy bilans wody dla gołej gleby (bez planu nawadniania). Kto nie zna numeru, klika „Nie znasz
numeru? Wybierz działkę na mapie” i wpisuje tam **adres lub miejscowość** – mapa przybliża się na tę okolicę
(wyszukiwarka adresów OpenStreetMap ograniczona do Polski); strzałka „Powrót” wraca na stronę startową. Adres wpisany
zamiast numeru działki też przenosi na mapę.

**Wskaż działkę na mapie.** Wyszukiwarka okolicy, ortofotomapa GUGiK od powiększenia 13, granice działek KIEG od 15,
przycisk GPS. Po kliknięciu pola panel „Potwierdź wybrane pole” pokazuje numer i powierzchnię działki, użytek gruntu,
klasę bonitacyjną i obiekty cenne wodnie w sąsiedztwie, a niżej uprawę i datę analizy; przycisk **„Sprawdź wilgotność
gleby”** uruchamia analizę.
Dane działki są pobierane w tle już po kliknięciu, więc wynik jest po 1–3 s. **Kontury wybranych działek aplikacja
trzyma w pamięci strony** (do 60 działek, nic nie jest zapisywane w przeglądarce – po odświeżeniu znikają): są
widoczne na mapie, a kliknięcie w taką działkę albo wpisanie jej numeru nie wymaga ponownego zapytania do ULDK. Mapa nie pozwala oddalić się dalej niż do widoku
całej Polski (z szerszym pasem krajów sąsiednich, żeby obszary przygraniczne były dobrze widoczne).

**Wynik – mapa i trzy karty.** U góry: logo (powrót na stronę startową), **„Wyszukaj ponownie”** (wraca do
wyszukiwania działki z wpisaną bieżącą działką, uprawą i datą) i trzy kwadratowe przyciski z ikonami (podpis pokazuje się po
najechaniu): **„Analiza szczegółowa”**, **„Pobierz krótki raport PDF”** (jedna strona: stan wody, jak zatrzymać wodę,
nawadnianie – to, co widać na ekranie wyniku) i **„Otwórz w telefonie (kod QR)”**. Mapa ma dwa widoki: **Spływ wody**
(strzałki kierunku spływu z NMT, zagłębienia z pojemnością w m³, linie spływu, punkty odpływu) i **Kategorie gleb**
(IUNG-PIB); pod mapą legenda z jednym zdaniem objaśnienia. Strzałki, punkty odpływu i etykiety zmniejszają się przy
oddalaniu i rosną przy przybliżaniu (przy dużym oddaleniu etykiety są ukryte). Ikona rozszerzenia w prawym górnym
rogu mapy powiększa ją na prawie cały ekran – karty wyników przenoszą się wtedy pod mapę, na dół strony.
Nad przyciskami +/− jest przycisk własnej lokalizacji (GPS). Karty:
1. **Stan wody dziś** – ryzyko suszy (kolor + ikona + tekst), wskaźnik 0–100 „Zapas wody w glebie”, przyczyny
   w liczbach; ikona „i” przy tytule po najechaniu wyjaśnia, z czego liczony jest wskaźnik.
2. **Jak zatrzymać wodę** – **3 sposoby dobrane do obecnej pory roku** (miesiąc i okres rolniczy są w prawym górnym
   rogu karty; np. w listopadzie: resztki pożniwne i ściernisko na zimę, zamknięcie zastawek, obornik do 30 XI), każdy
   z oznaczeniem „Teraz” lub „Zaplanuj: miesiące” w prawym górnym rogu kafelka i szarym opisem „Co zrobić teraz: …”. Pozostałe sposoby są w
   liście rozwijanej. Kliknięcie sposobu otwiera **fiszkę**: co zrobić teraz, korzyść i dokładny opis, a po
   odwróceniu – dlaczego to działa i co pokazały dane tej działki.
3. **Nawadnianie** – tylko ilość wody: jedno zdanie („Jeśli posiadasz deszczownię: zalecana
   dawka …”), a po rozwinięciu dawka dla roślin (mm = l/m²), dawka z deszczowni ze stratami, m³ na całą działkę i
   ilość wody na cały sezon (typowy i suchy rok). Dawki zależą od uprawy (pkt 3).
   **Dobór uprawy i płodozmian** jest jedną z fiszek w „Pozostałych sposobach”: 3 najbezpieczniejsze uprawy na tej
   działce (najrzadziej susza w 10 latach), część pola, która szybciej przesycha, i główna zasada płodozmianu.

**Analiza szczegółowa.** „Wróć” oraz przyciski z ikonami „Eksport danych (JSON)” i „Pobierz pełny raport PDF”
(podpis po najechaniu); w pełnym raporcie kolejno:
**historia suszy** z 10 lat (miesiące największego ryzyka, lata suszy KBW, średni spadek plonu), **wilgotność strefy
korzeniowej** – prognoza AI na 14 dni z przedziałem P10–P90 (opis pod ikoną „i”), **lista wszystkich sposobów**
zatrzymania wody w glebie, agrotechniki i opcjonalnego nawadniania – w każdej kolumnie od działań możliwych teraz do
tych z najodleglejszym terminem (każda pozycja otwiera fiszkę) – oraz rozwijana
sekcja **„Źródła danych, aktualność i niepewność”** (w PDF drukowana w całości; pełna lista ograniczeń jest w eksporcie JSON). Pełne dane (składowe wskaźnika,
tabele KBW i 10 sezonów) są w eksporcie JSON.

**Tryb Mobilny (telefon, z kodu QR, bez instalacji).** Działka i uprawa, „Zapisano z QR”, ryzyko suszy (np.
„NISKIE (64/100)”, „Brak opadu od 14 dni”), **„Co zrobić na tym polu”: 3 najważniejsze sposoby na zatrzymanie
wody + lista rozwijana z pozostałymi; dotknięcie otwiera fiszki** (przesuwanie palcem między fiszkami, „Oznacz jako
zrobione”). Mapa z pozycją GPS („Tu jesteś”) i trybem pełnoekranowym, a na dole przycisk „Raport PDF” – krótki raport
(stan wody, jak zatrzymać wodę, nawadnianie), taki sam jak z ekranu wyniku. Kod QR zawiera tylko numer działki,
uprawę i datę analizy. Ten sam kod odczytuje aplikacja mobilna Flutter (`mobile/`).
Do testów z telefonem uruchom serwer z `.\run.ps1 -Lan`.

**Zasady UX w interfejsie** (zgodnie ze specyfikacją): *Hick* – na starcie numer działki, uprawa (domyślnie „Brak uprawy”, 5 najczęstszych + „Zobacz więcej”) i data;
*Fitts* – cele dotykowe ≥ 44–48 px, w trybie polowym przyciski na dole ekranu; *Miller* – karty wyniku w kolejności
KOWR, 3 kluczowe działania; *stopniowe ujawnianie* – fiszki, listy rozwijane, szczegóły w „Analizie szczegółowej”; *Jakob* – znane wzorce (wyszukiwarka, karty, zakładki, pasek akcji);
*Doherty* – dane pobierane w tle po wskazaniu działki, komunikaty o postępie; *Von Restorff* – jeden wyróżniony
przycisk na ekranie; *WCAG* – stan sygnalizowany kolorem, ikoną i tekstem, kontrast w trybie polowym,
etykiety ARIA, obsługa klawiaturą.

API (OpenAPI/Swagger): `http://127.0.0.1:8000/docs` – np. `POST /api/analyze {"parcel_id": "...", "crop": "ziemniak", "date": "2025-07-10"}`
(opcjonalnie `"compaction": "none" | "moderate" | "strong"` – zagęszczenie gleby).

## 3. Funkcjonalności

- **Wskazanie działki**: wyszukiwanie po identyfikatorze lub obrębie i numerze (ULDK GUGiK), wyszukiwanie adresu lub
  miejscowości (OpenStreetMap Nominatim, zapasowo Photon) z przybliżeniem mapy, kliknięcie na zdjęciu lotniczym
  (mapa ograniczona do Polski), GPS; **zapamiętane kontury działek** (wybór bez ponownego zapytania do ULDK). Karta działki pokazuje **klasy bonitacyjne z
  ewidencji gruntów** (np. „RIIIa – gleby orne dobre, wyższa retencja”), które doprecyzowują retencję gleby w
  granicach kategorii IUNG, oraz **sąsiedztwo cenne wodnie** (TUZ, oczka, cieki, rowy z EGiB w pierścieniu 50 m;
  gleby organiczne i wody w promieniu 1 km).
- **Zagęszczenie gleby („twardość”)**: parametr analizy `compaction` w API (`POST /api/analyze`) pozwala wskazać zagęszczenie
  (koleiny, uwrocia, podeszwa płużna): brak / umiarkowane / silne. Raport pokazuje, ile wody użytecznej ubywa w
  strefie korzeni, jak rośnie spływ i liczba dni stresu na tej działce, a krok 2 dodaje zalecenia (ograniczenie
  przejazdów, stałe ścieżki, niższe ciśnienie w oponach, głęboszowanie przy suchej glebie, rośliny palowe).
- **Krok 1 – ocena stanu wilgotności**
  - indeks sytuacji wodnej 0–100 = średnia ważona 5 niezależnych wskaźników (bilans FAO-56, KBW 60 dni,
    SPI-90, wilgotność strefy korzeniowej NASA POWER, anomalia NDMI Sentinel-2; bilans korygowany wilgotnością
    z radaru Sentinel-1, który widzi przez chmury) + **pewność oceny** z rozrzutu
    wskaźników; wskaźnik niedostępny jest jawnie wyłączany (np. NDMI poza sezonem uprawy),
  - przyczyny niedoboru opisane liczbami (opad vs norma, ET0 vs norma, retencja gleby, faza uprawy, spływ,
    ostrzeżenia IMGW),
  - KBW dla okresów sześciodekadowych z **oficjalnymi progami suszy** dla uprawy i kategorii gleby,
  - Sentinel-2: NDVI vs **NDVI oczekiwane dla fazy uprawy**, NDMI interpretowane tylko dla zwartego łanu,
    anomalia względem tego samego okresu w latach ubiegłych, mapa zmienności NDMI w obrębie pola,
  - **podatność 10 sezonów**: deficyt ETc−ETa, dni stresu, szacowany spadek plonu (FAO-33), potrzeby nawadniania,
    lata suszy wg KBW, prawdopodobieństwo stresu w poszczególnych miesiącach, ranking upraw wg częstości suszy.
- **Krok 2 – retencja i agrotechnika** (tylko z wyników kroku 1), **3 poziomy kosztów** (gleba → krajobraz →
  inwestycja) i **Top 3 działań** z korzyścią w liczbach: zatrzymanie wody w zagłębieniach (pojemność),
  spowolnienie spływu (punkt odpływu, kierunek spadku), sterowany odpływ z drenowania/rowów, ochrona gleb
  organicznych, zadrzewienia, materia organiczna (efekt ilościowy), mulcz/uprawa uproszczona, zalecenia
  specyficzne dla uprawy (np. odmiany ziemniaka tolerujące suszę, stres cieplny w okresie tuberyzacji),
  ochrona sąsiadujących TUZ i oczek, międzyplon, zatrzymanie śniegu (tylko gdy na polu leży śnieg), „zamknięcie wilgoci” wiosną; blok **doboru
  upraw i płodozmianu** (3 najbezpieczniejsze uprawy z rankingu KBW, zasady dla kategorii gleby, strefa pola, która
  szybciej przesycha). **Dopasowanie do okresu rolniczego:** każde działanie ma miesiące, w których da się je wykonać,
  i konkretny krok na bieżący okres (np. listopad – późna jesień: ściernisko na zimę, zastawki, obornik do 30 XI);
  Top 3 to najważniejsze działania możliwe teraz, a gdy teraz nic nie pasuje – najważniejsze do zaplanowania
  (z podanymi miesiącami). Każde działanie ma też opis „dlaczego działa” (fiszki).
- **Krok 3 – nawadnianie**: decyzja (nawadniaj teraz / jeszcze nie / poza sezonem), dawka netto/brutto, m³/ha i
  na działkę, sezonowe zapotrzebowanie (mediana, rok suchy P80). W interfejsie pokazujemy tylko ilość wody; plan
  na 14 dni, wydajność źródła wody, informacja o pozwoleniu wodnoprawnym i opłacalność są w eksporcie JSON i API. **Dawki zależą od uprawy:** ziemniak, warzywa, truskawki, sady, chmiel,
  tytoń – zapotrzebowanie wysokie (nawadnianie przed progiem stresu, 0,8 × RAW, dawki do 35 mm); kukurydza i burak
  – średnie (próg RAW, do 30 mm); zboża, rzepak i strączkowe – niskie (tylko dawka ratunkowa do 20 mm w fazach
  krytycznych po silnym przesuszeniu, 1,4 × RAW). Przykład dla tej samej działki: potrzeby sezonowe ziemniaka
  ok. 250 mm, zbóż ozimych ok. 90 mm.
- **AI**: prognoza 14-dniowa wilgotności strefy korzeniowej (P10/P50/P90).
- **Raport**: aplikacja działa bez logowania i **nie prowadzi bazy raportów** – raport jest liczony na żądanie, a rolnik
  zapisuje go jako PDF (wydruk A4) lub JSON. Link do wyniku zawiera tylko dane wejściowe
  (`?dzialka=…&uprawa=…&data=…`), więc po otwarciu analiza liczy się ponownie (dane źródłowe są w pamięci podręcznej).
  Aplikacja **nie przechowuje żadnych danych użytkownika** – ani raportów, ani pomiarów, ani niczego w przeglądarce.
- **Mapa – 2 widoki**: „Spływ wody” (strzałki kierunku spływu, zagłębienia z pojemnością, spływ, odpływ) i
  „Kategorie gleb” (IUNG); legenda pod mapą, symbole skalowane z powiększeniem, tryb powiększonej mapy.
- **Tryb Mobilny**: kod QR → raport na telefonie, GPS na tle działki, 3 najważniejsze sposoby zatrzymania wody +
  lista pozostałych, fiszki z opisem i „dlaczego działa”, krótki raport PDF.
- **Mobilnie**: responsywny układ, PWA (manifest, service worker), cele dotykowe ≥ 48 px.

## 4. Architektura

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

Struktura katalogów: `backend/app` (API, źródła, analizy, ML runtime), `backend/scripts` (przygotowanie danych),
`backend/data` (dane przetworzone, model), `frontend` (aplikacja web/PWA), `ml` (budowa zbioru, model, trening, Colab).

## 5. Dane: źródła, zakresy, tryb pobrania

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

**Wynik i rekomendacje oblicza aplikacja w momencie zapytania** z powyższych danych (nic nie jest
przygotowane z góry dla konkretnej działki). Raport wskazuje udział dni z pomiarów IMGW vs. modeli dla opadu i ET0.

### 5a. Jakość danych, aktualność i niepewność wyniku

Każde źródło w raporcie (analiza szczegółowa → „Źródła danych, aktualność i niepewność”) ma: stronę, z której
pobrano dane, **datę najnowszych użytych danych**, ich wiek względem daty analizy, nominalną dokładność i ocenę jakości.
Jak w systemach cyberfizycznych jakość danych maleje z wiekiem, a niepewność rośnie
(`backend/app/analysis/dataquality.py`):

| Wielkość | Równanie | Znaczenie |
|---|---|---|
| aktualność | f = exp(−Δt / τ) | Δt – wiek najnowszych danych, τ – czas zmienności zmiennej (np. 3 dni prognoza, 10 dni Sentinel-2, 30 dni pomiary pogody, lata – mapy gleb) |
| narastanie niepewności | σ(Δt) = √(σ₀² + (λ·Δt)²) | σ₀ – dokładność nominalna, λ – dryf na dzień (jak szum procesu w filtrze Kalmana) |
| reprezentatywność | s = exp(−d / L) | d – odległość posterunku od działki, L = 50 km |
| jakość źródła | Q = f · s · c | c – kompletność (udział dni / scen); ≥ 80% dobra, 50–79% umiarkowana, < 50% niska |
| niepewność wyniku | σ = √(Σ wᵢ² σᵢ² + σ_struct²) | wᵢ – wagi wskaźników, σ_struct – rozbieżność metod (odch. std. / √n) |

Wynik „Zapas wody w glebie” jest pokazywany z **przedziałem 90%** (wynik ± 1,645 σ, zaokrąglony na zewnątrz do 5 pkt),
a przy σ ≥ 5 pkt sam wynik jest zaokrąglany („ok. 35/100”) – **bez pozornej precyzji**. Raport wymienia wprost
**braki danych** (źródło nie odpowiedziało, brak bezchmurnego zdjęcia, wskaźnik wyłączony, dni bez pomiarów uzupełnione
prognozą lub klimatologią) i **czynniki nieuwzględnione** (wody gruntowe, drenowanie, nawadnianie wykonane przez
rolnika, stan zdrowotny roślin, badanie gleby, data siewu, zagęszczenie); pełna lista ograniczeń jest w eksporcie JSON.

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
- **Klasa bonitacyjna z EGiB → działkowa poprawka retencji** (heurystyka, `sources/landuse.py`,
  `soil.build_profile`): z oznaczeń konturów klasyfikacyjnych w KIEG (np. `RIVb`, `PsIII`, `ŁIV`, `S-RIIIa`)
  odczytujemy klasy gleby (I, II, IIIa, IIIb, IVa, IVb, V, VI, VIz; nazwy wg rozporządzenia RM z 12.09.2012,
  Dz.U. poz. 1246). Klasa zawęża wynik **tylko w obrębie przedziału WOD kategorii IUNG**: klasy I–IIIa – górna
  1/3 przedziału, IIIb–IVa – środkowa, IVb–VI – dolna (użytki zielone: I–II górna, III górna/środkowa, IV
  środkowa, V–VI dolna). Wartość z SoilGrids, która już mieści się w tej części przedziału, zostaje bez zmian.
  Uzasadnienie: gleby lekkie zatrzymują wielokrotnie mniej wody niż gliny i iły (IUNG-PIB, Niedźwiecki i
  Wawer 2021), a środki przedziałów WOD kategorii I i IV różnią się 2,3× (99 vs 231 mm). KIEG podaje listę klas
  całej działki bez powierzchni konturów – przy kilku klasach przyjmujemy równe udziały.
- **Zagęszczenie gleby** (wejście rolnika; `soil.saxton_rawls_props`, `waterbalance.curve_number`):
  - *retencja i przewodnictwo*: współczynnik gęstości DF z Saxton & Rawls (2006): ρN = (1 − θS)·2,65,
    ρDF = ρN·DF, θS‑DF = 1 − ρDF/2,65, θ33‑DF = θ33 − 0,2·(θS − θS‑DF), θ1500 bez zmian, Ks = 1930·(θS‑DF −
    θ33‑DF)^(3−λ) z λ liczoną z θ33‑DF (równania sprawdzone z implementacją rcropmod/SPAW). DF = 1,1 (umiarkowane)
    i 1,2 (silne) w warstwie 0–30 cm, połowa efektu w 30–60 cm (podeszwa płużna), głębiej bez zmian
    (przybliżenie). Dla zakresu uziarnienia gleb Polski daje to −5…−22% (DF 1,1) i −10…−45% (DF 1,2) wody
    użytecznej warstwy – zgodnie z zakresem 3–49% z literatury (Ngo-Cong i in. 2021) – oraz spadek Ks 1,5–3× i
    2,4–20×. Korekta działa po dopasowaniu do kategorii IUNG/klasy (one opisują glebę w stanie typowym);
  - *spływ*: grupa hydrologiczna gorsza o pół grupy (umiarkowane) lub jedną grupę (silne), maks. D. Wybraliśmy
    przesunięcie grupy zamiast stałej poprawki CN, bo USDA-NRCS NEH-630 rozdz. 7 (2009) przypisuje grupę według
    Ks najmniej przepuszczalnej warstwy 0–50 cm (A > 40, B 10–40, C 1–10, D ≤ 1 µm/s), wymienia gęstość
    (zagęszczenie) wśród czynników i dla gleb przekształconych każe ustalać grupę od nowa (630.0702); jedna
    grupa to 4–10-krotna zmiana Ks, czyli tyle, ile daje DF powyżej. CN liczone z tabel TR-55 (B → B/C → C dla
    upraw rzędowych: 78 → 81,5 → 85);
  - *próg stresu*: koncepcja LLWR (da Silva i in. 1994) – w glebie zagęszczonej korzenie ogranicza opór
    penetracji (ok. 2 MPa) jeszcze przed punktem więdnięcia, więc frakcja p z FAO-56 jest obniżana o 0,05 / 0,10
    (przybliżenie, nie pomiar);
  - raport porównuje ten sam 20-letni bilans dla gleby bez zagęszczenia (TAW strefy korzeni, CN, spływ, dni
    stresu), a rekomendacja agrotechniczna cytuje Blanchy i in. 2023 (SOIL 9:1) i LLWR.
- **Susza**: KBW = P − ET0 dla okresów sześciodekadowych 21.III–30.IX i progów z rozporządzenia MRiRW
  (11.04.2019); SPI-30/90 (McKee 1993, WMO-No. 1090) z rozkładem gamma na 20 latach danych.
- **Satelita**: NDVI, NDMI (Gao 1996), maska chmur SCL; oczekiwane NDVI z krzywej Kc; Kc z NDVI
  (Allen & Pereira 2009) koryguje prognozę bilansu, gdy zdjęcie ma ≤12 dni.
- **Radar Sentinel-1 → wilgotność gleby → asymilacja do bilansu** (`analysis/s1moisture.py`): detekcja zmian
  TU Wien (Wagner i in. 1999; Bauer-Marschallinger i in. 2019 – podstawa produktu Copernicus SSM) z punktami
  odniesienia „sucho/mokro” z 3 lat tej działki i korektą przesunięcia orbit; wilgotność strefy korzeni filtrem
  wykładniczym SWI (T = 10 dni; Albergel i in. 2008); dopasowanie kwantylowe do bilansu (Reichle & Koster 2004);
  korekta stanu bilansu przy każdym przelocie z 60 dni z wagą 35% (jak w asymilacji Sentinel-1 do FAO-56,
  Laluet i in. 2024). **Kontrola jakości** z własnej walidacji na 8 działkach w Polsce (3 lata, 236–339 przelotów
  na działkę, porównanie z NASA POWER GWETROOT): wszystkie przeloty – mediana r = 0,21, maj–wrzesień −0,17 (sygnał
  łanu), 30% przelotów z najniższym VH−VV na działce (gleba widoczna; Vreugdenhil i in. 2018) – **0,41**. Dlatego
  korygują tylko te przeloty, a działka musi mieć zgodność radaru z bilansem r ≥ 0,3 w 3 latach; w przeciwnym razie
  radar jest pokazywany informacyjnie. Radar nie jest osobnym składnikiem wskaźnika sytuacji (byłby liczony
  podwójnie – jego informacja jest już w bilansie).
- **Teren**: Priority-Flood (Barnes i in. 2014), D8, TWI (Beven & Kirkby 1979).
- **Plon**: FAO-33 (Doorenbos & Kassam 1979) – sezonowe Ky.
- **Materia organiczna**: Minasny & McBratney 2018 (+1 pkt % C org. ≈ +1,2 mm wody użytecznej / 10 cm).

## 7. Model AI (prognoza wilgotności gleby) i douczanie

**Model produkcyjny: Temporal Fusion Transformer** (Lim i in. 2021) – zwycięzca benchmarku z podrozdziału
[7a](#7a-porównanie-podejść-predykcyjnych-benchmark): sieci selekcji zmiennych, koder statyczny (kategoria gleby,
położenie), LSTM koder–dekoder, interpretowalna atencja wielogłowicowa i wyjście kwantylowe P10/P50/P90; znane
przyszłe zmienne (prognoza opadu, ET0, temperatury i fizyczna projekcja bilansu wodnego) są wejściem dekodera.

- **Wyniki (test 2023–2025, 129 960 prognoz × 14 dni):** RMSE **0,0043**, MAE **0,0022** wobec 0,0159 dla prognozy
  „bez zmian” (**poprawa o 86%**; poprzedni model DLinear+LSTM: MAE 0,0065), pinball 0,00069, przedział P10–P90
  pokrywa 88% obserwacji przy szerokości tylko 0,0064. Trening: 40 epok, RTX 5060 Ti 16 GB, 25 min.
  Szczegóły: `backend/data/model/model_meta.json`.
- **Eksport ONNX** (projekt tego wymaga – backend liczy bez PyTorcha przez ONNX Runtime, docelowo także na
  telefonie): TFT jest trudniejszy w eksporcie niż LSTM – sieci selekcji zmiennych używają `einsum`, bramki GRN – GLU,
  atencja – maski przyczynowej z −∞, a stan początkowy LSTM wynika z kontekstu statycznego. Wszystko to mapuje się
  na standardowe operatory opset 17 przy dynamicznym rozmiarze paczki; `ml/train.py` porównuje ONNX z PyTorchem
  dla paczek 1, 3 i 7 i przerywa eksport, gdy różnica przekracza 10⁻⁴ (obecnie 2,6·10⁻⁵). Model: ok. 3 MB, ok. 2 ms
  na działkę na CPU.
- **Douczanie na czujnikach działki (mechanizm gotowy w kodzie, bez GPU; w prototypie wyłączony, bo aplikacja nie
  przechowuje pomiarów – działa bez logowania i bez bazy danych):** cała sieć jest **zamrożona**, douczana jest tylko
  głowica kwantyli (`backend/app/ml/headtune.py`). Każda aktualizacja **miesza** pomiary rolnika (przeliczone na skalę
  modelu kalibracją liniową) z buforem powtórek z danych bazowych (`replay_buffer.npz`, osadzenia 2000 okien
  treningowych) i ma karę L2-SP za oddalanie się od wag bazowych – ochrona przed katastrofalnym zapominaniem
  (Rolnick i in. 2019; Li i in. 2018). Douczona sieć staje do porównania z prostszymi metodami (ostatni pomiar,
  średnia, kalibracja liniowa, regresja na osadzeniu) na późniejszych pomiarach – wygrywa najmniejszy błąd
  jednodniowy, więc douczanie nie może pogorszyć wyniku.
- **Douczanie ciągłe na nowych danych (GPU, `ml/finetune.py`):** poziomy zamrażania warstw (`--freeze none |
  encoder | attention | head`), mieszanie danych bazowych w każdej paczce (`--replay-frac`), L2-SP i pomiar
  zapominania na starym okresie. Eksperyment (nowe dane 2023–2024 z 6 lokalizacji, test 2025, stare dane 2020–2022):
  wynik w `ml/results/finetune_experiment.md`.
- Dane: NASA POWER 2005–2025, 120 punktów rolniczych; cel: GWETROOT (wilgotność strefy korzeniowej). Podział
  czasowy: trening 2005–2019, walidacja 2020–2022, test 2023–2025 (bez przecieku).
- Trening: `python ml/train.py --device auto` (GPU) lub notatnik `ml/train_colab.ipynb` (Google Colab).

Model AI **uzupełnia** fizyczny bilans FAO-56 (zgodność kierunku zmian obu modeli jest raportowana jako miara
wiarygodności); decyzje o dawkach liczy model fizyczny – jest interpretowalny i działa dla każdej uprawy.

### 7a. Porównanie podejść predykcyjnych (benchmark)

Wszystkie podejścia liczone na **identycznych** danych, podziale, wejściach i horyzoncie: 120 punktów rolniczych,
prognoza GWETROOT na 1–14 dni, trening 2005–2019, walidacja 2020–2022 (wczesne zatrzymanie, kalibracja
przedziałów), test 2023–2025 = **129 840 prognoz × 14 dni** (każdy dzień wydania, każdy punkt).
Kod: [`ml/benchmark.py`](ml/benchmark.py), TFT: [`ml/tft.py`](ml/tft.py), wyniki:
[`ml/results/benchmark_full.md`](ml/results/benchmark_full.md) (+ `.json` z RMSE wg horyzontu i lokalizacji).

| Podejście | Co dokładnie |
|---|---|
| Hybryda: bilans wodny + LightGBM / CatBoost | prognoza bilansu wodnego FAO-56 startującego z bieżącego stanu wilgotności (asymilacja), kalibracja liniowa na punkt; GBM uczy się **reszty** bilansu (cechy: meteo, opóźnienia, klimatologia, stan i projekcja bilansu); kwantyle 0,1/0,5/0,9 |
| Samodzielny GBM (LightGBM / XGBoost / CatBoost) | te same cechy meteo/opóźnień/klimatologii **bez fizyki**; cel: zmiana wilgotności względem dnia wydania; kwantyle 0,1/0,5/0,9 (XGBoost i CatBoost: jeden model wielokwantylowy) |
| Temporal Fusion Transformer | pełna architektura Lim i in. (2021): sieci selekcji zmiennych, enkoder statyczny, LSTM enkoder-dekoder, interpretowalna atencja wielogłowicowa, wyjście kwantylowe; wejścia jak model produkcyjny |
| DLinear + LSTM + atencja | poprzedni model aplikacji (wagi produkcyjne) i ten sam model trenowany w benchmarku |
| Bazowe | persystencja („bez zmian”) i sam bilans wodny FAO-56 |

**Metryki** (skala GWETROOT 0–1, wszystkie horyzonty łącznie): RMSE; MAPE z mianownikiem `max(|y|, 0,01)`
(zabezpieczenie przed dzieleniem przez zero); MASE (skala: błąd prognozy naiwnej 1-dniowej w okresie uczącym,
osobno dla punktu); NSE i KGE (Gupta i in. 2009) liczone per punkt, podana mediana; Pinball (średnia z kwantyli
0,1/0,5/0,9); PICP i MPIW przedziału 80 % – surowe i po kalibracji konforemnej CQR na walidacji (Romano i in. 2019,
ta sama procedura dla każdego modelu); Recall i F1 klasy **„wysokie ryzyko suszy”** = wilgotność poniżej
20. percentyla wieloletniego (2005–2019) dla danego dnia roku ±15 dni w tym punkcie (≈ USDM D1+; 16,7 % przypadków
w teście), decyzja z mediany prognozy; czas treningu i inferencji jednej prognozy działki na CPU.

Wyniki – **profil pełny** (GPU NVIDIA RTX 5060 Ti 16 GB + 16 rdzeni CPU; GBM na co 2. oknie × 4 horyzonty =
1,3 mln wierszy, wczesne zatrzymanie; sieci do 25 epok na wszystkich 648 600 oknach uczących). Ten sam benchmark
uruchomiony równolegle w Google Colab (A100) dał identyczne metryki GBM – wyniki są powtarzalne.

| Model | RMSE | MAPE [%] | MASE | NSE | KGE | Pinball | PICP (80 %) | MPIW | PICP po CQR | MPIW po CQR | Recall susza | F1 susza | Skill RMSE vs pers. | Trening [s] | Inferencja [ms/działkę] |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **Temporal Fusion Transformer** | **0,0042** | **0,55** | **0,67** | **0,998** | **0,998** | **0,00081** | 0,839 | **0,0082** | 0,803 | **0,0080** | **0,997** | 0,914 | **82,1 %** | 940 (GPU) | 1,8 |
| Hybryda: bilans wodny + CatBoost | 0,0064 | 0,97 | 1,19 | 0,996 | 0,995 | 0,00145 | 0,721 | 0,0122 | **0,801** | 0,0143 | 0,989 | 0,913 | 72,6 % | 347 (CPU¹) | 0,7 |
| CatBoost (samodzielny) | 0,0064 | 0,99 | 1,20 | 0,996 | 0,996 | 0,00146 | 0,728 | 0,0125 | 0,803 | 0,0146 | 0,990 | 0,914 | 72,3 % | 274 (CPU¹) | 0,5 |
| Hybryda: bilans wodny + LightGBM | 0,0064 | 0,98 | 1,19 | 0,996 | 0,994 | 0,00146 | 0,725 | 0,0126 | 0,804 | 0,0147 | 0,989 | 0,913 | 72,4 % | 1815 (CPU²) | 2,0 |
| LightGBM (samodzielny) | 0,0065 | 0,99 | 1,21 | 0,996 | 0,996 | 0,00148 | 0,724 | 0,0126 | 0,803 | 0,0148 | 0,989 | 0,913 | 72,1 % | 1602 (CPU²) | 1,5 |
| XGBoost (samodzielny) | 0,0067 | 1,02 | 1,24 | 0,996 | 0,996 | 0,00151 | 0,714 | 0,0123 | 0,803 | 0,0148 | 0,987 | 0,912 | 71,2 % | 70 (GPU) | 7,8 |
| DLinear + LSTM + atencja (wagi produkcyjne) | 0,0092 | 1,37 | 1,71 | 0,991 | 0,986 | 0,00208 | 0,714 | 0,0174 | 0,807 | 0,0209 | 0,974 | **0,925** | 60,4 % | Colab T4³ | 0,6 |
| DLinear + LSTM + atencja (ponowny trening) | 0,0098 | 1,34 | 1,72 | 0,990 | 0,992 | 0,00212 | 0,737 | 0,0173 | 0,799 | 0,0199 | 0,985 | 0,910 | 58,1 % | 56 (GPU) | 0,6 |
| Bilans wodny FAO-56 (sam) | 0,0215 | 3,19 | 3,81 | 0,951 | 0,971 | 0,00482 | 0,818 | 0,0463 | 0,818 | 0,0463 | 0,817 | 0,801 | 7,6 % | 0 | 0,1 |
| Persystencja | 0,0233 | 3,53 | 4,21 | 0,942 | 0,971 | 0,00522 | 0,823 | 0,0514 | 0,823 | 0,0514 | 0,783 | 0,779 | 0 % | 0 | 0,0 |

¹ CatBoost nie ma straty wielokwantylowej na GPU – trening na CPU. ² LightGBM (CPU) liczył się na tej maszynie
ok. 5× wolniej niż na 12 rdzeniach Colab (336 s). ³ `ml/train.py`, 10 epok. Inferencja: jedna prognoza 14-dniowa
działki na CPU. Pełna tabela z rangami: [`ml/results/benchmark_full.md`](ml/results/benchmark_full.md).

RMSE wg horyzontu (dzień 1 / 7 / 14): **TFT 0,0037 / 0,0042 / 0,0046**; hybryda + CatBoost 0,0045 / 0,0063 / 0,0076;
LightGBM 0,0045 / 0,0063 / 0,0080; model produkcyjny 0,0053 / 0,0090 / 0,0119; persystencja 0,0076 / 0,0222 /
0,0328 – błąd TFT prawie nie rośnie z horyzontem. **Test znaków po 120 punktach: TFT ma niższe RMSE niż każdy
inny model we wszystkich 120 punktach (p = 1,5·10⁻³⁶).**

**Wybór: Temporal Fusion Transformer.** Uzasadnienie:
1. **Dokładność** – najlepszy w 9 z 10 miar jakości: RMSE niższe o 34 % niż najlepszy GBM i o 54 % niż obecny
   model, pinball niższy o 44 %, poprawa RMSE o 82 % względem persystencji; przewaga w każdym ze 120 punktów.
2. **Niepewność** – po kalibracji CQR przedział 80 % ma pokrycie 0,803 przy szerokości **0,0080** – prawie
   2× węższy niż GBM (0,0143) i 2,6× węższy niż obecna sieć (0,0209) – rolnik dostaje konkretniejszą prognozę.
3. **Susza** – recall 0,997 (praktycznie nie przegapia suszy), F1 0,914 jak GBM; obecna sieć ma wyższą precyzję
   (F1 0,925), dlatego zostaje jako drugi, niezależny model do oceny zgodności prognoz.
4. **Lekkość tam, gdzie ważne dla rolnika** – 723 tys. parametrów (ok. 3 MB ONNX), inferencja ok. 2 ms na
   działkę na CPU (także na telefonie). Trening pełny wymaga GPU (16 min na karcie 16 GB lub Colab), ale douczanie
   na danych gospodarstwa nie: sieć zostaje zamrożona, a dopasowuje się tylko warstwa wyjściowa na osadzeniu
   dekodera (regresja grzbietowa, jak w obecnym modelu) – w sekundach na CPU.
5. **Dlaczego profil skrócony wskazał hybrydę GBM** – przy 1/6 danych i 4 epokach TFT był niedouczony (RMSE 0,0088);
   GBM osiągają swój poziom już na małej próbie, a sieć z atencją potrzebuje pełnych danych. Wniosek: przy
   ograniczonym budżecie obliczeń (np. douczanie całego modelu na CPU) lepsza jest hybryda bilans + CatBoost
   (RMSE 0,0064, trening 6 min na CPU), przy dostępie do GPU – TFT.

Wcześniejszy przebieg skrócony (CPU, mniej danych i epok): [`ml/results/benchmark_quick.md`](ml/results/benchmark_quick.md).

Jak czytać metryki: MASE > 1 jest oczekiwane, bo skalą jest błąd prognozy naiwnej na **1 dzień**, a horyzont
sięga 14 dni (persystencja: 4,21). NSE i KGE są wysokie dla wszystkich modeli, bo wilgotność gleby ma silną
sezonowość i bezwładność, więc słabo różnicują modele – lepiej różnicuje RMSE/skill. Recall ≈ 0,97 wynika z tego,
że susza glebowa trwa tygodniami, a stan bieżący jest znany; modele różnią się głównie precyzją. W teście przyszła
pogoda = obserwowana (idealna prognoza) dla wszystkich modeli; w działaniu błąd prognozy Open-Meteo zwiększa
niepewność jednakowo. Cel to reanaliza MERRA-2, nie pomiar in situ.

**Uruchomienie benchmarku**: Google Colab Pro – [`ml/benchmark_colab.ipynb`](ml/benchmark_colab.ipynb); własna karta
NVIDIA – `python ml/benchmark.py --profile full --device auto` (Linux) lub `ml\run_benchmark_gpu.ps1` (Windows);
lokalnie na CPU – `python ml/benchmark.py --profile quick` (ok. 40 min). Na podstawie benchmarku
modelem produkcyjnym jest TFT (trening produkcyjny, eksport ONNX i douczanie – rozdział 7).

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
- Klasa bonitacyjna z EGiB: KIEG podaje listę klasoużytków całej działki bez powierzchni konturów (przy kilku
  klasach – równe udziały), część powiatów nie publikuje konturów wcale, a klasyfikacja bywa sprzed kilkudziesięciu
  lat; mapowanie klasy na część przedziału WOD to heurystyka.
- Zagęszczenie gleby pochodzi z deklaracji rolnika (aplikacja go nie mierzy); jego wpływ (DF 1,1/1,2, zasięg do
  60 cm, przesunięcie grupy hydrologicznej, obniżenie p o 0,05/0,10) to przybliżenie – rzeczywisty stan
  potwierdza penetrometr lub odkrywka.
- NMT GUGiK bywa wolny – wtedy analiza terenu na Copernicus DEM 30 m (DSM), a dokładny model kończy się w tle
  i jest użyty przy kolejnej analizie tej działki.
- Sentinel-2 wymaga bezchmurnej sceny; porównania historyczne obejmują inne uprawy w płodozmianie.
- Radar Sentinel-1 widzi wilgotność wierzchnich ok. 5 cm gleby; pod zwartym łanem (zwłaszcza uprawy jare latem)
  i po zabiegach uprawowych sygnał odzwierciedla roślinność i szorstkość, nie wilgotność – takie przeloty nie
  korygują bilansu, a na części działek radar w ogóle nie przechodzi kontroli zgodności (pokazywany informacyjnie).
- Dla dat historycznych nie ma archiwalnych prognoz pogody i ostrzeżeń – 14 dni po dacie liczone z obserwacji
  (analiza retrospektywna, oznaczona w raporcie).
- Model AI jest uczony na reanalizie (MERRA-2), nie na pomiarach in situ – dlatego pełni rolę uzupełniającą,
  a personalizacja wymagałaby pomiarów rolnika (w prototypie nie są zbierane).
- Rowy melioracyjne i cieki nie są jeszcze pobierane z MPHP/BDOT10k (planowane); spływ i zagłębienia wynikają z NMT.
- Usługi GUGiK (ULDK, ortofotomapa, geokoder UUG) czasowo blokują adres IP, z którego wysyła się dużo zapytań
  (odpowiedź „blocked for abuse” lub przekierowanie na stronę blokady). Aplikacja rozpoznaje blokadę ULDK i podaje
  komunikat zamiast „nie znaleziono działki”; działki zapamiętane w przeglądarce i w pamięci serwera działają dalej.
  Adresy wyszukujemy w OpenStreetMap; przy blokadzie ortofotomapy GUGiK zamiast zdjęć mogą pojawić się kafle z komunikatem.

## 10. Weryfikacja wyników

- **Testy metod**: ET0 vs przykład FAO-56 (3,88 vs 3,9 mm/d); bilans – zamknięcie bilansu masy; KBW – progi
  i okresy 1:1 z tabeli SMSR; Saxton–Rawls z DF (równanie θ33‑DF, mniejsze TAW i Ks), CN po przesunięciu grupy
  (TR-55), parsowanie klasoużytków EGiB (R, Ps, Ł, VIz, symbole złożone) i zawężanie retencji w granicach IUNG.
- **Porównanie z danymi referencyjnymi**: KBW i ocena suszy vs komunikaty SMSR IUNG-PIB dla gminy; kategoria
  gleby vs mapa IUNG; NDVI/NDMI vs przeglądarka Copernicus Browser; stan wody vs hydro.imgw.pl.
- **Model AI**: metryki testowe 2023–2025 w `model_meta.json` i w raporcie (vs persystencja, pokrycie przedziału);
  porównanie 9 podejść na identycznym teście – pkt 7a, `ml/results/benchmark_*.md`.
- Każdy raport zawiera status, datę i wiek danych każdego źródła, ocenę jakości danych, przedział niepewności
  wyniku, braki danych, czynniki nieuwzględnione i listę ograniczeń (pełna lista w eksporcie JSON).
- Testy jednostkowe: `python -m pytest backend/tests -q` (27 testów, m.in. równania jakości danych i niepewności,
  kalendarz działań, dawki zależne od uprawy).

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

- Brak kont, logowania i bazy danych użytkowników: serwer nie zapisuje raportów ani pomiarów, a strona nie zapisuje
  niczego w przeglądarce. Na serwerze jest tylko pamięć podręczna danych publicznych (pogoda, satelita, gleba, teren)
  przyspieszająca kolejne analizy.
- Walidacja wejścia (Pydantic, zakresy współrzędnych, wzorce identyfikatorów), limit zapytań per IP, nagłówki
  bezpieczeństwa (CSP, X-Frame-Options, nosniff, Referrer-Policy), CORS domyślnie wyłączony, brak wykonywania
  danych zewnętrznych, escaping HTML w raporcie, ukrywanie szczegółów błędów serwera, kontener bez roota.

## 13. Rozwój

Przegląd aktualnych badań (gleba, zagęszczenie, retencja, satelity, modele hybrydowe) z planem zmian:
[`docs/przeglad_literatury.md`](docs/przeglad_literatury.md).

Aplikacja mobilna (PWA → Capacitor/React Native, model ONNX na urządzeniu, tryb offline dla terenu),
powiadomienia push „czas nawadniać”, integracja czujników IoT (douczanie automatyczne), rowy i cieki z MPHP/BDOT10k,
wody gruntowe PIG-PIB, korekta roślinności w sygnale Sentinel-1 (model water-cloud z NDVI Sentinel-2), plan
retencji dla całego gospodarstwa
(wiele działek), eksport do wniosków o dofinansowanie retencji.

## Bibliografia
Allen R.G. i in. 1998, FAO-56 · Doorenbos J., Kassam A.H. 1979, FAO-33 · Steduto P. i in. 2012, FAO-66 ·
Saxton K.E., Rawls W.J. 2006, SSSAJ 70:1569 · USDA-NRCS TR-55 (1986) · Williams J.R. 1995 (SWAT/EPIC CN) ·
Barnes R. i in. 2014, Comput. Geosci. 62:117 · Beven K., Kirkby M. 1979 · McKee T.B. i in. 1993 · WMO-No. 1090
(2012) · Gao B.-C. 1996, RSE 58:257 · Allen R.G., Pereira L.S. 2009, Irrig. Sci. 28:17 · Minasny B., McBratney A.
2018, EJSS 69:39 · Zinta R. i in. 2022, Front. Plant Sci. 13:926214 · Boguszewska-Mańkowska D. i in. 2020,
Am. J. Potato Res. 97:54 · Zeng A. i in. 2023 (DLinear), AAAI · Rozporządzenie MRiRW z 11.04.2019 (progi KBW) ·
Ślusarczyk E. 1979 (WOD) · Poggio L. i in. 2021, SOIL 7:217 (SoilGrids 2.0) · Wagner W. i in. 1999, RSE 70:191
(detekcja zmian, SWI) · Bauer-Marschallinger B. i in. 2019, IEEE TGRS 57:520 (Sentinel-1 SSM) · Albergel C. i in.
2008, HESS 12:1323 (filtr wykładniczy) · Reichle R., Koster R. 2004, GRL 31:L19501 (dopasowanie CDF) ·
Vreugdenhil M. i in. 2018, Remote Sens. 10:1396 (VH/VV a roślinność) · Laluet P. i in. 2024, Agric. Water Manag.
293:108704 (asymilacja Sentinel-1 do FAO-56) · Lim B. i in. 2021, Int. J.
Forecast. 37:1748 (TFT) · Ke G. i in. 2017, NeurIPS (LightGBM) · Chen T., Guestrin C. 2016, KDD (XGBoost) ·
Prokhorenkova L. i in. 2018, NeurIPS (CatBoost) · Romano Y. i in. 2019, NeurIPS (CQR) · Gupta H.V. i in. 2009,
J. Hydrol. 377:80 (KGE) · Nash J.E., Sutcliffe J.V. 1970, J. Hydrol. 10:282 (NSE) · Hyndman R.J., Koehler A.B.
2006, Int. J. Forecast. 22:679 (MASE) · Svoboda M. i in. 2002, BAMS 83:1181 (USDM) · USDA-NRCS 2009, National
Engineering Handbook Part 630, rozdz. 7 „Hydrologic Soil Groups” · da Silva A.P., Kay B.D., Perfect E. 1994,
SSSAJ 58:1775 (LLWR) · Blanchy G. i in. 2023, SOIL 9:1–20 (praktyki a funkcje wodne gleby) · Ngo-Cong D. i in.
2021, SSSAJ (zagęszczenie a woda glebowa) · Niedźwiecki J., Wawer R. 2021, Poradnik dla rolników w zakresie
poprawy retencji wodnej gleb, IUNG-PIB · Rozporządzenie RM z 12.09.2012 w sprawie gleboznawczej klasyfikacji
gruntów (Dz.U. 2012 poz. 1246).
