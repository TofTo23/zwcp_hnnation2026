Profil `quick` · test 2023–2025: 129840 prognoz × 14 dni · CPU (8 rdzeni) · 2026-11-21T15:25

| Model | RMSE | MAPE [%] | MASE | NSE | KGE | Pinball | PICP (80 %) | MPIW | PICP po CQR | MPIW po CQR | Recall susza | F1 susza | Skill RMSE vs pers. | Trening [s] | Inferencja [ms/działkę] | Śr. ranga |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Hybryda: bilans wodny + LightGBM | **0.0080** | **1.21** | **1.47** | **0.995** | **0.993** | **0.00183** | 0.697 | 0.0144 | 0.805 | 0.0179 | 0.978 | 0.904 | 65.7 % | 35 | 2.14 | 1.8 |
| Hybryda: bilans wodny + CatBoost | 0.0081 | 1.22 | 1.49 | 0.994 | 0.992 | 0.00186 | 0.678 | 0.0137 | **0.799** | 0.0178 | **0.978** | 0.904 | 65.3 % | 119 | 2.74 | 2.7 |
| CatBoost (samodzielny) | 0.0081 | 1.23 | 1.49 | 0.994 | 0.993 | 0.00187 | 0.687 | 0.0141 | 0.796 | 0.0178 | 0.978 | **0.907** | 65.2 % | 92 | 2.11 | 3.0 |
| LightGBM (samodzielny) | 0.0082 | 1.24 | 1.51 | 0.995 | 0.992 | 0.00185 | 0.707 | 0.0149 | 0.802 | 0.0180 | 0.976 | 0.904 | 64.6 % | 27 | 2.72 | 3.6 |
| XGBoost (samodzielny) | 0.0084 | 1.26 | 1.53 | 0.994 | 0.992 | 0.00188 | 0.676 | **0.0135** | 0.803 | **0.0177** | 0.977 | 0.901 | 64.1 % | 100 | 6.43 | 5.1 |
| Bilans wodny FAO-56 (asymilacja stanu) | 0.0215 | 3.19 | 3.81 | 0.951 | 0.971 | 0.00482 | **0.829** | 0.0479 | 0.829 | 0.0479 | 0.817 | 0.801 | 7.6 % | 1 | 0.67 | 5.4 |
| Persystencja (bazowy) | 0.0233 | 3.53 | 4.21 | 0.942 | 0.971 | 0.00523 | 0.836 | 0.0536 | 0.836 | 0.0536 | 0.783 | 0.779 | 0.0 % | 0 | 0.00 | 6.4 |

Pogrubienie = najlepsza wartość w kolumnie (PICP: najbliżej nominalnych 0,80). Śr. ranga liczona z RMSE, MAPE, MASE, NSE, KGE, Pinball, |PICP−0,8|, Recall i F1. PICP/MPIW po CQR: przedział 80 % po kalibracji konforemnej na walidacji 2020–2022 (Romano i in. 2019), ta sama procedura dla każdego modelu.
Klasa „wysokie ryzyko suszy”: wilgotność < 20. percentyl wieloletni dla dnia roku (częstość w teście 16.7 %).