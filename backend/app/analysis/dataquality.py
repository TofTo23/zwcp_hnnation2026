"""Data quality, freshness and uncertainty of the result – as in cyber-physical systems, every input stream carries
the time of its newest observation, its nominal accuracy and a quality score that decays with age.

For every source:
    age          Δt = analysis date − date of the newest data actually used               [days]
    freshness    f  = exp(−Δt / τ)        τ – characteristic time of change of the variable
    uncertainty  σ(Δt) = √(σ0² + (λ·Δt)²) σ0 – nominal accuracy, λ – drift per day (random walk,
                                           like process noise in a Kalman filter: older data → wider band)
    spatial      s  = exp(−d / L)         d – distance of the measurement from the parcel, L – correlation length
    quality      Q  = f · s · c           c – completeness (share of days / scenes available)        → 0–100 %

The water situation index (0–100) is a weighted mean of components; its standard uncertainty is
    σ_index = √( Σ wᵢ² σᵢ² + σ_struct² ),   σ_struct = std(component scores) / √n  (disagreement of methods)
and the report shows the 90 % range score ± 1.645 σ, rounded outwards to 5 points – no false precision.
Missing data are listed explicitly; nothing is filled in silently.
"""
from __future__ import annotations

import datetime as dt
import math

import numpy as np

COMP_NAMES = {"water_balance": "bilans wody FAO-56", "kbw": "klimatyczny bilans wodny", "spi90": "opady 90 dni (SPI)",
              "soil_moisture_model": "wilgotność gleby NASA POWER", "satellite": "wilgotność roślin Sentinel-2"}
POWER_LATENCY_DAYS = 4  # NASA POWER publishes daily data with a delay of a few days


def _f(x, d=0):
    return None if x is None else round(float(x), d)


def _q(age, tau, spatial=1.0, completeness=1.0):
    if age is None:
        return None
    return round(100 * math.exp(-max(age, 0) / tau) * spatial * completeness)


def _sigma(s0, lam, age):
    return math.sqrt(s0 ** 2 + (lam * max(age or 0, 0)) ** 2)


def _label(q):
    if q is None:
        return "brak danych"
    return "dobra" if q >= 80 else "umiarkowana" if q >= 50 else "niska"


def _last_day(dates, codes, D, wanted):
    for i in range(len(dates) - 1, -1, -1):
        if dates[i] <= D and int(codes[i]) in wanted:
            return dates[i]
    return None


def assess(*, D, today, dates, met, imgw_s, arch_meta, res, sat, s1_info, terr, iung, prof, bon, lu, situation,
           errors, recent, planting_given, compaction_level, ml) -> dict:
    codes = met["source"]["precip"]
    st = (imgw_s or {}).get("stations", {})
    p_st = st.get("precip") or []
    d_imgw = p_st[0]["distance_km"] if p_st else None
    last_imgw = _last_day(dates, codes, D, {1})
    # NASA POWER exists for every past day (it only fills gaps of the precipitation series), so its age is the
    # publication delay relative to the analysis date, not the last day it was used for precipitation
    power_ok = bool(res.get("power"))
    power_end = today - dt.timedelta(days=POWER_LATENCY_DAYS)
    last_power = (min(D, power_end) if power_ok else None)
    last_obs = max([d for d in (last_imgw, last_power) if d], default=None)
    age = lambda d: (D - d).days if d else None  # noqa: E731
    share_imgw = (met.get("shares_last_365d", {}).get("precip", {}) or {}).get("IMGW (pomiary stacyjne)", 0)

    lat = (sat or {}).get("latest") or {}
    s2_date = dt.date.fromisoformat(lat["date"]) if lat.get("date") else None
    s1l = (s1_info or {}).get("latest") or {}
    s1_date = dt.date.fromisoformat(s1l["date"]) if s1l.get("date") else None
    gauges = (res.get("hydro") or []) if recent else []
    g_date = None
    for g in gauges:
        try:
            gd = dt.date.fromisoformat(str(g.get("measured_at", ""))[:10])
            g_date = max(g_date, gd) if g_date else gd
        except ValueError:
            pass
    terr_src = (terr or {}).get("source", "")
    gugik_dem = "GUGiK" in terr_src

    def row(name, url, provides, data_date, age_days, accuracy, quality, status, note=None):
        return {"name": name, "url": url, "provides": provides, "data_date": data_date,
                "age_days": age_days, "accuracy": accuracy, "quality_pct": quality, "quality": _label(quality),
                "status": status, "note": note}

    err = lambda k: errors.get(k)  # noqa: E731
    sp_imgw = math.exp(-(d_imgw or 60) / 50)
    rows = [
        row("IMGW-PIB – pomiary meteorologiczne (archiwum dobowe)", "https://danepubliczne.imgw.pl",
            "opad, temperatura, wiatr, wilgotność → ET0", last_imgw.isoformat() if last_imgw else None, age(last_imgw),
            (f"opad ±0,1 mm (pomiar); reprezentatywność dla działki ±{10 + 0.5 * d_imgw:.0f}% "
             f"(najbliższy posterunek {d_imgw:.0f} km)" if d_imgw is not None else "brak posterunku w promieniu 60 km"),
            _q(age(last_imgw), 30, sp_imgw, min(1.0, share_imgw / 0.9) if share_imgw else 0.0) if last_imgw else None,
            "ok" if last_imgw else "brak danych",
            f"archiwum pobrane {str(arch_meta.get('downloaded_at', '?'))[:10]}, publikowane z opóźnieniem 1–5 miesięcy; "
            f"pomiary IMGW w {share_imgw * 100:.0f}% dni ostatniego roku"),
        row("NASA POWER (reanaliza MERRA-2)", "https://power.larc.nasa.gov",
            "uzupełnienie opadu i ET0, wilgotność strefy korzeniowej", last_power.isoformat() if last_power else None,
            age(last_power), "siatka ok. 50 km; opad z reanalizy ±30–50% dziennie",
            _q(age(last_power), 30, 0.6) if last_power else None,
            "ok" if res.get("power") else f"brak danych ({err('NASA POWER') or 'brak odpowiedzi'})"),
        row("Open-Meteo – prognoza pogody (ECMWF, ICON)", "https://open-meteo.com",
            "opad i ET0 na 14 dni naprzód", today.isoformat() if recent and res.get("om") else None,
            0 if recent and res.get("om") else None,
            "błąd prognozy rośnie z wyprzedzeniem: σ(k) = σ₀·(1 + 0,15·k), k – dzień prognozy",
            _q(0, 3) if recent and res.get("om") else None,
            ("ok" if res.get("om") else f"brak danych ({err('Open-Meteo') or 'brak odpowiedzi'})") if recent
            else "nie dotyczy (analiza archiwalna – użyto obserwacji)"),
        row("IMGW-PIB – wodowskazy i ostrzeżenia (API)", "https://danepubliczne.imgw.pl/api/data/hydro",
            "stan wody w rzekach, ostrzeżenia o suszy hydrologicznej", g_date.isoformat() if g_date else None,
            (today - g_date).days if g_date else None, "stan wody ±1 cm; wodowskaz reprezentuje zlewnię, nie działkę",
            _q((today - g_date).days, 2) if g_date else None,
            ("ok" if gauges else "brak wodowskazu w pobliżu") if recent else "nie dotyczy (analiza archiwalna)"),
        row("Copernicus Sentinel-2 L2A (NDVI, NDMI)", "https://earth-search.aws.element84.com",
            "stan łanu i uwodnienie roślin", s2_date.isoformat() if s2_date else None, age(s2_date),
            "NDMI ±0,05; tylko bez chmur, piksel 20 m", _q(age(s2_date), 10) if s2_date else None,
            "ok" if s2_date else "brak bezchmurnego zdjęcia"),
        row("Copernicus Sentinel-1 RTC (radar)", "https://planetarycomputer.microsoft.com",
            "wilgotność wierzchniej warstwy gleby przez chmury", s1_date.isoformat() if s1_date else None,
            age(s1_date), "wilgotność 0–5 cm ±15–20% skali sucho–mokro; zakłóca ją roślinność i uprawa",
            _q(age(s1_date), 12, 1.0, 1.0 if (s1_info or {}).get("used_in_balance") else 0.6) if s1_date else None,
            "ok" if s1_date else "brak przelotu"),
        row("IUNG-PIB – kategorie gleb (mapa glebowo-rolnicza)", "https://susza.iung.pulawy.pl",
            "retencja gleby, progi suszy KBW", "2024 (warstwa katgl_landuse2024)", None,
            "woda użyteczna ±20–30 mm w 0–100 cm", 75 if iung else None,
            "ok" if iung else "brak danych", "mapa zmienia się powoli – wiek nie obniża jakości"),
        row("ISRIC SoilGrids 2.0", "https://soilgrids.org", "uziarnienie i węgiel organiczny w profilu",
            "2020 (wersja 2.0)", None, "rozdzielczość 1 km (lokalna kopia); uziarnienie ±10 pkt %",
            50 if res.get("soilgrids") else None, "ok" if res.get("soilgrids") else "brak danych"),
        row("GUGiK – numeryczny model terenu" if gugik_dem else "Copernicus DEM GLO-30",
            "https://www.geoportal.gov.pl" if gugik_dem else "https://spacedata.copernicus.eu",
            "spadki, zagłębienia, spływ", "2018–2023 (lotniczy skaning laserowy)" if gugik_dem else "2011–2015 (TanDEM-X)",
            None, "wysokość ±0,15 m, siatka 1–5 m" if gugik_dem else "wysokość ±2–4 m, siatka 30 m, zawiera roślinność",
            90 if gugik_dem else 55 if terr else None, "ok" if terr else "brak danych"),
        row("GUGiK ULDK – granice działki", "https://uldk.gugik.gov.pl", "geometria działki", today.isoformat(), 0,
            "granice z ewidencji gruntów (dokładność ewidencji)", 95, "ok"),
        row("GUGiK KIEG – użytki i klasy bonitacyjne (EGiB)", "https://integracja.gugik.gov.pl",
            "czy działka jest rolna, klasa gleby", today.isoformat() if (lu or {}).get("source", "").startswith("EGiB") else None,
            0 if (lu or {}).get("source", "").startswith("EGiB") else None,
            "klasyfikacja gleboznawcza bywa sprzed kilkudziesięciu lat; brak powierzchni konturów",
            60 if (bon or {}).get("classes") else None,
            "ok" if (bon or {}).get("classes") else f"brak danych ({(bon or {}).get('reason') or 'brak odpowiedzi'})"),
        row("Progi suszy KBW – Rozporządzenie MRiRW z 11.04.2019", "https://susza.iung.pulawy.pl",
            "ocena suszy rolniczej wg metodyki krajowej", "2019-04-11", None, "akt prawny", 100, "ok"),
    ]
    if ml:
        rows.append(row("Model AI HydroPlon (TFT, ONNX)", "", "prognoza wilgotności strefy korzeniowej na 14 dni",
                        "dane treningowe 2005–2025", None,
                        f"test 2023–2025: pokrycie przedziału 80% = {(ml.get('test_coverage_80') or 0) * 100:.0f}%",
                        80, "ok", "uczony na reanalizie, nie na pomiarach z działki"))

    # ---------- uncertainty of the water situation index ----------
    comps = (situation or {}).get("components") or {}
    a_met = age(last_obs) or 0
    spatial_pen = 4 * (1 - sp_imgw)
    S = {  # (σ0 [index points], λ [points/day], age [days])
        "water_balance": (8 + spatial_pen, 0.5, a_met),
        "kbw": (6 + spatial_pen, 0.5, a_met),
        "spi90": (6 + spatial_pen, 0.3, a_met),
        "soil_moisture_model": (12, 0.5, age(last_power) or 0),
        "satellite": (10, 1.0, age(s2_date) or 0),
    }
    used, parts = [], []
    for k, c in comps.items():
        if not c or c.get("score") is None or k not in S:
            continue
        s0, lam, a = S[k]
        sig = _sigma(s0, lam, a)
        w = float(c.get("weight") or 0)
        used.append((k, float(c["score"]), w, sig, a))
        parts.append({"component": k, "name": COMP_NAMES.get(k, k), "score": c["score"], "weight": round(w, 2), "sigma": round(sig, 1),
                      "data_age_days": a})
    score = (situation or {}).get("score")
    unc = None
    if used and score is not None:
        ws = np.array([u[2] for u in used])
        ws = ws / ws.sum() if ws.sum() else np.full(len(used), 1 / len(used))
        sig_comb = math.sqrt(sum((w * u[3]) ** 2 for w, u in zip(ws, used)))
        scores = np.array([u[1] for u in used])
        sig_struct = float(scores.std() / math.sqrt(len(scores))) if len(scores) > 1 else 10.0
        sigma = math.sqrt(sig_comb ** 2 + sig_struct ** 2)
        lo = max(0, 5 * math.floor((score - 1.645 * sigma) / 5))
        hi = min(100, 5 * math.ceil((score + 1.645 * sigma) / 5))
        level = "niska" if sigma <= 5 else "umiarkowana" if sigma <= 10 else "wysoka"
        unc = {"sigma": round(sigma, 1), "low": lo, "high": hi, "level": level,
               "display": (str(int(score)) if sigma < 5 else f"ok. {5 * round(score / 5)}"),
               "text": (f"Zapas wody {lo}–{hi} na 100 (przedział 90%). Niepewność {level}: "
                        f"σ = {sigma:.0f} pkt, w tym rozbieżność metod {sig_struct:.0f} pkt"
                        + (f", wiek najnowszych pomiarów pogody {a_met} dni" if a_met else "") + "."),
               "components": parts}

    missing = []
    for r in rows:
        if r["status"] != "ok" and not str(r["status"]).startswith("nie dotyczy"):
            missing.append(f"{r['name']}: {r['status']} – wynik obliczono bez tych danych.")
    for k, c in comps.items():
        if c and c.get("score") is None:
            missing.append(f"Wskaźnik „{COMP_NAMES.get(k, k)}” nie wchodzi do oceny: {c.get('label')}.")
    if a_met and a_met > 3:
        missing.append(f"Brak pomiarów pogody z ostatnich {a_met} dni przed datą analizy – te dni uzupełniono "
                       "prognozą lub klimatologią, dlatego niepewność jest większa.")

    not_considered = [
        "Poziom wód gruntowych i podsiąk kapilarny (brak publicznych danych dla działki).",
        "Praca drenowania i rzeczywista sieć rowów (MPHP/BDOT10k nie są jeszcze pobierane).",
        "Nawadnianie wykonane już przez rolnika i lokalne burze między posterunkami opadowymi.",
        "Stan zdrowotny roślin (choroby, szkodniki, zachwaszczenie) i nawożenie.",
        "Badanie gleby na tej działce (retencja z map 1:25 000 i 1 km, nie z próbek).",
    ]
    if not planting_given:
        not_considered.append("Rzeczywista data siewu – przyjęto typowy termin dla Polski.")
    if compaction_level in (None, "none"):
        not_considered.append("Zagęszczenie gleby (koleiny, podeszwa płużna) – przyjęto glebę niezagęszczoną.")

    return {
        "sources": rows, "index_uncertainty": unc, "missing": missing, "not_considered": not_considered,
        "method": ("Jakość danych: Q = f·s·c, gdzie f = exp(−Δt/τ) to aktualność (Δt – wiek najnowszych danych, τ – "
                   "czas zmienności zmiennej), s = exp(−d/L) to reprezentatywność przestrzenna, c – kompletność. "
                   "Niepewność rośnie z wiekiem danych: σ(Δt) = √(σ₀² + (λ·Δt)²). Niepewność wyniku łączy niepewności "
                   "wskaźników z wagami i rozbieżność metod; zakres podano dla 90% i zaokrąglono do 5 pkt."),
    }
