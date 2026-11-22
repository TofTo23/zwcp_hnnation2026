"""Crop knowledge base.

Crop groups follow the official Polish agricultural drought monitoring system (IUNG-PIB SMSR,
Rozporządzenie MRiRW 11.04.2019) so that KBW drought thresholds can be applied 1:1.

Parameters:
  * Kc (ini/mid/end) and stage lengths – FAO-56 Tables 11-12 (Allen et al. 1998), stage lengths adapted
    to typical Polish sowing/harvest calendars (COBORU / IUNG agrotechnical recommendations).
  * Root depth Zr and depletion fraction p – FAO-56 Table 22 (Zr capped by typical effective rooting
    depth of Polish arable soils).
  * Ky (yield response to water deficit per stage) – FAO-33 (Doorenbos & Kassam 1979) / FAO-66
    (Steduto et al. 2012). Used only for relative yield-loss estimates.
  * Heat thresholds – potato: tuberisation reduced at night temperatures >20 °C, inhibited >25 °C
    (Zinta et al. 2022, Front. Plant Sci. 13:926214); cereals/maize/rape: anthesis heat-stress
    thresholds from literature (Porter & Gawith 1999; Sánchez et al. 2014).
"""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Crop:
    id: str
    name: str
    kbw_group: str
    start_doy: int  # sowing / planting / spring regrowth (perennials, winter crops)
    stages: tuple[int, int, int, int]  # FAO-56 lengths: initial, development, mid-season, late (days)
    kc: tuple[float, float, float]  # Kc ini, mid, end
    zr: tuple[float, float]  # root depth at start, maximum [m]
    p: float  # FAO-56 depletion fraction for no stress (ETc = 5 mm/d)
    ky: tuple[float, float, float, float]  # yield response factor per stage
    tbase: float  # base temperature for thermal time [°C]
    winter: bool = False  # winter crop – sown in autumn (sow_doy), start_doy = spring regrowth
    sow_doy: int | None = None
    perennial: bool = False
    heat: dict = field(default_factory=dict)  # {"tmin_night": x} or {"tmax_day": x} + stage
    critical: str = ""  # description of critical period (PL)
    stage_names: tuple[str, str, str, str] = ("początkowa", "rozwojowa", "środkowa (pełnia)", "końcowa (dojrzewanie)")
    irrigation_typical: str = "deszczownia"
    irrigation_efficiency: float = 0.75
    ndvi_max: float = 0.85
    ky_season: float = 1.0  # FAO-33 seasonal yield response factor
    bare: bool = False  # no crop on the field (fallow / after harvest): bare-soil water balance all year


CROPS: dict[str, Crop] = {
    c.id: c
    for c in [
        # no crop: only bare-soil evaporation, never "in season" – the analysis shows the water stored in the
        # soil and how to keep it; KBW drought thresholds of spring cereals are used as a reference
        Crop("brak", "Brak uprawy (pole bez roślin)", "Zboża jare", 1, (1, 1, 1, 1), (0.30, 0.30, 0.30),
             (0.15, 0.15), 0.50, (0.0, 0.0, 0.0, 0.0), 0.0, critical="brak – pole bez roślin",
             stage_names=("pole bez roślin",) * 4, ndvi_max=0.30, ky_season=0.0, bare=True),
        Crop(
            "ziemniak", "Ziemniak (średniopóźny)", "Ziemniak", 110, (30, 35, 50, 30), (0.50, 1.15, 0.75),
            (0.20, 0.60), 0.35, (0.45, 0.80, 0.70, 0.20), 7.0,
            heat={"tmin_night": 20.0, "stage": (1, 2)},
            critical="zawiązywanie bulw i początek ich przyrostu (ok. 30–80 dni po posadzeniu)",
            stage_names=("sadzenie–wschody", "rozwój łętów, tuberyzacja", "przyrost bulw", "dojrzewanie"),
            ndvi_max=0.88,
            ky_season=1.1,
        ),
        Crop(
            "ziemniak_wczesny", "Ziemniak wczesny (młode ziemniaki)", "Ziemniak", 95, (25, 25, 30, 15),
            (0.50, 1.15, 0.80), (0.20, 0.45), 0.30, (0.45, 0.80, 0.70, 0.20), 7.0,
            heat={"tmin_night": 20.0, "stage": (1, 2)},
            critical="zawiązywanie bulw – płytki system korzeniowy, krótki okres przyrostu",
            stage_names=("sadzenie–wschody", "rozwój łętów, tuberyzacja", "przyrost bulw", "dojrzewanie"),
            ndvi_max=0.85,
            ky_season=1.1,
        ),
        Crop(
            "zboza_ozime", "Zboża ozime (pszenica, żyto, jęczmień, pszenżyto)", "Zboża ozime", 80, (20, 45, 45, 30),
            (0.40, 1.15, 0.30), (0.40, 1.20), 0.55, (0.20, 0.60, 0.50, 0.10), 0.0, winter=True, sow_doy=268,
            heat={"tmax_day": 30.0, "stage": (2,)},
            critical="strzelanie w źdźbło – kłoszenie – kwitnienie (maj–czerwiec)",
            stage_names=("ruszenie wegetacji", "krzewienie–strzelanie w źdźbło", "kłoszenie–kwitnienie–nalewanie", "dojrzewanie"),
            irrigation_typical="rzadko opłacalne (deszczownia)", ndvi_max=0.88,
            ky_season=1.0,
        ),
        Crop(
            "zboza_jare", "Zboża jare (jęczmień, pszenica, owies)", "Zboża jare", 85, (20, 30, 40, 25),
            (0.30, 1.15, 0.25), (0.15, 1.00), 0.55, (0.20, 0.60, 0.50, 0.10), 0.0,
            heat={"tmax_day": 30.0, "stage": (2,)},
            critical="strzelanie w źdźbło – kłoszenie (koniec maja – czerwiec)",
            stage_names=("siew–wschody", "krzewienie–strzelanie w źdźbło", "kłoszenie–nalewanie", "dojrzewanie"),
            irrigation_typical="rzadko opłacalne (deszczownia)", ndvi_max=0.85,
            ky_season=1.1,
        ),
        Crop(
            "kukurydza_ziarno", "Kukurydza na ziarno", "Kukurydza na ziarno", 115, (25, 40, 50, 45),
            (0.30, 1.20, 0.35), (0.15, 1.10), 0.55, (0.40, 1.50, 0.50, 0.20), 6.0,
            heat={"tmax_day": 35.0, "stage": (2,)},
            critical="wiechowanie i pylenie (lipiec) – największa wrażliwość na niedobór wody",
            stage_names=("siew–wschody", "rozwój liści", "wiechowanie–zawiązywanie ziarna", "dojrzewanie"),
            ndvi_max=0.88,
            ky_season=1.25,
        ),
        Crop(
            "kukurydza_kiszonka", "Kukurydza na kiszonkę", "Kukurydza na kiszonkę", 115, (25, 40, 45, 20),
            (0.30, 1.15, 0.50), (0.15, 1.10), 0.55, (0.40, 1.50, 0.50, 0.20), 6.0,
            heat={"tmax_day": 35.0, "stage": (2,)},
            critical="wiechowanie i pylenie (lipiec)",
            stage_names=("siew–wschody", "rozwój liści", "wiechowanie–zawiązywanie ziarna", "dojrzałość woskowa"),
            ndvi_max=0.88,
            ky_season=1.25,
        ),
        Crop(
            "rzepak", "Rzepak ozimy i rzepik", "Rzepak i rzepik", 75, (15, 35, 45, 35),
            (0.40, 1.10, 0.35), (0.40, 1.10), 0.60, (0.30, 0.60, 0.60, 0.20), 3.0, winter=True, sow_doy=237,
            heat={"tmax_day": 29.5, "stage": (2,)},
            critical="kwitnienie i zawiązywanie łuszczyn (kwiecień–maj)",
            stage_names=("ruszenie wegetacji", "pąkowanie", "kwitnienie–rozwój łuszczyn", "dojrzewanie"),
            irrigation_typical="rzadko opłacalne", ndvi_max=0.85,
            ky_season=1.0,
        ),
        Crop(
            "burak", "Burak cukrowy", "Burak cukrowy", 100, (35, 50, 70, 45), (0.35, 1.20, 0.70), (0.15, 1.10),
            0.55, (0.50, 0.80, 0.70, 0.40), 3.0,
            critical="intensywny przyrost korzeni (lipiec–sierpień)",
            stage_names=("siew–wschody", "rozwój rozety", "przyrost korzeni", "gromadzenie cukru"),
            ndvi_max=0.88,
            ky_season=1.0,
        ),
        Crop(
            "straczkowe", "Rośliny strączkowe (groch, bobik, łubin, soja)", "Rośliny strączkowe", 95, (20, 30, 40, 20),
            (0.40, 1.15, 0.35), (0.15, 0.90), 0.40, (0.20, 0.90, 0.70, 0.20), 4.0,
            heat={"tmax_day": 30.0, "stage": (2,)},
            critical="kwitnienie i zawiązywanie strąków (czerwiec)",
            stage_names=("siew–wschody", "rozwój wegetatywny", "kwitnienie–zawiązywanie strąków", "dojrzewanie"),
            ndvi_max=0.85,
            ky_season=1.15,
        ),
        Crop(
            "warzywa", "Warzywa gruntowe (np. kapusta, marchew, cebula)", "Warzywa gruntowe", 121, (30, 35, 50, 20),
            (0.70, 1.05, 0.95), (0.20, 0.60), 0.40, (0.20, 0.70, 0.70, 0.40), 5.0,
            critical="formowanie części użytkowej (główki/korzenia)",
            irrigation_typical="linia kroplująca lub deszczownia", irrigation_efficiency=0.85, ndvi_max=0.82,
            ky_season=0.95,
        ),
        Crop(
            "truskawki", "Truskawki", "Truskawki", 91, (20, 30, 50, 60), (0.40, 0.85, 0.75), (0.20, 0.30), 0.20,
            (0.30, 0.80, 0.70, 0.40), 5.0, perennial=True,
            critical="kwitnienie i dojrzewanie owoców (maj–czerwiec) oraz zawiązywanie pąków (sierpień–wrzesień)",
            stage_names=("ruszenie wegetacji", "kwitnienie", "owocowanie", "regeneracja, zawiązywanie pąków"),
            irrigation_typical="linia kroplująca", irrigation_efficiency=0.90, ndvi_max=0.75,
            ky_season=1.0,
        ),
        Crop(
            "drzewa_owocowe", "Drzewa owocowe (sad z murawą)", "Drzewa owocowe", 105, (20, 70, 90, 30),
            (0.50, 1.20, 0.95), (0.60, 1.20), 0.50, (0.20, 0.80, 0.70, 0.30), 5.0, perennial=True,
            critical="opadanie czerwcowe zawiązków i wzrost owoców (czerwiec–sierpień)",
            stage_names=("kwitnienie", "wzrost pędów i zawiązków", "wzrost owoców", "dojrzewanie, zawiązywanie pąków"),
            irrigation_typical="linia kroplująca / mikrozraszanie", irrigation_efficiency=0.90, ndvi_max=0.80,
            ky_season=1.0,
        ),
        Crop(
            "krzewy_owocowe", "Krzewy owocowe (porzeczka, agrest, borówka, malina)", "Krzewy owocowe", 100,
            (20, 50, 75, 60), (0.30, 1.05, 0.50), (0.40, 0.60), 0.50, (0.20, 0.80, 0.70, 0.30), 5.0, perennial=True,
            critical="kwitnienie i wzrost owoców (maj–lipiec)",
            irrigation_typical="linia kroplująca", irrigation_efficiency=0.90, ndvi_max=0.80,
            ky_season=1.0,
        ),
        Crop(
            "chmiel", "Chmiel", "Chmiel", 115, (25, 40, 80, 10), (0.30, 1.05, 0.85), (0.40, 1.10), 0.50,
            (0.20, 0.80, 0.70, 0.20), 5.0, perennial=True,
            critical="kwitnienie i formowanie szyszek (lipiec–sierpień)",
            irrigation_typical="linia kroplująca", irrigation_efficiency=0.90, ndvi_max=0.85,
            ky_season=1.0,
        ),
        Crop(
            "tyton", "Tytoń", "Tytoń", 135, (20, 30, 30, 30), (0.50, 1.15, 0.80), (0.20, 0.80), 0.50,
            (0.20, 0.90, 0.70, 0.30), 8.0,
            critical="szybki wzrost liści (lipiec)",
            ndvi_max=0.85,
            ky_season=0.9,
        ),
    ]
}

BARE_SOIL_KC = 0.35  # FAO-56 Fig. 29 – infrequent wetting, medium soils (approximation)
BARE_SOIL_ZR = 0.30  # m – evaporative/tilled layer


# Crop picker groups (agronomic families, in the order a farmer looks for them)
CROP_GROUPS = [
    ("Zboża i kukurydza", ["zboza_ozime", "zboza_jare", "kukurydza_ziarno", "kukurydza_kiszonka"]),
    ("Okopowe", ["ziemniak_wczesny", "ziemniak", "burak"]),
    ("Oleiste i strączkowe", ["rzepak", "straczkowe"]),
    ("Warzywa i truskawki", ["warzywa", "truskawki"]),
    ("Sady i krzewy owocowe", ["drzewa_owocowe", "krzewy_owocowe"]),
    ("Uprawy specjalne", ["chmiel", "tyton"]),
]


def crop_list() -> list[dict]:
    order = [(g, cid) for g, ids in CROP_GROUPS for cid in ids if cid in CROPS]
    seen = {cid for _, cid in order}
    order += [("Inne", cid) for cid in CROPS if cid not in seen]
    return [
        {
            "id": c.id,
            "name": c.name,
            "group": g,
            "kbw_group": c.kbw_group,
            "default_start_doy": c.start_doy,
            "winter": c.winter,
            "perennial": c.perennial,
        }
        for g, c in ((g, CROPS[cid]) for g, cid in order) if not c.bare
    ]


# Irrigation need of the crop group (Polish practice, IUNG-PIB / ITP Falenty; FAO-33 Ky):
#   wysoka  – potato, vegetables, strawberries, orchards, hops, tobacco: high value per ha, shallow roots,
#             irrigation usually pays off -> irrigate early (before the RAW threshold) with full doses;
#   srednia – maize, sugar beet: irrigate at the FAO-56 RAW threshold, moderate doses;
#   niska   – cereals, rapeseed, legumes: irrigation rarely pays off -> only a small rescue dose in the
#             critical stages (development, mid-season) after a deep depletion.
IRRIGATION_NEED = {
    "ziemniak": "wysoka", "ziemniak_wczesny": "wysoka", "warzywa": "wysoka", "truskawki": "wysoka",
    "drzewa_owocowe": "wysoka", "krzewy_owocowe": "wysoka", "chmiel": "wysoka", "tyton": "wysoka",
    "kukurydza_ziarno": "srednia", "kukurydza_kiszonka": "srednia", "burak": "srednia",
    "brak": "niska", "zboza_ozime": "niska", "zboza_jare": "niska", "rzepak": "niska", "straczkowe": "niska",
}
IRRIGATION_POLICY = {
    "wysoka": {"trigger_fraction": 0.8, "max_dose_mm": 35.0, "stages": None, "label": "wysokie",
               "text": "uprawa wymaga wody – nawadnianie zwykle się opłaca; podlewaj zanim pojawi się stres, "
                       "pełnymi dawkami"},
    "srednia": {"trigger_fraction": 1.0, "max_dose_mm": 30.0, "stages": None, "label": "średnie",
                "text": "nawadniaj dopiero po przekroczeniu progu wody łatwo dostępnej, najważniejszy jest "
                        "okres krytyczny"},
    "niska": {"trigger_fraction": 1.4, "max_dose_mm": 20.0, "stages": (1, 2), "label": "niskie",
              "text": "nawadnianie zwykle się nie opłaca – tylko mała dawka ratunkowa w fazie krytycznej przy "
                      "silnym przesuszeniu; ważniejsze jest zatrzymanie wody w glebie"},
}


def irrigation_policy(crop: Crop) -> dict:
    need = IRRIGATION_NEED.get(crop.id, "srednia")
    return {"need": need, **IRRIGATION_POLICY[need]}
