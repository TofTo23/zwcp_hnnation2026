Profil `quick` · test 2023–2025: 129840 prognoz × 14 dni · CPU (8 rdzeni) · 2026-11-21T16:07

| Model | RMSE | MAPE [%] | MASE | NSE | KGE | Pinball | PICP (80 %) | MPIW | PICP po CQR | MPIW po CQR | Recall susza | F1 susza | Skill RMSE vs pers. | Trening [s] | Inferencja [ms/działkę] | Śr. ranga |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Hybryda: bilans wodny + LightGBM | **0.0080** | **1.21** | **1.47** | **0.995** | **0.993** | **0.00183** | 0.697 | 0.0144 | 0.805 | 0.0179 | 0.978 | 0.904 | 65.7 % | 52 | 3.53 | 2.2 |
| Hybryda: bilans wodny + CatBoost | 0.0081 | 1.22 | 1.49 | 0.994 | 0.992 | 0.00186 | 0.678 | 0.0137 | **0.799** | 0.0178 | 0.978 | 0.904 | 65.3 % | 141 | 4.56 | 3.1 |
| CatBoost (samodzielny) | 0.0081 | 1.23 | 1.49 | 0.994 | 0.993 | 0.00187 | 0.687 | 0.0141 | 0.796 | 0.0178 | 0.978 | 0.907 | 65.2 % | 116 | 2.77 | 3.4 |
| LightGBM (samodzielny) | 0.0082 | 1.24 | 1.51 | 0.995 | 0.992 | 0.00185 | 0.707 | 0.0149 | 0.802 | 0.0180 | 0.976 | 0.904 | 64.6 % | 35 | 1.55 | 4.0 |
| Temporal Fusion Transformer | 0.0088 | 1.33 | 1.63 | 0.993 | 0.990 | 0.00207 | 0.727 | 0.0161 | 0.794 | 0.0192 | **0.979** | 0.898 | 62.2 % | 1447 | 21.61 | 5.2 |
| XGBoost (samodzielny) | 0.0084 | 1.26 | 1.53 | 0.994 | 0.992 | 0.00188 | 0.676 | **0.0135** | 0.803 | **0.0177** | 0.977 | 0.901 | 64.1 % | 111 | 5.19 | 5.6 |
| DLinear + LSTM + atencja (wagi produkcyjne) | 0.0092 | 1.37 | 1.71 | 0.991 | 0.986 | 0.00208 | 0.713 | 0.0174 | 0.810 | 0.0210 | 0.973 | **0.925** | 60.4 % | – | 5.87 | 6.0 |
| Bilans wodny FAO-56 (asymilacja stanu) | 0.0215 | 3.19 | 3.81 | 0.951 | 0.971 | 0.00482 | **0.829** | 0.0479 | 0.829 | 0.0479 | 0.817 | 0.801 | 7.6 % | 1 | 0.66 | 8.1 |
| DLinear + LSTM + atencja (ponowny trening) | 0.0142 | 2.16 | 2.72 | 0.983 | 0.980 | 0.00354 | 0.599 | 0.0213 | 0.806 | 0.0334 | 0.964 | 0.844 | 39.0 % | 235 | 4.32 | 8.2 |
| Persystencja (bazowy) | 0.0233 | 3.53 | 4.21 | 0.942 | 0.971 | 0.00523 | 0.836 | 0.0536 | 0.836 | 0.0536 | 0.783 | 0.779 | 0.0 % | 0 | 0.00 | 9.1 |

**Test znaków po lokalizacjach** – na ilu z 120 punktów „Hybryda: bilans wodny + LightGBM” ma niższe RMSE (p: dwustronny test znaków): Hybryda: bilans wodny + CatBoost: 80/120 (p = 0.00033); CatBoost (samodzielny): 84/120 (p = 1.4e-05); LightGBM (samodzielny): 95/120 (p = 8.4e-11); XGBoost (samodzielny): 94/120 (p = 3.1e-10); DLinear + LSTM + atencja (wagi produkcyjne): 95/120 (p = 8.4e-11); Bilans wodny FAO-56 (asymilacja stanu): 118/120 (p = 1.1e-32); Persystencja (bazowy): 120/120 (p = 1.5e-36).

Pogrubienie = najlepsza wartość w kolumnie (PICP: najbliżej nominalnych 0,80). Śr. ranga liczona z RMSE, MAPE, MASE, NSE, KGE, Pinball, |PICP−0,8|, Recall i F1. PICP/MPIW po CQR: przedział 80 % po kalibracji konforemnej na walidacji 2020–2022 (Romano i in. 2019), ta sama procedura dla każdego modelu.
Klasa „wysokie ryzyko suszy”: wilgotność < 20. percentyl wieloletni dla dnia roku (częstość w teście 16.7 %).