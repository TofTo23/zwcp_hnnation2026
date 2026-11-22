# Model AI – prognoza wilgotności gleby

Produkcyjny model, douczanie i porównanie 9 podejść. Skrót: [README](../README.md).

## Model produkcyjny i douczanie

**Model produkcyjny: Temporal Fusion Transformer** (Lim i in. 2021) – zwycięzca benchmarku z podrozdziału
[poniżej](#porównanie-podejść-predykcyjnych-benchmark): sieci selekcji zmiennych, koder statyczny (kategoria gleby,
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

## Porównanie podejść predykcyjnych (benchmark)

Wszystkie podejścia liczone na **identycznych** danych, podziale, wejściach i horyzoncie: 120 punktów rolniczych,
prognoza GWETROOT na 1–14 dni, trening 2005–2019, walidacja 2020–2022 (wczesne zatrzymanie, kalibracja
przedziałów), test 2023–2025 = **129 840 prognoz × 14 dni** (każdy dzień wydania, każdy punkt).
Kod: [`ml/benchmark.py`](../ml/benchmark.py), TFT: [`ml/tft.py`](../ml/tft.py), wyniki:
[`ml/results/benchmark_full.md`](../ml/results/benchmark_full.md) (+ `.json` z RMSE wg horyzontu i lokalizacji).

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
działki na CPU. Pełna tabela z rangami: [`ml/results/benchmark_full.md`](../ml/results/benchmark_full.md).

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

Wcześniejszy przebieg skrócony (CPU, mniej danych i epok): [`ml/results/benchmark_quick.md`](../ml/results/benchmark_quick.md).

Jak czytać metryki: MASE > 1 jest oczekiwane, bo skalą jest błąd prognozy naiwnej na **1 dzień**, a horyzont
sięga 14 dni (persystencja: 4,21). NSE i KGE są wysokie dla wszystkich modeli, bo wilgotność gleby ma silną
sezonowość i bezwładność, więc słabo różnicują modele – lepiej różnicuje RMSE/skill. Recall ≈ 0,97 wynika z tego,
że susza glebowa trwa tygodniami, a stan bieżący jest znany; modele różnią się głównie precyzją. W teście przyszła
pogoda = obserwowana (idealna prognoza) dla wszystkich modeli; w działaniu błąd prognozy Open-Meteo zwiększa
niepewność jednakowo. Cel to reanaliza MERRA-2, nie pomiar in situ.

**Uruchomienie benchmarku**: Google Colab Pro – [`ml/benchmark_colab.ipynb`](../ml/benchmark_colab.ipynb); własna karta
NVIDIA – `python ml/benchmark.py --profile full --device auto` (Linux) lub `ml\run_benchmark_gpu.ps1` (Windows);
lokalnie na CPU – `python ml/benchmark.py --profile quick` (ok. 40 min). Na podstawie benchmarku
modelem produkcyjnym jest TFT (trening produkcyjny, eksport ONNX i douczanie – sekcja wyżej).
