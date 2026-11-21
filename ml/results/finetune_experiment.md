Nowe dane 2023-01-01 – 2024-12-31 (6 lokalizacji), test nowych danych 2025-01-01 – 2025-12-31; stare dane: 2020–2022 (lokalizacje spoza nowych danych).

| Wariant | Trenowane parametry | RMSE – nowe dane | RMSE – stare dane | Zapominanie | Pinball – nowe | Trening [s] |
|---|---|---|---|---|---|---|
| Model bazowy (bez douczania) | 0 | 0.0038 | 0.0043 | – | 0.00058 | – |
| Pełne douczanie bez ochrony | 722 886 | 0.0038 | 0.0043 | +0.3% | 0.00060 | 1 |
| Zamrożony koder + mieszanie 50% + L2-SP | 65 171 | 0.0038 | 0.0043 | +0.1% | 0.00059 | 2 |
| Tylko górne warstwy + mieszanie 50% | 25 411 | 0.0038 | 0.0043 | -0.0% | 0.00058 | 1 |
