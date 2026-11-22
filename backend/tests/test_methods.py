"""Unit tests of the scientific core (run: python -m pytest backend/tests -q)."""
import datetime as dt
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.analysis import indices  # noqa: E402
from app.analysis import waterbalance as wbm  # noqa: E402
from app.analysis.crops import CROPS  # noqa: E402
from app.analysis.et0 import et0_penman_monteith, sat_vp, wind_to_2m  # noqa: E402
from app.ml.features import bucket_rel_water  # noqa: E402
from app.sources.soil import saxton_rawls  # noqa: E402
from app.sources.terrain import d8_accumulation, priority_flood  # noqa: E402


def test_et0_fao56_example18():
    # FAO-56 Example 18 (Brussels, 6 July): ET0 = 3.9 mm/day
    ea = (sat_vp(12.3) * 0.84 + sat_vp(21.5) * 0.63) / 2
    e, _ = et0_penman_monteith(21.5, 12.3, 50.8, 187, 100, sunshine_h=9.25, ea=ea, u2=wind_to_2m(2.78))
    assert abs(float(e) - 3.9) < 0.1


def test_scs_runoff():
    assert wbm.scs_runoff(5, 75) == 0.0  # below initial abstraction
    q = wbm.scs_runoff(50, 85)
    assert 10 < q < 25


def _soil(taw_per_m=150.0):
    return wbm.SoilInfo(taw_to=lambda z: taw_per_m * z / 100, hsg="B", slope_pct=2.0)


def test_water_balance_mass_conservation():
    rng = np.random.default_rng(0)
    d0 = dt.date(2020, 1, 1)
    dates = [d0 + dt.timedelta(days=i) for i in range(730)]
    p = rng.gamma(0.4, 5, 730)
    et0 = 2 + 2 * np.sin(np.arange(730) / 365 * 2 * np.pi - 1.8)
    tx, tn = np.full(730, 20.0), np.full(730, 10.0)
    out = wbm.run(dates, p, et0, tx, tn, CROPS["ziemniak"], _soil())
    storage0 = wbm.BARE_SOIL_ZR * 150 + (CROPS["ziemniak"].zr[1] - wbm.BARE_SOIL_ZR) * 150
    storage1 = out["wr"][-1] + out["wl"][-1]
    inflow = p.sum()
    outflow = out["runoff"].sum() + out["eta"].sum() + out["dp"].sum()
    assert abs(storage0 + inflow - outflow - storage1) < 1.0


def test_irrigation_keeps_ks_high():
    d0 = dt.date(2021, 4, 1)
    dates = [d0 + dt.timedelta(days=i) for i in range(200)]
    p = np.zeros(200)
    et0 = np.full(200, 4.0)
    t = np.full(200, 18.0)
    rain = wbm.run(dates, p, et0, t, t, CROPS["ziemniak"], _soil())
    irr = wbm.run(dates, p, et0, t, t, CROPS["ziemniak"], _soil(), auto_irrigation=True)
    season = rain["stage"] >= 0
    assert rain["ks"][season].mean() < 0.6
    assert irr["ks"][season & (irr["stage"] < 3)].mean() > 0.9
    assert irr["irr"].max() <= 35.0  # dose capped


def test_winter_crop_calendar_autumn_phase():
    dates = [dt.date(2025, 9, 1) + dt.timedelta(days=i) for i in range(120)]
    ratio = np.ones(len(dates))
    kc, zr, stage, *_ = wbm.crop_daily(CROPS["zboza_ozime"], dates, ratio)
    nov = dates.index(dt.date(2025, 11, 20))
    assert stage[nov] == -2  # autumn/winter phase of the next season


def test_kbw_periods_and_thresholds():
    t = indices.kbw_table()
    assert len(t["parsed"]) == 14
    d0 = dt.date(2019, 1, 1)
    dates = [d0 + dt.timedelta(days=i) for i in range(365)]
    p = np.full(365, 0.5)
    e = np.full(365, 4.0)
    per = indices.kbw_periods(dates, p, e, 2019, "Ziemniak", 1, dt.date(2019, 12, 31))
    assert per and all(x["kbw_mm"] < -180 for x in per)
    assert any(x["drought"] for x in per if x["threshold_mm"] is not None)


def test_saxton_rawls_ranges():
    fc_s, wp_s = saxton_rawls(0.9, 0.05, 1.0)  # sand
    fc_l, wp_l = saxton_rawls(0.4, 0.2, 2.0)  # loam
    assert fc_s - wp_s < fc_l - wp_l
    assert 0.05 < fc_s < 0.2 and 0.25 < fc_l < 0.4


def test_saxton_rawls_density_factor_lowers_water_and_ks():
    from app.sources.soil import saxton_rawls_props
    for sand, clay, om in ((0.75, 0.07, 1.7), (0.42, 0.20, 2.5), (0.30, 0.32, 2.5)):
        base = saxton_rawls_props(sand, clay, om)
        assert saxton_rawls(sand, clay, om) == (base["fc"], base["wp"])  # DF = 1 -> unchanged regressions
        prev = base
        for df in (1.1, 1.2):
            c = saxton_rawls_props(sand, clay, om, df)
            assert c["wp"] == base["wp"]  # theta_1500 is not affected by density
            assert c["fc"] - c["wp"] < prev["fc"] - prev["wp"]  # less available water
            assert c["ks_mm_h"] < prev["ks_mm_h"] and c["sat"] < prev["sat"]
            assert abs(c["bulk_density"] - base["bulk_density"] * df) < 1e-9
            prev = c
        # SR 2006 eq.: theta_33-DF = theta_33 - 0.2 (theta_S - theta_S-DF)
        c = saxton_rawls_props(sand, clay, om, 1.2)
        assert abs((base["fc"] - c["fc"]) - 0.2 * (base["sat"] - c["sat"])) < 1e-9


def test_compaction_lowers_profile_taw_and_raises_cn():
    from app.sources.soil import build_profile, hsg_shifted
    sg = {k: [{"mean": v} for _ in range(6)] for k, v in (("sand", 45), ("clay", 18), ("soc", 12))}
    iung = {"dominant_category": 3, "parcel_shares": {"3": 1.0}}
    p0 = build_profile(sg, iung)
    p2 = build_profile(sg, iung, compaction="strong")
    assert p2["taw_100cm_mm"] < p0["taw_100cm_mm"]
    assert p2["compaction"]["taw_100cm_loss_mm"] == p0["taw_100cm_mm"] - p2["taw_100cm_mm"]
    assert p2["compaction"]["ks_0_50cm_mm_h"] < p2["compaction"]["ks_0_50cm_mm_h_uncompacted"]
    deep = [L for L in p2["layers"] if L["top_cm"] >= 60]
    assert all(a["awc_mm_per_m"] == b["awc_mm_per_m"] for a, b in zip(deep, p0["layers"][4:]))  # subsoil intact
    assert hsg_shifted("B", 1.0) == "C" and hsg_shifted("B", 0.5) == "B/C" and hsg_shifted("D", 1.0) == "D"
    crop = CROPS["ziemniak"]
    cn = [wbm.curve_number(crop, "B", 2.0, s) for s in (0.0, 0.5, 1.0)]
    assert cn[0] == 78 and cn[1] == 81.5 and cn[2] == 85  # TR-55 row crops B -> B/C -> C
    assert wbm.curve_number(crop, "D", 2.0, 1.0) == 89  # already the worst group
    # earlier root stress: p lowered in the balance
    d0 = dt.date(2021, 4, 1)
    dates = [d0 + dt.timedelta(days=i) for i in range(150)]
    args = (dates, np.zeros(150), np.full(150, 4.0), np.full(150, 18.0), np.full(150, 18.0), crop)
    a = wbm.run(*args, wbm.SoilInfo(taw_to=lambda z: 1.5 * z, hsg="B"))
    b = wbm.run(*args, wbm.SoilInfo(taw_to=lambda z: 1.5 * z, hsg="B", hsg_shift=1.0, p_reduction=0.10))
    season = a["stage"] >= 0
    assert np.allclose(a["p_frac"][season] - b["p_frac"][season], 0.10) and b["cn2"] > a["cn2"]


def test_egib_soil_classes_parsing_and_shares():
    from app.sources.landuse import describe_soil_class, parse_soil_classes, summarize_soil_classes
    xml = ('<Attribute Name="Oznaczenie konturu">N,RIIIa,RIVb</Attribute>'
           '<Attribute Name="Oznaczenie konturu">E-PsIV, S-RIIIA, ŁVI, RVIz, LsIII, dr, Br-RV, W-ŁIII, RII</Attribute>')
    assert parse_soil_classes(xml) == ["RIIIa", "RIVb", "PsIV", "RIIIa", "ŁVI", "RVIz", "RV", "ŁIII", "RII"]
    assert describe_soil_class("RIVb") == "IVb – gleby orne średniej jakości, gorsze"
    assert describe_soil_class("PsIV") == "IV – pastwisko trwałe, gleby średniej jakości"
    s = summarize_soil_classes([["RIIIa", "RIVa"], ["RIIIa", "RIVa", "RIVa"], []])  # parcel-level list (KIEG)
    assert s["soil_classes"] == {"RIIIa": 0.5, "RIVa": 0.5} and s["soil_class_equal_shares"]
    s = summarize_soil_classes([["RIVb"], ["RIVb"], ["RV"], ["RIVb"]])  # per-point contours
    assert s["dominant_soil_class"] == "RIVb" and s["soil_classes"]["RIVb"] == 0.75
    assert s["soil_class_retention"] == "niższa retencja"
    s = summarize_soil_classes([["RIIIa", "RIVa"]])  # upper + middle third -> intermediate wording
    assert s["soil_class_retention"] == "średnia do wyższej retencji"
    assert summarize_soil_classes([[], []])["soil_classes"] == {}


def test_soil_class_refines_taw_within_iung_range():
    from app.sources.soil import WOD_RANGE, build_profile, class_level, class_subrange
    assert class_level("RIIIa") == 2 and class_level("RIVa") == 1 and class_level("RIVb") == 0
    assert class_level("ŁII") == 2 and class_level("PsVI") == 0 and class_level("N") is None
    lo, hi = WOD_RANGE[3]
    assert class_subrange(lo, hi, 2) == (lo + 2 * (hi - lo) / 3, hi)
    sg = {k: [{"mean": v} for _ in range(6)] for k, v in (("sand", 45), ("clay", 18), ("soc", 12))}
    iung = {"dominant_category": 3, "parcel_shares": {"3": 1.0}}
    t0 = build_profile(sg, iung)["taw_100cm_mm"]
    res = {c: build_profile(sg, iung, {c: 1.0}) for c in ("RI", "RIIIb", "RV")}
    taws = {c: p["taw_100cm_mm"] for c, p in res.items()}
    assert lo <= taws["RV"] < taws["RIIIb"] <= taws["RI"] <= hi  # ordered and always within IUNG category
    assert taws["RI"] >= lo + 2 * (hi - lo) / 3 - 1 and taws["RV"] <= lo + (hi - lo) / 3 + 1
    for c, p in res.items():  # a value already inside the class third is kept (refinement, not replacement)
        s_lo, s_hi = p["bonitation"]["subrange_mm"]
        assert p["bonitation"]["applied"] and (taws[c] == t0 or s_lo - 1 <= taws[c] <= s_hi + 1)
    mixed = build_profile(sg, iung, {"RIIIa": 0.5, "RIVb": 0.5})["taw_100cm_mm"]
    assert taws["RV"] <= mixed <= taws["RI"]
    assert build_profile(sg, None, {"RI": 1.0})["bonitation"]["applied"] is False  # no IUNG -> not used


def test_api_accepts_compaction(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main, pipeline
    seen = {}

    async def fake_analyze(*args, **kwargs):
        seen.update(kwargs)
        return {"id": "x", "ok": True}
    monkeypatch.setattr(pipeline, "analyze", fake_analyze)
    c = TestClient(main.app)
    body = {"parcel_id": "302503_2.0017.16", "crop": "ziemniak", "save": False}
    assert c.post("/api/analyze", json={**body, "compaction": "strong"}).status_code == 200
    assert seen["compaction"] == "strong"
    assert c.post("/api/analyze", json=body).status_code == 200 and seen["compaction"] == "none"
    assert c.post("/api/analyze", json={**body, "compaction": "bardzo"}).status_code == 422


def test_priority_flood_fills_pit_and_routes_flow():
    dem = np.add.outer(np.arange(20.0), np.zeros(20)) * 0.1  # plane sloping to row 0
    dem[10, 10] -= 1.0  # pit
    filled = priority_flood(dem)
    assert filled[10, 10] > dem[10, 10]
    acc, _, _ = d8_accumulation(filled, 5.0, 5.0)
    assert acc[0].max() > acc[-1].max()


def test_bucket_bounds():
    r = bucket_rel_water(np.array([0, 50, 0, 0]), np.array([5, 5, 5, 5]), 100.0)
    assert np.all((r >= 0) & (r <= 1))


def test_egib_landuse_codes():
    from app.sources.landuse import GROUP, parse_codes
    xml = ('<Attribute Name="Oznaczenie użytku">\n</Attribute><Attribute Name="Oznaczenie konturu">RI,RII,B</Attribute>'
           '<Attribute Name="Oznaczenie konturu">E-PsIV, S-RIIIa, dr, Ls</Attribute>')
    codes = parse_codes(xml)
    assert codes == ["R", "R", "B", "Ps", "S", "dr", "Ls"]
    assert [GROUP[c] for c in codes].count("rolne") == 4


def test_field_rain_overrides_only_measured_days_up_to_analysis_date():
    from app.analysis.meteo_fusion import fuse

    dates = [dt.date(2024, 6, day) for day in range(1, 5)]
    data = {name: np.ones(4) for name in ("precip", "et0", "tmin", "tmax")}
    observations = [{"type": "rainfall_mm", "date": dates[i].isoformat(), "value": v}
                    for i, v in [(1, 8), (1, 0), (2, 12), (3, 7)]]
    result = fuse(dates, dates[2], {"data": data}, {}, None, observations)
    assert result["data"]["precip"].tolist() == [1, 0, 12, 1]
    assert result["source"]["precip"].tolist() == [1, 5, 5, 1]
    assert result["shares_last_365d"]["precip"]["Deszczomierz na działce"] == 0.667


def test_parcel_forecast_compares_predictions_before_learning_each_reading():
    from app.ml.forecaster import _parcel_forecast

    signal = np.arange(12, dtype=float)
    future = np.array([12.0, 13.0])
    y = 20 + 2 * signal
    method, scores, days, forecast = _parcel_forecast(y, signal, signal[:, None], future, future[:, None])
    assert days == 3 and method == "Kalibracja liniowa"
    assert scores["Ostatni pomiar"] == 2
    assert np.allclose(forecast, [44, 46], atol=0.01)
    method, scores, _, forecast = _parcel_forecast(np.full(12, 25), signal, signal[:, None], future, future[:, None])
    assert method == "Ostatni pomiar" and scores[method] == 0 and np.all(forecast == 25)


def test_parcel_neural_head_earns_selection_on_later_days():
    from app.ml.forecaster import _parcel_forecast

    signal = np.tile([-2., 1., 2., -1.], 10)
    y = 30 + 5 * signal
    method, scores, days, _ = _parcel_forecast(y, np.zeros(40), signal[:, None], np.zeros(2), signal[:2, None])
    assert method == "Lokalna warstwa sieci" and days == 8 and scores[method] < 0.1
    _, scores, days, _ = _parcel_forecast(y[:3], signal[:3], signal[:3, None], signal[:2], signal[:2, None])
    assert scores == {} and days == 0


def test_watering_scenarios_resume_same_field_and_account_for_pump_losses():
    days = [dt.date(2025, 7, 1) + dt.timedelta(days=i) for i in range(6)]
    ones = np.ones(len(days))
    crop = CROPS["ziemniak"]
    params = dict(kc=ones, zr=ones * 0.5, stage=ones, season_day=ones, ky=ones, ratio=ones)
    inputs = dict(dates=days, crop=crop, precip=np.array([0., 0., 0., 0., 35., 0.]),
                  et0=ones * 5, tmin=ones * 12, tmax=ones * 22, soil=_soil(), params=params)
    balance = wbm.run(**inputs, init_state=(20., 0., 0.))
    options = wbm.compare_watering(inputs, balance, 3, 12., 2.)
    for key, dry in [("expected", False), ("dry", True)]:
        rain = inputs["precip"].copy()
        if dry:
            rain[4:] = 0
        for action in ("now", "wait"):
            full = wbm.run(**{**inputs, "precip": rain}, init_state=(20., 0., 0.),
                           irrigation={days[3]: 12.} if action == "now" else {},
                           auto_irrigation=True, auto_from=days[5])
            assert options[key][action]["water_m3"] == round(full["irr"][3:].sum() * 20 / crop.irrigation_efficiency, 1)
            assert options[key][action]["stress_days"] == (full["ks"][3:] < 0.9).sum()
    assert options["dry"]["wait"]["water_m3"] > options["expected"]["wait"]["water_m3"]


def _s1_synthetic(n_days=900, seed=1):
    """Synthetic radar record: VV follows a known soil wetness, VH−VV marks vegetated periods."""
    from app.analysis import s1moisture  # noqa: F401
    rng = np.random.default_rng(seed)
    start = dt.date(2023, 1, 1)
    dates = [start + dt.timedelta(days=i) for i in range(n_days)]
    wet = 0.5 + 0.35 * np.sin(np.arange(n_days) / 58.0)
    obs = []
    for i in range(0, n_days, 3):
        veg = (dates[i].month in (6, 7, 8))
        vv = -14 + 8 * wet[i] + rng.normal(0, 0.3) + (2.5 if veg else 0)
        obs.append({"date": dates[i].isoformat(), "time": "05:00", "orbit": 22 if i % 2 else 124, "pass": "d",
                    "vv_db": vv, "vh_db": vv + (-4.5 if veg else -9.0) + rng.normal(0, 0.2)})
    warm = np.full(n_days, 10.0)
    return dates, obs, wet, warm


def test_s1_change_detection_tracks_soil_and_gates_on_agreement():
    from app.analysis import s1moisture
    dates, obs, wet, warm = _s1_synthetic()
    ret = s1moisture.retrieve(obs, dates, warm - 5, warm + 5)
    assert ret["available"] and 0 < ret["n_soil"] < ret["n_valid"]
    soil = [r for r in ret["records"] if r["low_veg"] and r["swi"] is not None]
    assert all(0 <= r["ssm"] <= 1 for r in soil)
    r_corr = np.corrcoef([r["ssm"] for r in soil], [wet[r["i"]] for r in soil])[0, 1]
    assert r_corr > 0.9  # soil-visible acquisitions recover the soil signal
    ia = len(dates) - 1
    tg, diag = s1moisture.targets(ret, wet.copy(), ia)
    assert diag["used"] and tg and all(ia - 60 < i <= ia for i in tg)
    assert all(0.02 <= t <= 1 and 0 < k <= s1moisture.K_SOIL for t, k in tg.values())
    tg2, diag2 = s1moisture.targets(ret, 1 - wet, ia)  # balance anti-correlated with radar -> rejected
    assert not tg2 and not diag2["used"] and "r =" in diag2["reason"]


def test_s1_frozen_days_excluded():
    from app.analysis import s1moisture
    dates, obs, wet, warm = _s1_synthetic()
    ret = s1moisture.retrieve(obs, dates, np.full(len(dates), -5.0), np.full(len(dates), 0.0))
    assert not ret["available"] and "mrozu" in ret["reason"]


def test_water_balance_assimilation_nudges_storage_and_is_recorded():
    crop = CROPS["zboza_jare"]
    n = 200
    dates = [dt.date(2024, 3, 1) + dt.timedelta(days=i) for i in range(n)]
    soil = wbm.SoilInfo(taw_to=lambda z: 1.6 * z, hsg="B", slope_pct=1.0)
    common = dict(dates=dates, precip=np.zeros(n), et0=np.full(n, 3.0), tmax=np.full(n, 22.0),
                  tmin=np.full(n, 10.0), crop=crop, soil=soil)
    base = wbm.run(**common)
    i = 150
    nudged = wbm.run(**common, assim={i: (1.0, 0.5)})
    assert nudged["assim"][i] > 0 and np.all(nudged["assim"][:i] == 0)
    assert nudged["rel_water"][i] > base["rel_water"][i]
    # the added water is exactly the recorded increment
    assert abs((nudged["wr"][i] - base["wr"][i]) - nudged["assim"][i]) < 1e-6


def _head_data(n, d=16, shift=0.0, seed=0):
    rng = np.random.default_rng(seed)
    z = rng.normal(size=(n, d))
    base = rng.normal(size=n)
    y = base + 0.3 * z[:, 0] + shift + rng.normal(0, 0.05, n)
    return z, base, y


def test_tft_head_finetune_learns_farm_and_replay_limits_forgetting():
    from app.ml.headtune import finetune_head, head_quantiles, pinball
    d = 16
    W0 = np.zeros((3, d)); W0[1, 0] = 0.3; b0 = np.array([-1.0, 0.0, -1.0])  # "pretrained" head
    zr, br, yr = _head_data(1024, d, seed=1)                                  # base data (replay buffer)
    zf, bf, yf = _head_data(30, d, shift=0.4, seed=2)                         # farm: systematic offset
    before_farm = pinball(head_quantiles(zf, bf, W0, b0), yf)
    W_no, b_no = finetune_head(zf, bf, yf, W0, b0, replay=None, l2sp=0.0)
    W_mix, b_mix = finetune_head(zf, bf, yf, W0, b0, replay=(zr, br, yr))
    assert pinball(head_quantiles(zf, bf, W_mix, b_mix), yf) < before_farm      # adapts to the farm
    base_no = pinball(head_quantiles(zr, br, W_no, b_no), yr)
    base_mix = pinball(head_quantiles(zr, br, W_mix, b_mix), yr)
    base_0 = pinball(head_quantiles(zr, br, W0, b0), yr)
    assert base_mix < base_no                     # mixing base data reduces forgetting
    assert base_mix - base_0 < 0.5 * (base_no - base_0)
    W_same, b_same = finetune_head(zf, bf, yf, W0, b0, steps=0)
    assert np.allclose(W_same, W0) and np.allclose(b_same, b0)


def test_parcel_forecast_offers_finetuned_tft_candidate():
    from app.ml import forecaster as fc
    from app.ml.headtune import replay_sample
    rng = np.random.default_rng(5)
    n, d = 40, 16
    emb = rng.normal(size=(n, d))
    q50 = 0.4 + 0.05 * rng.normal(size=n)
    y = 10 + 50 * q50 + rng.normal(0, 0.5, n)          # sensor % vol linearly related to the model scale
    buf = {"emb": rng.normal(size=(50, 14, d)).astype(np.float16), "base": rng.normal(size=50).astype(np.float32),
           "y": rng.normal(size=(50, 14)).astype(np.float32)}
    W0 = np.zeros((3, d)); b0 = np.array([-1.0, 0.0, -1.0])
    tft = {"base": (q50 - 0.49) / 0.135, "base_now": 0.0, "mu": 0.49, "sd": 0.135,
           "replay": {"sample": replay_sample(buf, 64), "W0": W0, "b0": b0}}
    method, scores, test_days, values = fc._parcel_forecast(y, q50, emb, np.full(14, 0.45), rng.normal(size=(14, d)), tft)
    assert fc.TFT_METHOD in scores and test_days > 0
    assert np.all(np.isfinite(values)) and values.shape == (14,)


def test_season_ranges_and_top_measures_prefer_now():
    from app.analysis.recommend import _ranges, _season, top_measures
    assert _ranges((10, 11, 12, 1, 2, 3)) == "X–III"
    assert _ranges((3, 4, 5, 8, 9, 10)) == "III–V, VIII–X"
    winter = {"category": "retencja", "priority": 2, "level": 2, "title": "Sterowany odpływ z drenowania i rowów (zastawki)"}
    summer = {"category": "agrotechnika", "priority": 1, "level": 1, "title": "Wysiej międzyplon po zbiorach"}
    for r in (winter, summer):
        _season(r, 11)
    assert winter["timing"]["now"] and not summer["timing"]["now"]
    top = top_measures({"agrotechnika": [summer], "retencja": [winter]}, n=1)
    assert top == [winter]  # doable in November wins over a more important summer measure
    assert top_measures({"agrotechnika": [summer], "retencja": []}, n=1) == [summer]  # nothing fits -> plan it


def test_irrigation_policy_by_crop():
    from app.analysis.crops import CROPS, irrigation_policy
    assert irrigation_policy(CROPS["ziemniak"])["need"] == "wysoka"
    assert irrigation_policy(CROPS["zboza_ozime"])["need"] == "niska"
    assert irrigation_policy(CROPS["zboza_ozime"])["max_dose_mm"] < irrigation_policy(CROPS["ziemniak"])["max_dose_mm"]


def test_data_quality_ages_and_uncertainty():
    import datetime as dt
    from app.analysis import dataquality as dq
    # freshness decays with age, uncertainty grows with age (cyber-physical data quality)
    assert dq._q(0, 10) == 100 and dq._q(10, 10) < dq._q(3, 10)
    assert dq._sigma(8, 0.5, 20) > dq._sigma(8, 0.5, 0) == 8
    D = dt.date(2025, 7, 1)
    dates = [D - dt.timedelta(days=i) for i in range(5, -1, -1)]
    met = {"source": {"precip": [1, 1, 1, 1, 2, 2]}, "shares_last_365d": {"precip": {"IMGW (pomiary stacyjne)": 0.95}}}
    sit = {"score": 40, "components": {"water_balance": {"score": 30, "weight": 0.5},
                                       "kbw": {"score": 50, "weight": 0.5},
                                       "satellite": {"score": None, "label": "brak zdjęcia"}}}
    out = dq.assess(D=D, today=dt.date(2025, 7, 1), dates=dates, met=met,
                    imgw_s={"stations": {"precip": [{"distance_km": 10}]}}, arch_meta={}, res={"power": True},
                    sat={}, s1_info={}, terr={"source": "Copernicus DEM"}, iung={"x": 1}, prof={}, bon={}, lu={},
                    situation=sit, errors={}, recent=True, planting_given=False, compaction_level="none", ml=None)
    u = out["index_uncertainty"]
    assert u["low"] < 40 < u["high"] and u["low"] % 5 == 0 and u["high"] % 5 == 0
    assert any("Sentinel-2" in m for m in out["missing"])  # missing data stated explicitly
    assert any("siewu" in m for m in out["not_considered"])
