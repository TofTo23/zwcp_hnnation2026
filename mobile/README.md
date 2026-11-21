# HydroPlon Mobilny (Flutter)

Aplikacja mobilna dla rolnikow w technologii Flutter, umozliwiajaca blyskawiczny podglad bilansu wodnego gleby, warunkow agrometeorologicznych oraz zaleconych dawek nawadniania wprost na polu.

## Szybka konfiguracja kodem QR

Rolnik nie musi recznie wpisywac dlugich numerow identyfikacyjnych dzialek (np. `141201_1.0001.273/12`):
1. Na stronie internetowej HydroPlon wybiera dzialke i uprawe.
2. W oknie zalecenia klika przycisk **"Aplikacja mobilna (QR)"**.
3. W aplikacji mobilnej wybiera **"Zeskanuj kod QR dzialki"** i kieruje aparat na ekran monitora.
4. Aplikacja w ulamku sekundy paruje pole, pobiera bilans wodny FAO-56 oraz prognoze pogody i zapisuje konfiguracje offline.

## Funkcje aplikacji

- **Karta Pogody na Polu (Agrotech)**:
  - Aktualna temperatura oraz temperatura gleby w strefie korzeniowej.
  - Wilgotnosc wzgledna powietrza oraz predkosc wiatru (optymalizacja zabiegow nawadniania).
  - Opad prognozowany na 3 dni oraz luk pozycji slonca z dobowym parowaniem wskaźnikowym ET0.
- **Menzurki Wilgotnosci Gleby (3D Cylinders)**:
  - Trzy cylindryczne wskazniki pojemnosci RAW wzorowane na koncepcji Agrotech Farmer App:
    - Stres (< 40%) - czerwony stan ostrzegawczy.
    - Optimum (40-70%) - bezpieczna strefa szmaragdowa.
    - Zapas (> 70%) - pelne nasycenie gleby.
  - Wyrazna plakietka wskazujaca dokladny stan aktualnego pola.
- **Zalecenie i Narzedzia Podlewania (48h)**:
  - Jednoznaczna decyzja: Podlej dzis lub Poczekaj.
  - Dawka netto i brutto w milimetrach oraz metrach szesciennych na cala powierzchnie.
  - Tabela porownania wariantow: podlanie natychmiastowe vs odczekanie 48 godzin (z opcja symulacji ominiecia opadow).
  - 1-klikowe zapisanie wykonanego podlewania do dziennika pola.

## Uruchomienie aplikacji

```bash
cd mobile
flutter pub get
flutter run
```

Do zbudowania pliku instalacyjnego na Android:
```bash
flutter build apk --release
```
