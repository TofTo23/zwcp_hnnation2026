"""Crop-aware interpretation of Sentinel-2 indices.

The same NDMI value means something different for a closed potato canopy in July and for a bare field in
November – interpretation is therefore conditioned on (1) the crop stage simulated for the parcel and
(2) the observed canopy cover (NDVI):
  * expected NDVI from the FAO-56 crop curve: fc_exp = (Kc - Kc_min)/(Kc_mid - Kc_min),
    NDVI_exp = NDVI_soil + (NDVI_max - NDVI_soil) * fc_exp
  * NDMI is interpreted as canopy water status only for vegetated surfaces (NDVI >= 0.5);
    for sparse canopy/bare soil it mostly reflects surface moisture and residues.
  * satellite crop coefficient (Allen & Pereira 2009, density-coefficient approach):
    Kc_sat = Kc_min + (Kc_mid - Kc_min) * min(1, 1.5 fc, fc^(1/(1+h)))
"""
from __future__ import annotations

import datetime as dt

import numpy as np

from .crops import Crop

NDVI_SOIL = 0.15
KC_MIN = 0.15


def expected_ndvi(kc: float, stage: int, crop: Crop) -> float:
    if stage < 0:
        return 0.55 if stage == -2 else NDVI_SOIL + 0.1
    fc = np.clip((kc - KC_MIN) / max(crop.kc[1] - KC_MIN, 0.1), 0, 1)
    return float(NDVI_SOIL + (crop.ndvi_max - NDVI_SOIL) * fc)


def kc_from_ndvi(ndvi: float, crop: Crop, h: float = 0.6) -> float:
    fc = float(np.clip((ndvi - NDVI_SOIL) / max(crop.ndvi_max - NDVI_SOIL, 0.1), 0, 1))
    dens = min(1.0, 1.5 * fc, fc ** (1 / (1 + h)) if fc > 0 else 0.0)
    return KC_MIN + (crop.kc[1] - KC_MIN) * dens


def ndmi_class(ndmi: float, ndvi: float) -> tuple[str, str]:
    if ndvi < 0.3:
        return "gleba odkryta / rzadka roślinność", (
            "NDMI opisuje głównie wilgotność wierzchniej warstwy gleby i resztek – nie stan uwodnienia uprawy.")
    if ndvi < 0.5:
        return "częściowe pokrycie", "Interpretacja NDMI ograniczona – mieszanina roślin i gleby."
    if ndmi >= 0.4:
        return "dobre uwodnienie roślin", "Łan dobrze uwodniony – brak oznak stresu wodnego w obrazie satelitarnym."
    if ndmi >= 0.2:
        return "umiarkowane uwodnienie", "Uwodnienie łanu przeciętne – obserwuj kolejne zobrazowania."
    if ndmi >= 0.0:
        return "obniżone uwodnienie – możliwy stres wodny", "Niskie NDMI przy zwartym łanie wskazuje na niedobór wody w roślinach."
    return "silny stres wodny", "Bardzo niskie NDMI przy zwartym łanie – rośliny silnie odwodnione."


def interpret(s2: dict, crop: Crop, dates: list[dt.date], kc: np.ndarray, stage: np.ndarray,
              analysis_date: dt.date) -> dict:
    idx = {d: i for i, d in enumerate(dates)}
    cur = [r for r in s2.get("current", []) if r.get("usable")]
    hist = [r for r in s2.get("history", []) if r.get("usable")]
    series = []
    for r in cur:
        d = dt.date.fromisoformat(r["date"])
        i = idx.get(d)
        exp = expected_ndvi(kc[i], int(stage[i]), crop) if i is not None else None
        series.append({"date": r["date"], "ndvi": r["ndvi"], "ndmi": r["ndmi"],
                       "ndvi_expected": round(exp, 2) if exp is not None else None})
    res = {
        "source": s2.get("source"),
        "scenes_checked": len(s2.get("current", [])) + len(s2.get("history", [])),
        "usable_current": len(cur),
        "usable_history": len(hist),
        "series": series,
        "history": [{"date": r["date"], "ndvi": r["ndvi"], "ndmi": r["ndmi"]} for r in hist],
        "latest": None,
    }
    if not cur:
        res["status"] = "brak bezchmurnych zobrazeń Sentinel-2 dla działki w ostatnich 120 dniach"
        return res
    last = cur[-1]
    d = dt.date.fromisoformat(last["date"])
    i = idx.get(d)
    st = int(stage[i]) if i is not None else -1
    exp = expected_ndvi(kc[i], st, crop) if i is not None else None
    cls, expl = ndmi_class(last["ndmi"], last["ndvi"])
    if st == -2:
        cls, expl = ("faza jesienno-zimowa uprawy ozimej", "Młode rośliny w okresie jesienno-zimowym – niskie NDMI "
                     "wynika głównie z niskiego pokrycia i warunków oświetlenia, nie wskazuje na stres wodny.")
    elif st == -1:
        cls, expl = ("poza sezonem wegetacji uprawy", "Wskaźniki opisują stan pola (gleba, resztki, międzyplon), "
                     "a nie wybraną uprawę – nie są podstawą do oceny stresu wodnego uprawy.")
    age = (analysis_date - d).days
    latest = {
        "date": last["date"], "age_days": age, "ndvi": last["ndvi"], "ndmi": last["ndmi"],
        "ndvi_expected": round(exp, 2) if exp is not None else None, "ndmi_class": cls, "ndmi_explanation": expl,
        "heterogeneity_ndmi": round(last["ndmi_p90"] - last["ndmi_p10"], 3),
        "bare_fraction": last.get("bare_fraction"), "crop_stage_at_scene": st,
        "grid": next((r.get("ndmi_grid") for r in s2.get("current", []) if r.get("ndmi_grid")), None),
    }
    if exp is not None and st >= 0:
        ratio = last["ndvi"] / max(exp, 0.1)
        latest["canopy_vs_expected"] = round(ratio, 2)
        latest["canopy_comment"] = (
            "rozwój łanu zgodny z oczekiwaną fazą" if 0.85 <= ratio <= 1.15 else
            "łan słabiej rozwinięty niż oczekiwany dla tej fazy (możliwy stres, opóźnienie lub inna uprawa)"
            if ratio < 0.85 else "łan silniej rozwinięty niż typowy dla tej fazy")
        latest["kc_satellite"] = round(kc_from_ndvi(last["ndvi"], crop), 2)
        latest["kc_table"] = round(float(kc[i]), 2)
    elif st < 0:
        latest["canopy_comment"] = ("poza sezonem wybranej uprawy – wskaźniki opisują stan pola (gleba, resztki, "
                                    "międzyplon lub uprawa ozima), a nie wybraną uprawę")
    if len(hist) >= 3:
        hv = np.array([h["ndmi"] for h in hist])
        hn = np.array([h["ndvi"] for h in hist])
        latest["ndmi_anomaly_z"] = round(float((last["ndmi"] - hv.mean()) / max(hv.std(), 0.03)), 2)
        latest["ndvi_anomaly_z"] = round(float((last["ndvi"] - hn.mean()) / max(hn.std(), 0.03)), 2)
        latest["history_ndmi_mean"] = round(float(hv.mean()), 3)
        latest["history_ndvi_mean"] = round(float(hn.mean()), 3)
        latest["history_note"] = ("porównanie z tym samym okresem (±20 dni) w poprzednich latach na tej działce – "
                                  "w latach ubiegłych mogła być inna uprawa (płodozmian)")
    res["latest"] = latest
    res["status"] = "ok"
    return res
