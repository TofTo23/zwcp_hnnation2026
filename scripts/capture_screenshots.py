#!/usr/bin/env python3
"""Run a lightweight static/mock server and capture screenshots using Playwright."""
import http.server
import json
import os
import socketserver
import threading
import time
from playwright.sync_api import sync_playwright

PORT = 9876
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))

DEMO_CROPS = [
    {"id": "ziemniak", "name": "Ziemniak (średniopóźny)"},
    {"id": "ziemniak_wczesny", "name": "Ziemniak wczesny"},
    {"id": "zboza_ozime", "name": "Zboża ozime (pszenica, żyto)"},
    {"id": "zboza_jare", "name": "Zboża jare (jęczmień, owies)"},
    {"id": "kukurydza_ziarno", "name": "Kukurydza na ziarno"},
    {"id": "kukurydza_kiszonka", "name": "Kukurydza na kiszonkę"},
    {"id": "rzepak_ozimy", "name": "Rzepak ozimy"},
    {"id": "burak_cukrowy", "name": "Burak cukrowy"},
    {"id": "truskawka", "name": "Truskawka"},
    {"id": "jablka", "name": "Sad jabłoniowy"},
    {"id": "trawy_laka", "name": "Łąki i pastwiska (TUZ)"}
]

DEMO_PARCEL = {
    "id": "141201_1.0001.273/12",
    "parcel": "273/12",
    "region": "Zielonka",
    "commune": "Zielonka",
    "voivodeship": "mazowieckie",
    "area_ha": 14.85,
    "geometry": {
        "type": "Polygon",
        "coordinates": [[[21.15, 52.30], [21.162, 52.301], [21.160, 52.309], [21.148, 52.308], [21.15, 52.30]]]
    }
}

DEMO_REPORT = {
    "id": "rep_2026_zielonka_7f9a2",
    "parcel": DEMO_PARCEL,
    "crop": {"id": "ziemniak", "name": "Ziemniak (średniopóźny)"},
    "analysis_date": "2026-06-18",
    "generated_at": "2026-06-18T10:15:00Z",
    "timings_s": {"total": 1.4, "sources_s": {"imgw": 0.2, "sentinel": 0.5, "nmt": 0.4}},
    "horizon_kind": "prognoza 14 dni (Open-Meteo)",
    "landuse": {
        "is_agricultural": True,
        "label": "R (grunty orne)",
        "detail": "Użytek rolny potwierdzony w EGiB (GUGiK)"
    },
    "advice": {
        "decision": "now",
        "headline": "Nawadniaj dzisiaj: ok. 25 mm netto",
        "reason": "W strefie korzeni pozostało tylko 34% wody dostępnej (próg stresu: 50%). Najbliższe 4 dni bez deszczu przy wysokim parowaniu (4,6 mm/d).",
        "water_pct": 34,
        "water_label": "Woda dostępna dla roślin",
        "dose_net_mm": 25,
        "dose_gross_mm": 33,
        "method": "deszczownia szpulowa",
        "m3_per_ha": 330,
        "m3_parcel": 4900,
        "rain_next3_mm": 0,
        "rain_next14_mm": 14,
        "et0_next7_mm": 32,
        "forecast_source": "prognoza",
        "stage": "faza środkowa (zawiązywanie i wzrost bulw)",
        "tip": "Podlewaj nocą lub wcześnie rano (04:00-08:00), aby zredukować straty parowania o 25-30%.",
        "notes": [
            "Zalecana dawka nie przekracza pojemności łatwo dostępnej (RAW = 28 mm) – woda nie przesiąknie poza zasięg korzeni."
        ],
        "events": [
            {"date": "2026-06-18", "net_mm": 25, "gross_mm": 33},
            {"date": "2026-06-25", "net_mm": 20, "gross_mm": 27}
        ],
        "comparison": {
            "net_mm": 25,
            "expected": {
                "now": {"water_m3": 4900, "stress_days": 0},
                "wait": {"water_m3": 5400, "stress_days": 2}
            },
            "dry": {
                "now": {"water_m3": 4900, "stress_days": 0},
                "wait": {"water_m3": 6200, "stress_days": 3}
            },
            "rain_48h": {
                "prob_pct": 62,
                "precip_mm": 6.4,
                "source": "Open-Meteo (ECMWF/ICON)",
                "days": [
                    {"date": "2026-06-19", "prob_pct": 45, "precip_mm": 4.2},
                    {"date": "2026-06-20", "prob_pct": 30, "precip_mm": 2.2}
                ]
            }
        }
    },
    "step1_assessment": {
        "situation": {
            "score": 38,
            "level": "warning",
            "label": "Umiarkowany niedobór wilgoci w strefie korzeni",
            "confidence": "wysoka",
            "spread": 12,
            "components": {
                "water_balance": {"score": 34, "label": "34% wody dostępnej", "source": "bilans FAO-56", "weight": 0.35},
                "kbw": {"score": 42, "label": "KBW -112 mm", "source": "IUNG SMSR", "weight": 0.25},
                "spi90": {"score": 40, "label": "SPI-90: -0.85 (sucho)", "source": "IMGW", "weight": 0.15},
                "satellite": {"score": 36, "label": "NDMI: 0.18 (obniżone)", "source": "Sentinel-2", "weight": 0.25}
            }
        },
        "water_balance": {
            "in_season": True,
            "rel_water_pct": 34,
            "dr_mm": 32,
            "taw_root_mm": 48,
            "stage_name": "faza środkowa (zawiązywanie bulw)",
            "kc": 1.15,
            "root_depth_m": 0.55,
            "cn2": 74
        },
        "causes": [
            "Opad w ostatnich 30 dniach wyniósł 22 mm wobec normy 65 mm (-66%).",
            "Wysokie parowanie potencjalne ET0 (średnio 4.4 mm/d) w fazie największego zapotrzebowania ziemniaka (Kc=1.15).",
            "Lekka gleba (kat. II IUNG) o ograniczonej pojemności wodnej strefy korzeniowej."
        ],
        "kbw_current_period": {
            "period": "11.V – 10.VII",
            "precip_mm": 54,
            "et0_mm": 166,
            "kbw_mm": -112,
            "threshold_mm": -100,
            "drought": True
        },
        "vulnerability": {
            "level": "wysoki",
            "n_seasons": 10,
            "kbw_drought_years": [2018, 2019, 2020, 2022, 2024],
            "kbw_years_considered": [2016, 2017, 2018, 2019, 2020, 2021, 2022, 2023, 2024, 2025],
            "risk_period_text": "czerwiec – lipiec",
            "median_yield_reduction_pct": 28,
            "worst_year": 2019,
            "worst_yield_reduction_pct": 46,
            "irrigation_need_median_mm": 140,
            "irrigation_need_p80_mm": 195,
            "monthly_stress": {
                "5": {"probability": 0.3},
                "6": {"probability": 0.7},
                "7": {"probability": 0.8},
                "8": {"probability": 0.4}
            },
            "seasons": [
                {"year": 2025, "precip_mm": 210, "etc_mm": 360, "deficit_mm": 150, "stress_days": 18, "yield_reduction_pct": 22, "irrigation_need_mm": 120},
                {"year": 2024, "precip_mm": 165, "etc_mm": 385, "deficit_mm": 220, "stress_days": 31, "yield_reduction_pct": 38, "irrigation_need_mm": 185},
                {"year": 2023, "precip_mm": 260, "etc_mm": 340, "deficit_mm": 80, "stress_days": 8, "yield_reduction_pct": 10, "irrigation_need_mm": 60},
                {"year": 2022, "precip_mm": 180, "etc_mm": 375, "deficit_mm": 195, "stress_days": 27, "yield_reduction_pct": 34, "irrigation_need_mm": 160}
            ]
        },
        "soil": {
            "iung": {
                "dominant_label": "Kategoria II – gleba średnia (piasek gliniasty, glina lekka)",
                "parcel_shares": {"kat_2": 0.85, "kat_1": 0.15}
            },
            "profile": {
                "taw_100cm_mm": 115,
                "texture_class": "Sandy Loam",
                "sand_topsoil_pct": 62,
                "clay_topsoil_pct": 14,
                "soc_topsoil_pct": 1.4,
                "hsg": "B"
            }
        },
        "terrain": {
            "source": "Numeryczny Model Terenu NMT 1m (GUGiK)",
            "elevation_min": 102.4,
            "elevation_max": 108.1,
            "slope_mean_pct": 2.4,
            "slope_p90_pct": 4.8,
            "downslope_direction": "południowy wschód",
            "depression_share": 0.042,
            "depression_volume_m3": 450,
            "features": {
                "type": "FeatureCollection",
                "features": [
                    {
                        "type": "Feature",
                        "geometry": {"type": "Polygon", "coordinates": [[[21.154, 52.303], [21.157, 52.303], [21.156, 52.306], [21.154, 52.303]]]},
                        "properties": {"kind": "depression", "area_m2": 620, "max_depth_m": 0.45, "volume_m3": 180}
                    },
                    {
                        "type": "Feature",
                        "geometry": {"type": "LineString", "coordinates": [[21.152, 52.306], [21.155, 52.304], [21.158, 52.302]]},
                        "properties": {"kind": "flow_path"}
                    },
                    {
                        "type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [21.158, 52.302]},
                        "properties": {"kind": "outlet", "contributing_area_m2": 42000}
                    }
                ]
            }
        },
        "satellite": {
            "latest": {
                "date": "2026-06-15",
                "age_days": 3,
                "ndvi": 0.74,
                "ndvi_expected": 0.78,
                "ndmi": 0.18,
                "ndmi_class": "umiarkowane uwodnienie (początek deficytu)",
                "ndmi_anomaly_z": -1.2,
                "ndvi_anomaly_z": -0.5,
                "canopy_comment": "Łan dobrze rozwinięty, widoczny łagodny spadek turgoru liści"
            }
        }
    },
    "step2_recommendations": {
        "retencja": [
            {
                "title": "Budowa niecki retencyjnej w naturalnym obniżeniu",
                "priority": 1,
                "action": "Wykorzystaj zagłębienie w środkowo-wschodniej części działki (ok. 620 m²) do gromadzenia wód roztopowych i opadów nawalnych.",
                "why": "Z analizy NMT wynika, że w tym miejscu spływa woda z 4,2 ha pola. Pojemność potencjalna: ok. 180-250 m³ wody do wtórnego wsiąkania.",
                "effect": "Podniesienie poziomu wilgotności podglebia w promieniu 40 m w sezonie letnim.",
                "when": "Po zbiorach, jesień 2026",
                "ref": "KOWR Program Retencji Wodnej, Dz.U. 2021 poz. 1904",
                "map_feature": "depression"
            },
            {
                "title": "Zadrzewienie śródpolne w strefie odpływu",
                "priority": 2,
                "action": "Zasadź pas krzewów i drzew w punkcie odpływu przy południowo-wschodniej miedzy.",
                "why": "Punkt odpływu odprowadza rocznie szacunkowo ok. 350-400 m³ spływu powierzchniowego poza granice działki.",
                "effect": "Ograniczenie erozji wodnej, zmniejszenie prędkości wiatru o 35% i spowolnienie parowania.",
                "when": "Wczesna wiosna lub jesień",
                "ref": "Ekoschemat Retencjonowanie wody na TUZ / pasy kwietne",
                "map_feature": "outlet"
            }
        ],
        "agrotechnika": [
            {
                "title": "Płytka uprawka pożniwna (zerwanie parowania kapilarnego)",
                "priority": 1,
                "action": "Po zbiorach niezwłocznie wykonaj płytką podorywkę (na głębokość 5-7 cm).",
                "why": "W warunkach suszy glebowej nieosłonięte pole traci do 2-3 mm wody dziennie wyłącznie na parowanie kapilarne.",
                "effect": "Zatrzymanie 15-25 mm wilgoci w głębszych warstwach profilu glebowego.",
                "when": "Bezpośrednio po zbiorze",
                "ref": "IUNG-PIB Kodeks Dobrej Praktyki Rolniczej"
            }
        ],
        "monitoring": [
            {
                "title": "Instalacja tensjometru lub sondy wilgotności gleby",
                "priority": 2,
                "action": "Umieść czujnik na głębokości 20 cm i 40 cm w strefie o średniej miąższości gleby.",
                "why": "Pozwoli na douczenie modelu AI w aplikacji HydroPlon do specyfiki Twojego pola.",
                "effect": "Zmniejszenie błędu wyznaczenia optymalnego terminu nawadniania o 40%.",
                "when": "Przed rozpoczęciem intensywnego nawadniania"
            }
        ]
    },
    "step3_irrigation": {
        "plan": {
            "irrigate_now": True,
            "dose_net_mm": 25,
            "dose_gross_mm": 33,
            "efficiency": 0.75,
            "method": "deszczownia szpulowa",
            "events": [
                {"date": "2026-06-18", "net_mm": 25, "gross_mm": 33},
                {"date": "2026-06-25", "net_mm": 20, "gross_mm": 27}
            ]
        },
        "recommendations": [
            {
                "title": "Dawka 25 mm zoptymalizowana pod pojemność RAW",
                "priority": 1,
                "action": "Ustaw deszczownię na dawkę 33 mm brutto (sprawność 75%). Zapewni to 25 mm wody w zasięgu korzeni.",
                "why": "Głębsze nawodnienie spowodowałoby grawitacyjny odpływ wody w podglebie i wypłukiwanie azotu.",
                "effect": "Ochrona zawiązków bulw przed deformacją (parchem zwykłym) i utrzymanie potencjału plonowania 45 t/ha."
            }
        ]
    },
    "chart": {
        "dates": ["2026-05-20", "2026-05-27", "2026-06-03", "2026-06-10", "2026-06-18", "2026-06-25", "2026-07-02"],
        "analysis_index": 4,
        "rel_water": [85, 72, 58, 44, 34, 62, 52],
        "rel_water_plan": [85, 72, 58, 44, 34, 68, 58],
        "threshold": [50, 50, 50, 50, 50, 50, 50],
        "precip": [18, 5, 2, 0, 0, 8, 4],
        "irrigation_plan": [0, 0, 0, 0, 25, 20, 0]
    },
    "data_sources": [
        {"name": "IMGW-PIB", "category": "Meteo & Hydro", "used_for": "Opady dobowe, temperatury, stany wód", "mode": "stacje synoptyczne", "licence": "Otwarte dane publiczne", "status": "ok"},
        {"name": "Sentinel-2 (Copernicus)", "category": "Satelita", "used_for": "Wskaźniki NDVI i NDMI (wilgotność łanu)", "mode": "zobrazowanie 10m", "licence": "Copernicus Open Access", "status": "ok"},
        {"name": "IUNG-PIB SMSR", "category": "Susza & Gleba", "used_for": "Kategorie podatności gleb i progi KBW", "mode": "WMS / Baza wiedzy", "licence": "IUNG-PIB", "status": "ok"},
        {"name": "GUGiK (KIEG & NMT)", "category": "Geodezja / NMT", "used_for": "Granice działki, numeryczny model terenu 1m", "mode": "WMS / ULDK API", "licence": "Ustawa Prawo Geodezyjne", "status": "ok"},
        {"name": "Open-Meteo", "category": "Prognoza pogody", "used_for": "Prognoza opadów i ET0 na 14 dni", "mode": "model ICON-EU / GFS", "licence": "Open-Meteo Non-Commercial", "status": "ok"}
    ],
    "limitations": [
        "Prognoza opadów powyżej 7 dni obarczona jest typową niepewnością modeli numerycznych – przed podlaniem zweryfikuj bieżący radar.",
        "Model terenu nie uwzględnia nowo wykopanych rowów melioracyjnych po dacie ostatniego nalotu lotniczego GUGiK."
    ]
}


class MockHandler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=ROOT, **kwargs)

    def do_GET(self):
        if self.path.startswith("/api/crops"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(DEMO_CROPS, ensure_ascii=False).encode("utf-8"))
            return
        elif self.path.startswith("/api/parcel/search"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps([DEMO_PARCEL], ensure_ascii=False).encode("utf-8"))
            return
        elif "/observations" in self.path:
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps([], ensure_ascii=False).encode("utf-8"))
            return
        elif self.path.startswith("/api/reports/"):
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(DEMO_REPORT, ensure_ascii=False).encode("utf-8"))
            return
        super().do_GET()

    def do_POST(self):
        if self.path == "/api/prepare":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            resp = {
                "landuse": {
                    "is_agricultural": True,
                    "label": "R (grunty orne)",
                    "detail": "Użytek rolny potwierdzony w EGiB (GUGiK)",
                    "source": "GUGiK EGiB"
                },
                "message": "Działka rolna przygotowana do analizy"
            }
            self.wfile.write(json.dumps(resp, ensure_ascii=False).encode("utf-8"))
            return
        elif "/observations" in self.path:
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True}, ensure_ascii=False).encode("utf-8"))
            return
        elif self.path == "/api/analyze":
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.end_headers()
            self.wfile.write(json.dumps(DEMO_REPORT, ensure_ascii=False).encode("utf-8"))
            return
        self.send_response(404)
        self.end_headers()


def start_server():
    server = socketserver.TCPServer(("", PORT), MockHandler)
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    return server


def capture():
    server = start_server()
    time.sleep(1)

    os.makedirs(os.path.join(ROOT, "..", "screenshots"), exist_ok=True)
    ss_dir = os.path.abspath(os.path.join(ROOT, "..", "screenshots"))

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # 1. Desktop Initial State (1440x900)
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        page.goto(f"http://localhost:{PORT}")
        page.wait_for_timeout(2000)
        ss1 = os.path.join(ss_dir, "01_gui_initial_desktop.png")
        page.screenshot(path=ss1, full_page=False)
        print("Captured:", ss1)

        # 2. Select a parcel and a crop
        page.click(".chip-sample")
        page.wait_for_timeout(1500)
        # Click on first crop
        page.locator("#crop-grid button").first.click()
        page.wait_for_timeout(800)
        ss2 = os.path.join(ss_dir, "02_gui_parcel_and_crop_selected.png")
        page.screenshot(path=ss2, full_page=False)
        print("Captured:", ss2)

        # 3. Click analyze and show full report
        page.click("#btn-analyze")
        page.wait_for_timeout(3000)

        # 3a. Focused view of Advice, Agrotech Stats and Watering Tools
        page.locator("#result").scroll_into_view_if_needed()
        page.wait_for_timeout(1000)
        ss_stats = os.path.join(ss_dir, "03_gui_agrotech_stats_and_watering.png")
        page.screenshot(path=ss_stats, full_page=False)
        print("Captured:", ss_stats)

        # 3a-2. Focused view of 3D Terrain & Retention Preview
        t3d = page.locator(".hp-terrain3d-card")
        if t3d.count() > 0:
            t3d.scroll_into_view_if_needed()
            page.wait_for_timeout(800)
            ss_t3d = os.path.join(ss_dir, "06_gui_terrain_3d_preview.png")
            t3d.screenshot(path=ss_t3d)
            print("Captured:", ss_t3d)

        # 3b. Open advanced section and take full page analysis
        page.locator("#advanced summary").click()
        page.wait_for_timeout(1000)
        ss3 = os.path.join(ss_dir, "04_gui_full_report_analysis.png")
        page.screenshot(path=ss3, full_page=True)
        print("Captured:", ss3)

        # 4. Mobile responsive layout with result (390x844 - iPhone style)
        page_mobile = browser.new_page(viewport={"width": 390, "height": 844})
        page_mobile.goto(f"http://localhost:{PORT}")
        page_mobile.wait_for_timeout(2000)
        page_mobile.click(".chip-sample")
        page_mobile.wait_for_timeout(1000)
        page_mobile.click("#btn-analyze")
        page_mobile.wait_for_timeout(3000)
        page_mobile.locator("#result").scroll_into_view_if_needed()
        page_mobile.wait_for_timeout(1000)
        ss5 = os.path.join(ss_dir, "05_gui_mobile_responsive.png")
        page_mobile.screenshot(path=ss5, full_page=False)
        print("Captured:", ss5)

        browser.close()


if __name__ == "__main__":
    capture()
