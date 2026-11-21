# Przegląd literatury 2021–2026: gleba, woda, predykcja – co zmienić w HydroPlon

Cel: znaleźć aktualne wyniki badań, które **poprawią prognozę wilgotności i zalecenia** aplikacji – zwłaszcza
jakość gleby, jej zagęszczenie („twardość”), retencję wody i fenologię upraw. Przy każdej pracy: co z niej
wynika i co konkretnie zmieniamy. Liczby pochodzą z abstraktów; przed cytowaniem w raporcie sprawdzić pełny tekst.

## 1. Właściwości wodne gleby (retencja, jakość gleby)

| Publikacja | Najważniejszy wynik | Co zmieniamy w HydroPlon |
|---|---|---|
| Tóth B. i in. 2015/2017 – europejskie PTF i baza **EU-SoilHydroGrids** ([ESDAC](https://esdac.jrc.ec.europa.eu/node/49322), [PTF](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4386477/)); Szabó B. i in. 2021/2024 – **EUPTFv2** i katalog danych glebowych dla Europy ([SOIL 10:587](https://soil.copernicus.org/articles/10/587/2024/soil-10-587-2024.pdf)) | Pojemność polowa, punkt więdnięcia, Ks i parametry van Genuchtena dla 7 głębokości do 2 m, rozdzielczość 250 m; funkcje uczone na danych z 18 krajów UE (EU-HYDI), wejścia: uziarnienie, C org., gęstość, pH | Zastąpić SoilGrids 1 km + Saxton–Rawls bazą **EU-SoilHydroGrids 250 m** (wycinek dla Polski, jak obecny SoilGrids): TAW z FC–WP na głębokościach strefy korzeniowej danej uprawy. Te same wartości jako cechy statyczne w hybrydzie bilans + LightGBM |
| Minasny B., McBratney A. 2018 (EJSS 69:39) i późniejsze potwierdzenia ([AGRIS](https://agris.fao.org/search/en/records/65df2f3a63b8185d9cab777b)) | Wzrost C org. o 10 g/kg podnosi dostępną wodę tylko o ok. 0,7–2 mm na 100 mm gleby | Rekomendacje „zwiększ materię organiczną” podawać z **realistycznym efektem w mm** (np. +2–6 mm w 30 cm), żeby nie obiecywać zbyt wiele |
| Blanchy G. i in. 2023 – synteza 34 metaanaliz dla rolnictwa europejskiego ([SOIL 9:1](https://soil.copernicus.org/articles/9/1/2023/)) | Nawozy organiczne i ciągła okrywa roślinna wyraźnie poprawiają regulację wody (głównie przez dopływ węgla); efekt uproszczonej uprawy niejednoznaczny – ruch maszyn zwiększa gęstość gleby | Kolejność rekomendacji retencyjnych: okrywa / międzyplony i materia organiczna przed uprawą bezorkową; przy bezorkowej – ostrzeżenie o zagęszczeniu |
| Bonitacja i kompleksy przydatności rolniczej (IUNG-PIB, [poradnik retencji](https://iung.pl/dotacja_celowa/dc_2021/publikacje/poradnik_retencja_wodna.pdf)) | Gleby lekkie piaszczyste zatrzymują bardzo niewiele wody, gliny i iły – dużo (w tekście poradnika jakościowo; liczby „2,5×” nie znaleźliśmy – ilościowo: środki przedziałów WOD IUNG kat. I i IV różnią się 2,3×, 99 vs 231 mm); kompleksy opisują też warunki wodne (np. kompleksy „mokre”) | **Klasę bonitacyjną już pobieramy z EGiB (kody klasoużytków, np. RIVb)** – użyć jej jako szczegółowej (działkowej) poprawki TAW i podatności na suszę, ważonej z mapą IUNG; pokazać rolnikowi „klasa IVb – średnia retencja” |

## 2. Zagęszczenie i „twardość” gleby

| Publikacja | Najważniejszy wynik | Co zmieniamy |
|---|---|---|
| Saxton K.E., Rawls W.J. 2006 (SSSAJ 70:1569) – **współczynnik gęstości DF 0,9–1,3** | Ta sama PTF, której używamy, ma wbudowaną korektę gęstości dla gleb zagęszczonych lub spulchnionych | Najtańsza zmiana: pole „gleba zagęszczona” (koleiny, uwrocia, podeszwa płużna) → DF 1,1–1,2 → mniejsze TAW i Ks, wyższy CN (więcej spływu) w bilansie |
| Ngo-Cong D. i in. 2021 (SSSAJ) – model wpływu zagęszczenia na wodę glebową ([PDF](https://research.usq.edu.au/download/1f0e1fd10fa645da9af99d5d041ebd6febfc40e011f23e284c37b3f3ad716df2/1307720/Soil%20Science%20Soc%20of%20Amer%20J%20-%202021%20-%20Ngo%E2%80%90Cong%20-%20A%20modeling%20framework%20to%20quantify%20the%20effects%20of%20compaction%20on%20soil%20water.pdf)) | Wzrost gęstości o 10–20 % zmniejsza pojemność wodną o 3–49 %, zależnie od gleby | Zakres efektu do analizy wrażliwości w raporcie („przy zagęszczeniu TAW spada o …”) |
| Boeno D. i in. 2024 – 2479 pomiarów, gleby Brazylii ([Sustainability 16:6951](https://www.mdpi.com/2071-1050/16/16/6951)) | Uziarnienie maskuje wpływ gęstości na dostępną wodę; wiele PTF w ogóle pomija gęstość | Gęstość jako osobne wejście (EU-SoilHydroGrids ją uwzględnia) zamiast samej tekstury |
| Least Limiting Water Range (da Silva i in. 1994; prace 2023–2024, np. [Acta Sci. Agron. 2024](https://doaj.org/article/569221726a8847a9a02723fdfb8cccf7)) | Zakres wilgotności ograniczony jednocześnie przez dostępność wody, napowietrzenie i opór penetracji (próg ok. 2 MPa); zagęszczenie go zwęża | W raporcie dla gleb ciężkich i zagęszczonych: „gleba za sucha **dla korzeni** jeszcze przed punktem więdnięcia” – wcześniejszy próg stresu (wyższe p w FAO-56) |
| Blanchy G. i in. 2023 (HESS) – metabaza pomiarów infiltrometrem tarczowym (OTIM) | Zagęszczenie, uprawa i użytkowanie zmieniają przewodnictwo bliskie nasycenia tak samo mocno jak właściwości gleby | Spływ powierzchniowy (SCS-CN) korygować dla zagęszczenia, nie tylko dla tekstury |

## 3. Satelity: wilgotność gleby, ewapotranspiracja, fenologia

| Publikacja | Najważniejszy wynik | Co zmieniamy |
|---|---|---|
| Laluet P. i in. 2024 (Agric. Water Manag. 293:108704, [IDEAS](https://ideas.repec.org/a/eee/agiwat/v293y2024ics0378377424000398.html)) | Asymilacja wilgotności z Sentinel-1 (15 m) do bilansu FAO-56 filtrem cząsteczkowym: błąd nawodnień 6,7 mm/tydzień zamiast 8,8 dla samego FAO-56 | **Asymilacja wilgotności z Sentinel-1** do naszego bilansu (start z obserwowanego stanu działki, tak jak w hybrydzie robimy to z GWETROOT) – największy spodziewany zysk dla działek bez czujników |
| Copernicus CLMS **SSM 1 km** (Sentinel-1) i Soil Water Index; Madelon R. i in. 2023 ([HESS 27:1221](https://hess.copernicus.org/articles/27/1221/2023/)) | Najwyższa zgodność produktów 1 km z danymi wysokiej rozdzielczości nad gruntami ornymi; produkt dzienny, gubi krótkie epizody | Gotowe, darmowe dane do asymilacji i jako cecha GBM (SWI = wilgotność strefy korzeniowej) – szybsze do wdrożenia niż własne przetwarzanie Sentinel-1 |
| Wielomodalne uczenie maszynowe S1 + S2 + ERA5 dla Europy, 10 m (preprint 2026, [arXiv 2602.18083](https://arxiv.org/abs/2602.18083)) | Indeksy spektralne + modele drzewiaste są praktyczną, tanią metodą wilgotności na poziomie pola; walidacja na 113 stacjach ISMN | Potwierdza kierunek „GBM + cechy satelitarne”; dodać VV/VH Sentinel-1 i NDMI jako cechy |
| Dane NDVI → Kc: Agric. Water Manag. 2023 (Yuma, 13 stacji eddy covariance, [DOAJ](https://doaj.org/article/0c7c1854261a42e1bfdf76890ae27797)); Nagy A. i in. 2024, kukurydza ([Plants 13:1212](https://real.mtak.hu/204745/1/plants-13-01212.pdf)) | Kc z NDVI Sentinel-2 zgodny z pomiarami ET w granicach 1–14 %; dla kukurydzy r = 0,89 | Kc z NDVI zamiast tabelarycznego, gdy jest bezchmurna scena (mamy NDVI w raporcie – wpiąć w bilans) |
| Fenologia z Sentinel-1/2 (JRC, d'Andrimont / Meroni i in. 2021, [RSE](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7841528/)); Copernicus **HR-VPP** 10 m; progi NDVI 2024 (±10 dni, [Remote Sens. 16:3183](https://mdpi-res.com/d_attachment/remotesensing/remotesensing-16-03183/article_deploy/remotesensing-16-03183.pdf)) | Początek sezonu z S1 i S2 skorelowany (r 0,78 zboża ozime); fazy pszenicy, kukurydzy i buraka z dokładnością ok. ±10 dni | Fazy rozwoju z satelity (start sezonu HR-VPP / własna krzywa NDVI) zamiast kalendarza i sumy temperatur – lepsze Kc i Ky w danej fazie |

## 4. Woda gruntowa i melioracje (warunki polskie)

| Publikacja | Najważniejszy wynik | Co zmieniamy |
|---|---|---|
| Gao X. i in. 2017 ([Sci. Rep. 7:43122](https://www.nature.com/articles/srep43122)); AWM 2023 (słonecznik, [DOAJ](https://doaj.org/article/845db26c818f42c9b4d0e60c32d2a83f)) | Podsiąk kapilarny pokrywa ok. 41 % ET przy wodzie gruntowej na 1 m i ok. 6 % na 2 m | Człon **podsiąku kapilarnego** w bilansie dla gleb organicznych i dolin (głębokość do wody: Mapa hydrogeologiczna PIG-PIB, WMS); bez niego FAO-56 przeszacowuje potrzeby nawadniania na takich działkach |
| Kęsicka B. i in. 2023 ([Appl. Sci. 13:9077](https://mdpi.com/2076-3417/13/16/9077/htm)); Sojka M. i in. 2020 ([Agronomy](https://doaj.org/article/f7d5e6d85d3643c3aa4d166d2596b578)) | Regulowany odpływ na zdrenowanych polach Wielkopolski podnosi zwierciadło wody i ogranicza straty biogenów także w scenariuszach klimatycznych | Rekomendacja „regulowany odpływ / zastawki” dla działek z drenowaniem (warstwa urządzeń melioracyjnych, gdy dostępna), z opisem efektu |
| Polski System Monitoringu Suszy Rolniczej ([UNCCD](https://www.unccd.int/land-and-life/drought/toolbox/report-on-agricultural-drought-monitoring-system-adms-poland)) | KBW + kategorie gleb na poziomie gmin; w 2023 r. straty plonów rzędu ≥ 20 % w regionach suszy | Już zintegrowane (KBW); dodać porównanie naszej oceny z komunikatem SMSR dla gminy jako walidację w raporcie |

## 5. Rośliny: wrażliwość na suszę w fazach rozwoju

| Publikacja | Najważniejszy wynik | Co zmieniamy |
|---|---|---|
| Li S. i in. 2023 – czas trwania niedoboru wody a ziemniak ([AGRIS](https://agris.fao.org/search/en/records/67598043c7a957febdf95837)) | Każdy dzień niedoboru to ok. 3,1 % plonu w fazie wegetatywnej i 3,4 % w fazie tuberyzacji | Dla ziemniaka liczyć straty **od długości okresu stresu** (dni z Ks < 1), nie tylko z sezonowego Ky |
| Badania 2024–2026 nad deficytowym nawadnianiem ziemniaka ([Springer 2024](https://link.springer.com/article/10.1007/s12230-024-09948-4), [PMC 2025](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12157756/)) | Najbardziej wrażliwe: zawiązywanie i przyrost bulw; wschody i dojrzewanie znoszą stres lepiej | Doprecyzowanie: **nie „młode ziemniaki”, tylko zawiązywanie bulw** wymaga najwięcej uwagi – w aplikacji priorytet nawadniania w tej fazie (wyższy Ky fazowy) |
| Basche A., DeLonge M. 2019 ([PLOS ONE](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6752860/)); metaanaliza międzyplonów (abstrakt 2025) | Międzyplony / rośliny wieloletnie: infiltracja +44–59 %; uprawa bezorkowa bez istotnego efektu, chyba że w klimacie wilgotnym i z resztkami pożniwnymi | Liczbowe uzasadnienie rekomendacji retencyjnych w raporcie (np. „międzyplon: infiltracja ok. +45–60 %”) |

## 6. Modele predykcyjne

| Publikacja | Najważniejszy wynik | Co zmieniamy |
|---|---|---|
| Geng Y. i in. 2024 – LSTM z członem fizycznym (bilans wody i energii) ([Front. For. Glob. Change](https://doi.org/10.3389/ffgc.2024.1353011)); Xi, Zhuang, Liu 2025/2026 – fizycznie prowadzone uczenie głębokie ([JGR-MLC](https://www.eaps.purdue.edu/ebdl/docs/pdfs/Xi2025JGRML.pdf)) | Modele łączące bilans wodny z ML są dokładniejsze i bardziej spójne fizycznie niż czysto procesowe lub czysto danych | Zgodne z wyborem z benchmarku (hybryda bilans wodny + LightGBM); kolejny krok: kara za łamanie bilansu (niemożliwy wzrost wilgotności bez opadu) |
| Porównanie XGBoost / LightGBM / CatBoost dla suszy rolniczej w USA 2000–2020 ([Clim. Dyn. 2025](https://link.springer.com/10.1007/s00382-025-07720-w)) | Gradient boosting dobrze przewiduje suszę glebową przy umiarkowanej liczbie danych | Potwierdza wynik naszego benchmarku (GBM ≥ TFT przy 120 szeregach) |

## Plan zmian (priorytet: zysk dla rolnika / nakład pracy)

| # | Zmiana | Dane | Zysk | Nakład |
|---|---|---|---|---|
| 1 | ✅ **Wdrożone**: zagęszczenie gleby – pole w „Zaawansowanych opcjach analizy” (brak / umiarkowane / silne) + DF Saxton–Rawls 1,1/1,2 (mniejsze TAW i Ks) + grupa hydrologiczna gorsza o ½ / 1 (NEH-630 rozdz. 7) + p niższe o 0,05/0,10 (LLWR) + rekomendacja agrotechniczna – README pkt 6 | brak nowych – wejście rolnika | ocena „twardości” gleby wprost w zaleceniach | mały |
| 2 | ✅ **Wdrożone**: klasa bonitacyjna z EGiB (KIEG) jako poprawka retencji działki w granicach przedziału kategorii IUNG; klasa na karcie działki i w raporcie – README pkt 6 | już pobierane (KIEG) | szczegółowość działkowa zamiast 1 km | mały |
| 3 | Realistyczne efekty praktyk retencyjnych w mm i % (międzyplony, materia organiczna, regulowany odpływ) | literatura powyżej | wiarygodność rekomendacji | mały |
| 4 | EU-SoilHydroGrids 250 m (FC, WP, Ks, 7 głębokości) zamiast SoilGrids 1 km + PTF | ESDAC (rejestracja, wycinek PL) | dokładniejsze TAW i spływ; nowe cechy dla hybrydy | średni |
| 5 | ✅ **Wdrożone**: asymilacja wilgotności z Sentinel-1 (RTC 10 m, detekcja zmian, SWI, kontrola jakości) do bilansu – README pkt 6 | Planetary Computer (bez konta) | start bilansu z obserwowanego stanu działki | średni |
| 6 | Fazy rozwoju i Kc z Sentinel-2 (HR-VPP / krzywa NDVI) | Sentinel-2 (już pobierane), HR-VPP | trafniejsze zapotrzebowanie w fazach krytycznych (np. tuberyzacja) | średni |
| 7 | Podsiąk kapilarny dla dolin i gleb organicznych | Mapa hydrogeologiczna PIG-PIB | mniej fałszywych zaleceń nawadniania na glebach z płytką wodą | średni |
| 8 | Straty plonu ziemniaka od długości stresu (3,1–3,4 % na dzień) | literatura | lepsza ekonomia nawadniania | mały |

## Źródła

Linki do wszystkich prac są w tabelach powyżej. Pełne opisy bibliograficzne prac już cytowanych w README
(FAO-56, Saxton–Rawls 2006, Minasny i McBratney 2018, KBW) – w sekcji „Bibliografia” README.
