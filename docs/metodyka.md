# Metodyka HydroPlon

Szczegóły obliczeń stojących za wynikiem w aplikacji. Skrót: [README](../README.md).

## Metody obliczeń (zgodność z aktualną wiedzą)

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

## Jakość danych, aktualność i niepewność wyniku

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

## Weryfikacja wyników

- **Testy metod**: ET0 vs przykład FAO-56 (3,88 vs 3,9 mm/d); bilans – zamknięcie bilansu masy; KBW – progi
  i okresy 1:1 z tabeli SMSR; Saxton–Rawls z DF (równanie θ33‑DF, mniejsze TAW i Ks), CN po przesunięciu grupy
  (TR-55), parsowanie klasoużytków EGiB (R, Ps, Ł, VIz, symbole złożone) i zawężanie retencji w granicach IUNG.
- **Porównanie z danymi referencyjnymi**: KBW i ocena suszy vs komunikaty SMSR IUNG-PIB dla gminy; kategoria
  gleby vs mapa IUNG; NDVI/NDMI vs przeglądarka Copernicus Browser; stan wody vs hydro.imgw.pl.
- **Model AI**: metryki testowe 2023–2025 w `model_meta.json` i w raporcie (vs persystencja, pokrycie przedziału);
  porównanie 9 podejść na identycznym teście – [model_ai.md](model_ai.md), `ml/results/benchmark_*.md`.
- Każdy raport zawiera status, datę i wiek danych każdego źródła, ocenę jakości danych, przedział niepewności
  wyniku, braki danych, czynniki nieuwzględnione i listę ograniczeń (pełna lista w eksporcie JSON).
- Testy jednostkowe: `python -m pytest backend/tests -q` (27 testów, m.in. równania jakości danych i niepewności,
  kalendarz działań, dawki zależne od uprawy).

## Znane ograniczenia (pełna lista)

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
