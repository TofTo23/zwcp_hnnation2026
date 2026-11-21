Profil `full` · test 2023–2025: 129840 prognoz × 14 dni · GPU NVIDIA GeForce RTX 5060 Ti · 2026-11-21T16:42

| Model | RMSE | MAPE [%] | MASE | NSE | KGE | Pinball | PICP (80 %) | MPIW | PICP po CQR | MPIW po CQR | Recall susza | F1 susza | Skill RMSE vs pers. | Trening [s] | Inferencja [ms/działkę] | Śr. ranga |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Temporal Fusion Transformer | **0.0042** | **0.55** | **0.67** | **0.998** | **0.998** | **0.00081** | 0.839 | **0.0082** | 0.803 | **0.0080** | **0.997** | 0.914 | 82.1 % | 940 | 1.84 | 1.3 |
| Hybryda: bilans wodny + CatBoost | 0.0064 | 0.97 | 1.19 | 0.996 | 0.995 | 0.00145 | 0.721 | 0.0122 | **0.801** | 0.0143 | 0.989 | 0.913 | 72.6 % | 347 | 0.70 | 3.6 |
| CatBoost (samodzielny) | 0.0064 | 0.99 | 1.20 | 0.996 | 0.996 | 0.00146 | 0.728 | 0.0125 | 0.803 | 0.0146 | 0.990 | 0.914 | 72.3 % | 274 | 0.51 | 3.8 |
| Hybryda: bilans wodny + LightGBM | 0.0064 | 0.98 | 1.19 | 0.996 | 0.994 | 0.00146 | 0.725 | 0.0126 | 0.804 | 0.0147 | 0.989 | 0.913 | 72.4 % | 1815 | 1.99 | 4.1 |
| LightGBM (samodzielny) | 0.0065 | 0.99 | 1.21 | 0.996 | 0.996 | 0.00148 | 0.724 | 0.0126 | 0.803 | 0.0148 | 0.989 | 0.913 | 72.1 % | 1602 | 1.53 | 4.8 |
| XGBoost (samodzielny) | 0.0067 | 1.02 | 1.24 | 0.996 | 0.996 | 0.00151 | 0.714 | 0.0123 | 0.803 | 0.0148 | 0.987 | 0.912 | 71.2 % | 70 | 7.83 | 6.0 |
| DLinear + LSTM + atencja (wagi produkcyjne) | 0.0092 | 1.37 | 1.71 | 0.991 | 0.986 | 0.00208 | 0.714 | 0.0174 | 0.807 | 0.0209 | 0.974 | **0.925** | 60.4 % | – | 0.57 | 7.0 |
| DLinear + LSTM + atencja (ponowny trening) | 0.0098 | 1.34 | 1.72 | 0.990 | 0.992 | 0.00212 | 0.737 | 0.0173 | 0.799 | 0.0199 | 0.985 | 0.910 | 58.1 % | 56 | 0.57 | 7.2 |
| Bilans wodny FAO-56 (asymilacja stanu) | 0.0215 | 3.19 | 3.81 | 0.951 | 0.971 | 0.00482 | **0.818** | 0.0463 | 0.818 | 0.0463 | 0.817 | 0.801 | 7.6 % | 0 | 0.11 | 8.1 |
| Persystencja (bazowy) | 0.0233 | 3.53 | 4.21 | 0.942 | 0.971 | 0.00522 | 0.823 | 0.0514 | 0.823 | 0.0514 | 0.783 | 0.779 | 0.0 % | 0 | 0.00 | 9.1 |

**Test znaków po lokalizacjach** – na ilu z 120 punktów „Temporal Fusion Transformer” ma niższe RMSE (p: dwustronny test znaków): Hybryda: bilans wodny + CatBoost: 120/120 (p = 1.5e-36); CatBoost (samodzielny): 120/120 (p = 1.5e-36); Hybryda: bilans wodny + LightGBM: 120/120 (p = 1.5e-36); LightGBM (samodzielny): 120/120 (p = 1.5e-36); XGBoost (samodzielny): 120/120 (p = 1.5e-36); DLinear + LSTM + atencja (wagi produkcyjne): 120/120 (p = 1.5e-36); DLinear + LSTM + atencja (ponowny trening): 120/120 (p = 1.5e-36); Bilans wodny FAO-56 (asymilacja stanu): 120/120 (p = 1.5e-36); Persystencja (bazowy): 120/120 (p = 1.5e-36).

Pogrubienie = najlepsza wartość w kolumnie (PICP: najbliżej nominalnych 0,80). Śr. ranga liczona z RMSE, MAPE, MASE, NSE, KGE, Pinball, |PICP−0,8|, Recall i F1. PICP/MPIW po CQR: przedział 80 % po kalibracji konforemnej na walidacji 2020–2022 (Romano i in. 2019), ta sama procedura dla każdego modelu.
Klasa „wysokie ryzyko suszy”: wilgotność < 20. percentyl wieloletni dla dnia roku (częstość w teście 16.7 %).