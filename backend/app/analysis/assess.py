"""Step 1 – assessment of the current water situation and of the multi-year (10 seasons) vulnerability.

The water situation index (0-100, 100 = no deficit) is a transparent weighted mean of independent
indicators, each expressed as a score on the same 0-100 scale; the spread of the component scores is
reported as agreement/uncertainty. Nothing is shown when a component is unavailable (no false precision).
"""
from __future__ import annotations

import datetime as dt

import numpy as np
from scipy import stats

MONTHS_PL = {3: "marzec", 4: "kwiecień", 5: "maj", 6: "czerwiec", 7: "lipiec", 8: "sierpień", 9: "wrzesień",
             10: "październik"}
MONTHS_GEN = {3: "marca", 4: "kwietnia", 5: "maja", 6: "czerwca", 7: "lipca", 8: "sierpnia", 9: "września",
              10: "października"}

WEIGHTS = {"water_balance": 0.35, "kbw": 0.20, "spi90": 0.15, "soil_moisture_model": 0.15, "satellite": 0.15}


def state_class(score: float) -> tuple[str, str]:
    if score >= 60:
        return "brak niedoboru wody", "ok"
    if score >= 40:
        return "początkowy niedobór – obserwuj", "watch"
    if score >= 25:
        return "umiarkowany niedobór wody", "warning"
    return "silny niedobór wody", "alert"


def water_situation(components: dict[str, dict]) -> dict:
    avail = {k: v for k, v in components.items() if v and v.get("score") is not None}
    if not avail:
        return {"score": None, "label": "brak danych do oceny", "level": "unknown", "components": components}
    w = np.array([WEIGHTS[k] for k in avail])
    s = np.array([avail[k]["score"] for k in avail])
    score = float((w * s).sum() / w.sum())
    spread = float(np.sqrt((w * (s - score) ** 2).sum() / w.sum()))
    coverage = float(w.sum() / sum(WEIGHTS.values()))
    if spread < 15 and coverage >= 0.65:
        conf = "wysoka"
    elif spread < 25 and coverage >= 0.5:
        conf = "średnia"
    else:
        conf = "niska"
    label, level = state_class(score)
    for k, v in components.items():
        if v and v.get("score") is not None:
            v["weight"] = round(WEIGHTS[k] / w.sum(), 2)
    return {"score": round(score), "label": label, "level": level, "confidence": conf,
            "spread": round(spread), "coverage": round(coverage, 2), "components": components}


def score_from_z(z: float) -> float:
    return float(stats.norm.cdf(z) * 100)


def vulnerability(seasons: list[dict], kbw_years: dict[int, list[dict]], analysis_date: dt.date, crop) -> dict:
    """Ten complete seasons before the analysis date."""
    past = [s for s in seasons if s["complete"]][-10:]  # seasons finished before the analysis date
    n = len(past)
    if n == 0:
        return {"n_seasons": 0, "level": "unknown", "label": "brak danych"}
    yr = np.array([s["yield_reduction_pct"] for s in past])
    irr = np.array([s["irrigation_need_mm"] or 0 for s in past])
    deficit = np.array([s["deficit_mm"] for s in past])
    month_stress = {}
    for m in range(3, 11):
        vals = [s["monthly"].get(m) for s in past if s["monthly"].get(m)]
        if vals:
            month_stress[m] = {
                "probability": round(float(np.mean([v["stress_days"] >= 5 for v in vals])), 2),
                "mean_stress_days": round(float(np.mean([v["stress_days"] for v in vals])), 1),
                "mean_deficit_mm": round(float(np.mean([v["deficit_mm"] for v in vals])), 0),
            }
    risky = [m for m, v in month_stress.items() if v["probability"] >= 0.4]
    if not risky and month_stress:
        best = max(month_stress, key=lambda m: month_stress[m]["mean_deficit_mm"])
        if month_stress[best]["mean_deficit_mm"] > 5:
            risky = [best]
    # KBW years with the full monitoring season (21 III - 30 IX) completed before the analysis date
    season_done = analysis_date >= dt.date(analysis_date.year, 9, 30)
    kbw_considered = sorted(y for y in kbw_years if y < analysis_date.year or season_done)[-10:]
    kbw_drought_years = [y for y in kbw_considered if any(p["drought"] for p in kbw_years[y])]
    share_loss10 = float((yr > 10).mean())
    share_kbw = len(kbw_drought_years) / max(len(kbw_considered), 1)
    v_index = 0.5 * share_loss10 + 0.5 * share_kbw
    level = "wysoka" if v_index >= 0.4 else "średnia" if v_index >= 0.2 else "niska"
    period_txt = None
    if risky:
        a, b = min(risky), max(risky)
        period_txt = MONTHS_PL[a] if a == b else f"od {MONTHS_GEN[a]} do {MONTHS_GEN[b]}"
    worst = max(past, key=lambda s: s["yield_reduction_pct"])
    return {
        "n_seasons": n,
        "years": [s["year"] for s in past],
        "level": level,
        "index": round(v_index, 2),
        "share_years_yield_loss_gt10": round(share_loss10, 2),
        "kbw_drought_years": kbw_drought_years,
        "kbw_years_considered": kbw_considered,
        "share_years_kbw_drought": round(share_kbw, 2),
        "median_yield_reduction_pct": round(float(np.median(yr)), 1),
        "worst_year": worst["year"], "worst_yield_reduction_pct": worst["yield_reduction_pct"],
        "median_deficit_mm": round(float(np.median(deficit)), 0),
        "irrigation_need_median_mm": round(float(np.median(irr)), 0),
        "irrigation_need_p80_mm": round(float(np.percentile(irr, 80)), 0),
        "irrigation_need_max_mm": round(float(irr.max()), 0),
        "monthly_stress": {str(k): v for k, v in month_stress.items()},
        "risk_months": risky,
        "risk_period_text": period_txt,
        "seasons": past,
    }
