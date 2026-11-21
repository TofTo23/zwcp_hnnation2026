"""Crop choice and water-saving crop rotation for the parcel ("Dobór uprawy i płodozmianu do warunków pola").

Built only from data already computed for the parcel:
  * Top 3 safest crops – 10-year ranking of the share of seasons with agricultural drought (KBW thresholds of the
    Rozporządzenie MRiRW 11.04.2019 for this soil category, IUNG-PIB SMSR methodology);
  * rotation rules for the soil category (IUNG-PIB recommendations for light soils: at least three species,
    legumes 20–25 %, winter forms instead of spring cereals; C4 sorghum on the driest sites – higher water-use
    efficiency of C4 plants; maize where the water supply is steadier);
  * zonal hint for heterogeneous parcels – which part dries faster (Sentinel-2 NDMI grid, IUNG soil categories,
    wet zones / depressions from the terrain model);
  * variety and temperature notes for the selected crop.
"""
from __future__ import annotations

import numpy as np

LIGHT = (1, 2)
SIDES = {"N": "północna", "S": "południowa", "W": "zachodnia", "E": "wschodnia"}
SIDES_LOC = {"N": "północnej", "S": "południowej", "W": "zachodniej", "E": "wschodniej"}
# perennial / special plantations are not a rotation option for an arable field
NOT_ROTATION = {"Drzewa owocowe", "Krzewy owocowe", "Chmiel", "Truskawki", "Tytoń"}


def _ndmi_zone(sat_latest: dict) -> dict | None:
    if (sat_latest or {}).get("ndvi") is None or sat_latest["ndvi"] < 0.3:
        return None  # NDMI of bare soil / sparse canopy does not show which part of the crop dries faster
    grid = (sat_latest or {}).get("grid") or {}
    vals = grid.get("values")
    if not vals or len(vals) < 4 or len(vals[0]) < 4:
        return None
    a = np.array([[np.nan if v is None else v for v in row] for row in vals], dtype=float)
    if np.isfinite(a).sum() < 20:
        return None
    h, w = a.shape
    halves = {"N": a[: h // 2], "S": a[h // 2:], "W": a[:, : w // 2], "E": a[:, w // 2:]}
    means = {k: float(np.nanmean(v)) for k, v in halves.items() if np.isfinite(v).sum() >= 5}
    if len(means) < 4:
        return None
    pairs = [("N", "S"), ("W", "E")]
    k1, k2 = max(pairs, key=lambda p: abs(means[p[0]] - means[p[1]]))
    diff = means[k1] - means[k2]
    if abs(diff) < 0.03:  # below Sentinel-2 noise – parcel evenly moist
        return None
    dry = k1 if diff < 0 else k2
    return {"side": SIDES[dry], "side_loc": SIDES_LOC[dry], "ndmi_dry": round(min(means[k1], means[k2]), 2),
            "ndmi_wet": round(max(means[k1], means[k2]), 2), "date": sat_latest.get("date")}


def build(crop, iung: dict | None, ranking: list[dict], sat_latest: dict | None, terrain: dict | None,
          heat: dict | None) -> dict:
    iung = iung or {}
    cat = iung.get("dominant_category")
    shares = {int(k): float(v) for k, v in (iung.get("parcel_shares") or {}).items()}
    out: dict = {"top_crops": [], "rules": [], "zone": None, "variety": []}

    # ---- Top 3 safest crops (lowest share of KBW drought seasons) ----
    if ranking:
        cur = next((r for r in ranking if r["kbw_group"] == crop.kbw_group), None)
        pool = ranking if crop.perennial else [r for r in ranking if r["kbw_group"] not in NOT_ROTATION]
        out["top_crops"] = [{"crop": r["crop"], "drought_share_pct": round(r["share"] * 100), "years": r["years"]}
                            for r in pool[:3]]
        if cur:
            out["current"] = {"crop": cur["crop"], "drought_share_pct": round(cur["share"] * 100),
                              "years": cur["years"], "rank": ranking.index(cur) + 1, "of": len(ranking)}

    # ---- rotation rules for the soil category ----
    if cat in LIGHT:
        out["rules"] = [
            "Co najmniej 3 gatunki w płodozmianie – różne terminy siewu i głębokości korzeni rozkładają ryzyko suszy.",
            "Rośliny bobowate (łubin, seradela, groch, bobik) na 20–25% powierzchni – poprawiają strukturę i "
            "zawartość materii organicznej gleby lekkiej.",
            "Zamiast zbóż jarych – formy ozime (pszenżyto, żyto): wykorzystują wodę zimową i dojrzewają przed "
            "szczytem letnich niedoborów.",
            "Na najsuchszych stanowiskach rozważ sorgo (roślina C4 – mniej wody na kg plonu); kukurydzę siej tam, "
            "gdzie zapas wody jest stabilniejszy.",
            "Międzyplony ścierniskowe (najlepiej mieszanki z bobowatymi) chronią glebę przed parowaniem i erozją.",
        ]
    elif cat in (3, 4):
        out["rules"] = [
            "Na glebach średnich i ciężkich utrzymuj co najmniej 3 gatunki i międzyplony – poprawiają wsiąkanie "
            "wody i ograniczają zaskorupianie.",
            "Rośliny o głębokim, palowym korzeniu (rzepak, lucerna, bobik) rozluźniają podeszwę płużną i sięgają "
            "po wodę z głębszych warstw.",
            "Formy ozime lepiej wykorzystują zapas wody zimowej niż jare.",
        ]
    elif cat == 5:
        out["rules"] = [
            "Gleby organiczne najlepiej utrzymywać pod trwałymi użytkami zielonymi – orka i przesuszenie "
            "przyspieszają mineralizację (murszenie) i utratę retencji.",
        ]

    # ---- zonal hint: which part of the field dries faster ----
    nd = _ndmi_zone(sat_latest or {})
    big = {k: v for k, v in shares.items() if v >= 0.15}
    if nd:
        out["zone"] = {"source": "Sentinel-2 NDMI", "text":
                       f"Część {nd['side']} działki jest wyraźnie suchsza (NDMI {nd['ndmi_dry']:.2f} wobec "
                       f"{nd['ndmi_wet']:.2f} na zdjęciu z {nd['date']}). Tam bezpieczniejsze są formy ozime i rośliny "
                       "głębiej korzeniące się; przy nawadnianiu zacznij od tej części."}
    elif len(big) >= 2 and min(big) in LIGHT:
        light = sum(v for k, v in big.items() if k in LIGHT)
        out["zone"] = {"source": "IUNG-PIB", "text":
                       f"Ok. {light * 100:.0f}% działki to gleba lekka (kat. {', '.join(str(k) for k in sorted(big) if k in LIGHT)}), "
                       "reszta cięższa. Lżejsza część przesycha szybciej – tam lepiej sprawdzają się ozime i bobowate."}
    else:
        feats = ((terrain or {}).get("features") or {}).get("features", [])
        if any(f["properties"].get("kind") in ("depression", "wet_zone") for f in feats):
            out["zone"] = {"source": "NMT", "text":
                           "Najniżej położone fragmenty działki (zagłębienia, strefy wilgotne na mapie) dłużej "
                           "trzymają wodę – stoki i wyniesienia przesychają pierwsze."}

    # ---- variety and temperature notes for the selected crop ----
    if crop.id in ("ziemniak", "ziemniak_wczesny"):
        out["variety"].append("Odmiany ziemniaka o głębszym systemie korzeniowym lepiej znoszą suszę (w badaniach "
                              "polskich np. Gwiazda, Tajfun; wrażliwe: Oberon, Cekin).")
    if crop.id in ("kukurydza_ziarno", "kukurydza_kiszonka") and cat in LIGHT:
        out["variety"].append("Na glebie lekkiej wybieraj mieszańce wcześniejsze (niższa liczba FAO) i umiarkowaną "
                              "obsadę.")
    if heat and heat.get("forecast_days"):
        out["variety"].append(f"Stres cieplny w prognozie: {heat['forecast_days']} dni powyżej progu dla tej "
                              "uprawy – utrzymuj wilgotność gleby w fazie krytycznej.")
    return out
