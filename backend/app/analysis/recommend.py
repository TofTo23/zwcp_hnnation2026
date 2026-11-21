"""Steps 2 and 3 – retention, agrotechnical and irrigation recommendations.

Every recommendation is generated only from the assessment computed for this parcel and carries:
  why    – the parcel-specific data that triggered it (numbers),
  effect – the expected effect (quantified where the literature allows it),
  ref    – the scientific / legal basis.
No recommendation is emitted when the data needed to justify it are missing.

Cost hierarchy of the non-irrigation measures (`level`, shown in this order to the farmer):
  1 – soil and agrotechnics (cheapest, fastest effect),
  2 – landscape, terrain (NMT) and protection of the neighbourhood,
  3 – investments (small retention reservoir) – only with a strong, chronic deficit.
`benefit` is a one-line, number-based effect; `top` = 2–3 key measures ordered from the cheapest.
"""
from __future__ import annotations

import datetime as dt

from .crops import Crop

CEREAL_LIKE = {"zboza_ozime", "zboza_jare", "rzepak", "straczkowe"}
DRIP_CROPS = {"warzywa", "truskawki", "drzewa_owocowe", "krzewy_owocowe", "chmiel"}
POTATO = {"ziemniak", "ziemniak_wczesny"}


LEVEL_NAMES = {1: "Gleba i agrotechnika", 2: "Krajobraz, teren i sąsiedztwo", 3: "Inwestycja"}
DEFAULT_LEVEL = {"agrotechnika": 1, "retencja": 2}


def _r(cat, prio, title, action, why, effect=None, when=None, ref=None, feature=None, level=None, benefit=None):
    lvl = level or DEFAULT_LEVEL.get(cat)
    return {"category": cat, "priority": prio, "title": title, "action": action, "why": why, "effect": effect,
            "when": when, "ref": ref, "map_feature": feature, "level": lvl,
            "level_name": LEVEL_NAMES.get(lvl), "benefit": benefit}


def top_measures(recs: dict, n: int = 3) -> list[dict]:
    """2–3 key non-irrigation measures: the best of each cost level first, then the next most important,
    shown from the cheapest (level 1) to the investment (level 3)."""
    cands = [r for k in ("agrotechnika", "retencja") for r in recs.get(k, [])]
    if not cands:
        return []
    cands.sort(key=lambda r: (r["priority"], r["level"] or 9))
    top = []
    for lvl in (1, 2, 3):
        best = next((r for r in cands if r["level"] == lvl), None)
        if best and (lvl < 3 or best["priority"] <= 2):
            top.append(best)
    for r in cands:
        if len(top) >= n:
            break
        if r not in top:
            top.append(r)
    return sorted(top[:n], key=lambda r: (r["level"] or 9, r["priority"]))


def build(ctx: dict) -> dict:
    crop: Crop = ctx["crop"]
    iung = ctx.get("iung") or {}
    prof = ctx.get("profile") or {}
    terr = ctx.get("terrain") or {}
    vul = ctx.get("vulnerability") or {}
    sit = ctx.get("situation") or {}
    wbs = ctx.get("wb_state") or {}
    plan = ctx.get("irrigation_plan") or {}
    sat = (ctx.get("satellite") or {}).get("latest") or {}
    hydro = ctx.get("hydro") or {}
    area = ctx.get("area_ha") or 1.0
    in_season = wbs.get("in_season", False)
    cat = iung.get("dominant_category")
    shares = iung.get("parcel_shares", {})
    recs = {"retencja": [], "agrotechnika": [], "nawadnianie": [], "monitoring": []}
    runoff = ctx.get("runoff_mm_year")
    dp = ctx.get("deep_percolation_mm_year")

    # ---------------- RETENTION ----------------
    feats = (terr.get("features") or {}).get("features", [])
    deps = [f for f in feats if f["properties"].get("kind") == "depression" and f["properties"].get("volume_m3", 0) >= 20]
    if deps:
        d = deps[0]["properties"]
        tot = sum(f["properties"]["volume_m3"] for f in deps)
        recs["retencja"].append(_r(
            "retencja", 1, "Zatrzymaj wodę w naturalnym zagłębieniu terenu",
            f"Na mapie zaznaczono {len(deps)} bezodpływowe zagłębienie(a) – największe ok. {d['area_m2']} m², "
            f"głębokość do {d['max_depth_m']} m. Pozostaw je jako okresowe zastoisko/mokradło śródpolne albo "
            "pogłęb do płytkiego zbiornika (oczka wodnego) zbierającego wodę z roztopów i ulew.",
            f"Analiza NMT ({terr.get('source')}): łączna pojemność zagłębień ok. {tot} m³ wody "
            f"(≈ {tot / max(area, 0.01) / 10:.0f} mm w przeliczeniu na powierzchnię działki).",
            effect=f"Retencja do ~{tot} m³ na każde pełne napełnienie; zasilanie wód gruntowych w otoczeniu.",
            when="prace ziemne jesienią lub zimą (poza okresem wegetacji i lęgów ptaków)",
            ref="Zbiornik bez piętrzenia do 1000 m² i 3 m głębokości (min. 4 m od granicy działki) – "
                "zgłoszenie wodnoprawne (Prawo wodne, art. 394); wsparcie: programy retencji ARiMR/WFOŚiGW.",
            feature="depression", level=2,
            benefit=f"do ok. {tot} m³ wody przy każdym napełnieniu (≈ {tot / max(area, 0.01) / 10:.0f} mm na działce)"))
    slope90 = terr.get("slope_p90_pct")
    outlets = [f for f in feats if f["properties"].get("kind") == "outlet"]
    if runoff is not None and (runoff >= 8 or (slope90 or 0) >= 4):
        ca = outlets[0]["properties"]["contributing_area_m2"] / 10_000 if outlets else None
        direction = terr.get("downslope_direction")
        recs["retencja"].append(_r(
            "retencja", 1 if runoff >= 20 else 2, "Spowolnij spływ powierzchniowy z działki",
            "Wykonuj uprawę i siew w poprzek stoku"
            + (f" (spadek terenu w kierunku {direction})" if direction else "")
            + ". W miejscu odpływu wody z pola (punkt na mapie) załóż pas buforowy z trwałej roślinności "
              "(5–10 m) lub niski wał/bruzdę chłonną; w ziemniakach stosuj bruzdowanie międzyrzędzi "
              "(poprzeczne progi – tzw. tied ridges).",
            f"Szacowany spływ powierzchniowy (SCS-CN, CN={ctx.get('cn2', 0):.0f}) średnio {runoff:.0f} mm/rok "
            f"(≈ {runoff * 10:.0f} m³/ha); spadki: 90% działki < {slope90} %"
            + (f"; do głównego punktu odpływu spływa woda z ok. {ca:.1f} ha" if ca else "") + ".",
            effect="Pasy buforowe i bruzdowanie ograniczają spływ i erozję, zwiększając infiltrację wody na polu.",
            when="przy najbliższej uprawie przedsiewnej; bruzdowanie zaraz po obsypaniu redlin",
            ref="USDA-NRCS TR-55 (Curve Number); Kodeks Dobrej Praktyki Rolniczej; ekoschemat 'Uprawa wzdłuż "
                "konturów / pasy buforowe' (PS WPR 2023–2027).",
            feature="outlet", level=2,
            benefit=f"spływ ok. {runoff:.0f} mm/rok (≈ {runoff * 10:.0f} m³/ha) – do zatrzymania na polu"))
    if cat in (3, 4, 5) or (dp is not None and dp >= 80):
        recs["retencja"].append(_r(
            "retencja", 2, "Sterowany odpływ z drenowania i rowów (zastawki)",
            "Jeżeli działka jest zdrenowana lub odwadniana rowem melioracyjnym – zamykaj zastawki/piętrzenie po "
            "zbiorach i zimą, otwieraj krótko przed wiosennymi pracami polowymi (tylko na czas potrzebny do "
            "wjazdu maszyn). Współpracuj ze spółką wodną.",
            (f"Nadwyżka wody przesiąkająca poza strefę korzeni w okresie pozawegetacyjnym: średnio {dp:.0f} mm/rok "
             if dp is not None else "")
            + (f"; gleba kat. {iung.get('category_roman')} (cięższa, często drenowana)." if cat in (3, 4) else "."),
            effect="Zatrzymanie w profilu glebowym i rowach części wody z roztopów (typowo kilkadziesiąt mm), "
                   "dostępnej dla roślin wiosną.",
            when="październik–marzec", ref="Kowalewski i in. (ITP) – sterowany drenaż; program 'Retencja korytowa' "
                                          "Wód Polskich.",
            level=2, benefit=(f"część z ok. {dp:.0f} mm/rok wody odpływającej poza korzenie zostaje w glebie"
                              if dp is not None else "kilkadziesiąt mm wody zimowej więcej wiosną"),
        ))
    if float(shares.get("5", 0)) >= 0.2:
        recs["retencja"].insert(0, _r(
            "retencja", 1, "Chroń glebę organiczną przed przesuszeniem",
            "Utrzymuj możliwie wysoki poziom wód gruntowych (piętrzenie na rowach), unikaj głębokiego odwadniania "
            "i orki głębokiej; preferuj trwałe użytki zielone.",
            f"{float(shares['5']) * 100:.0f}% powierzchni działki to gleby organiczne (mapa IUNG-PIB).",
            effect="Przesuszony torf mineralizuje się (murszeje) nieodwracalnie – traci retencję i emituje CO₂.",
            ref="IUNG-PIB; Ilnicki P. 'Torfowiska i torf' (2002).", level=2,
            benefit=f"{float(shares['5']) * 100:.0f}% działki to torf/mursz – zachowana retencja tej części",
        ))
    ctx1 = iung.get("context_1km") or {}
    if ctx1 and ctx1.get("forest", 1) < 0.10 and cat in (1, 2):
        recs["retencja"].append(_r(
            "retencja", 3, "Zadrzewienia śródpolne i pasy wiatrochronne",
            "Rozważ nasadzenie pasa drzew/krzewów na granicy działki prostopadle do przeważających wiatrów "
            "(zachodnich).",
            f"W promieniu 1 km lasy i zadrzewienia zajmują tylko {ctx1['forest'] * 100:.0f}% powierzchni, "
            f"gleba kat. {iung.get('category_roman')} – krajobraz otwarty, silne parowanie.",
            effect="Ograniczenie prędkości wiatru i parowania w pasie do ok. 10–20 wysokości drzew; poprawa "
                   "bilansu wodnego krajobrazu.",
            ref="Ryszkowski L., Kędziora A. – zadrzewienia a bilans wodny krajobrazu rolniczego (ZBŚRiL PAN).",
            level=2, benefit="słabszy wiatr i mniejsze parowanie w pasie do 10–20 wysokości drzew",
        ))
    # neighbourhood: valuable wet habitats next to the parcel (EGiB ring + IUNG 1 km)
    nb = ctx.get("neighborhood") or {}
    near = [t["kind"] for t in nb.get("tuz", [])] + [w["kind"] for w in nb.get("waters", [])]
    org1 = float((ctx1 or {}).get("organic_soils", 0) or 0)
    if near or org1 >= 0.05:
        parts = []
        if nb.get("tuz"):
            parts.append("trwałe użytki zielone (" + "; ".join(
                f"{t['kind']} – {', '.join(t['directions'])}" for t in nb["tuz"]) + ")")
        if nb.get("waters"):
            parts.append("; ".join(f"{w['kind']} – {', '.join(w['directions'])}" for w in nb["waters"]))
        if org1 >= 0.05:
            parts.append(f"gleby organiczne (torfowe, murszowe) na {org1 * 100:.0f}% obszaru w promieniu 1 km")
        recs["retencja"].append(_r(
            "retencja", 2, "Chroń mokre siedliska w sąsiedztwie działki",
            "Od strony łąk, oczek wodnych i rowów zostaw pas buforowy z trwałej roślinności (5–10 m), nie "
            "pogłębiaj rowów odwadniających i nie zaorywuj trwałych użytków zielonych – to naturalne magazyny "
            "wody dla Twojego pola i okolicy.",
            "W sąsiedztwie działki: " + "; ".join(parts) + ".",
            effect="Mokradła, oczka i łąki spowalniają odpływ i zasilają wody gruntowe; pas buforowy chroni je "
                   "przed spływem nawozów.",
            ref="Prawo wodne (zakaz pogarszania stanu wód); norma GAEC 4 (pasy buforowe wzdłuż cieków); "
                "GAEC 2 (ochrona torfowisk i mokradeł), PS WPR 2023–2027.",
            level=2, benefit="pas 5–10 m chroni wodę i siedliska przy " + (near[0] if near else "torfowiskach")))

    # ---------------- AGROTECHNICS ----------------
    soc = prof.get("soc_topsoil_pct")
    taw = prof.get("taw_100cm_mm")
    if cat in (1, 2) or (taw is not None and taw < 140):
        recs["agrotechnika"].append(_r(
            "agrotechnika", 1, "Zwiększ zawartość materii organicznej",
            "Regularnie stosuj obornik/kompost, przyorywaj lub mulczuj słomę, wprowadzaj międzyplony i rośliny "
            "bobowate w płodozmianie.",
            f"Gleba kat. {iung.get('category_roman') or '?'} – woda użyteczna tylko ok. {taw:.0f} mm w warstwie "
            f"0–100 cm" + (f"; C org. w warstwie ornej ok. {soc:.1f}% (SoilGrids)." if soc is not None else "."),
            effect="+1 pkt % C org. zwiększa retencję wody użytecznej średnio o ok. 1,2 mm na każde 10 cm gleby "
                   "(efekt umiarkowany, ale trwały; dodatkowo lepsza struktura i wsiąkanie).",
            ref="Minasny & McBratney 2018, Eur. J. Soil Sci. 69:39–47.",
            level=1, benefit="+1 pkt % C org. ≈ +1,2 mm wody na każde 10 cm gleby",
        ))
    comp = ctx.get("compaction") or {}
    compacted = comp.get("level") not in (None, "none")
    if compacted:
        loss_root = None
        if comp.get("taw_root_zone_uncompacted_mm") is not None and comp.get("taw_root_zone_mm") is not None:
            loss_root = comp["taw_root_zone_uncompacted_mm"] - comp["taw_root_zone_mm"]
        df_txt = f"{comp['df']:.1f}".replace(".", ",")
        why = (f"W opcjach analizy wskazano zagęszczenie {comp['label']} (współczynnik gęstości Saxton–Rawls "
               f"DF = {df_txt}). Dla tej działki model daje: ")
        parts = []
        if loss_root is not None:
            parts.append(f"wody użytecznej w strefie korzeni ({comp['root_depth_m']:.1f} m) mniej o ok. {loss_root:.0f} mm "
                         f"({comp['taw_root_zone_uncompacted_mm']:.0f} → {comp['taw_root_zone_mm']:.0f} mm)")
        if comp.get("ks_0_50cm_mm_h_uncompacted") and comp.get("ks_0_50cm_mm_h") is not None:
            parts.append(f"przewodnictwo nasycone najsłabiej przepuszczalnej warstwy 0–50 cm "
                         f"{comp['ks_0_50cm_mm_h_uncompacted']:.0f} → {comp['ks_0_50cm_mm_h']:.0f} mm/h")
        if comp.get("cn2_uncompacted") is not None:
            ro = ""
            if comp.get("runoff_mm_year") is not None and comp.get("runoff_mm_year_uncompacted") is not None:
                ro = (f", spływ powierzchniowy {comp['runoff_mm_year_uncompacted']:.0f} → "
                      f"{comp['runoff_mm_year']:.0f} mm/rok")
            parts.append(f"CN {comp['cn2_uncompacted']:.0f} → {comp['cn2']:.0f}{ro}")
        if comp.get("stress_days") is not None and comp.get("stress_days_uncompacted") is not None:
            parts.append(f"dni stresu wodnego w sezonie {comp['stress_days_uncompacted']:.0f} → {comp['stress_days']:.0f} "
                         f"(średnio z {comp.get('seasons_compared', 0)} sezonów)")
        recs["agrotechnika"].append(_r(
            "agrotechnika", 1 if comp["level"] == "strong" else 2, "Ogranicz zagęszczenie gleby",
            "Ogranicz liczbę przejazdów i jeźdź stałymi ścieżkami (te same ślady kół przy wszystkich zabiegach); "
            "obniż ciśnienie w oponach (szerokie opony niskociśnieniowe lub koła bliźniacze) i nie wjeżdżaj na "
            "mokrą glebę. Podeszwę płużną rozluźnij głęboszowaniem tylko przy przeschniętej glebie (na wilgotnej "
            "zabieg pogłębia zagęszczenie), a efekt utrwal roślinami o palowym, głębokim korzeniu w płodozmianie "
            "(np. lucerna, rzepak, łubin, rzodkiew oleista w międzyplonie). Sprawdź stan penetrometrem lub szpadlem: "
            "opór powyżej ok. 2 MPa w strefie korzeni ogranicza ich wzrost.",
            why + "; ".join(parts) + ".",
            effect="Rozluźnienie i ochrona przed ponownym ugnieceniem przywracają retencję i wsiąkanie – w modelu tej "
                   "działki to różnica pokazana powyżej (wartości przybliżone).",
            when="głęboszowanie: po zbiorze, latem lub wczesną jesienią przy suchej glebie; ograniczenie przejazdów i "
                 "ciśnienia – przy każdym zabiegu",
            level=1, benefit=(f"+{loss_root:.0f} mm wody dla korzeni po rozluźnieniu gleby" if loss_root
                              else "lepsze wsiąkanie i głębsze korzenie"),
            ref="Blanchy G. i in. 2023, SOIL 9:1–20 (synteza metaanaliz: ruch maszyn zwiększa gęstość gleby i "
                "pogarsza regulację wody); da Silva A.P., Kay B.D., Perfect E. 1994, SSSAJ 58:1775 (LLWR, opór "
                "penetracji ok. 2 MPa); Saxton & Rawls 2006, SSSAJ 70:1569 (DF); USDA-NRCS NEH-630 rozdz. 7.",
        ))
    recs["agrotechnika"].append(_r(
        "agrotechnika", 1 if cat in (1, 2) else 2, "Ogranicz parowanie z gleby – mulcz i uprawa uproszczona",
        "Pozostawiaj resztki pożniwne na powierzchni (≥30% pokrycia), stosuj uprawę bezorkową/pasową, unikaj "
        "orki wiosennej; po siewie na glebach lekkich zastosuj wałowanie (odtworzenie podsiąku kapilarnego)."
        + (" Na glebie zagęszczonej uprawę bezorkową łącz z ograniczeniem przejazdów – bez tego gęstość gleby "
           "może dalej rosnąć (Blanchy i in. 2023)." if compacted else ""),
        "Strata wody przez parowanie z odkrytej gleby jest największa wiosną i po zabiegach uprawowych"
        + (f"; ewapotranspiracja wskaźnikowa w najbliższych 14 dniach: {ctx.get('et0_next14', 0):.0f} mm."
           if (ctx.get("et0_next14") or 0) >= 20 else
           "; teraz parowanie jest małe – zabiegi zaplanuj przed wiosną."),
        effect="Każde 10% pokrycia gleby mulczem organicznym zmniejsza parowanie z powierzchni gleby o ok. 5%.",
        ref="FAO-56 (Allen i in. 1998), rozdz. 11 – mulcze organiczne.",
        level=1, benefit="−5% parowania z gleby na każde 10% pokrycia mulczem",
    ))
    if crop.id in POTATO:
        recs["agrotechnika"].append(_r(
            "agrotechnika", 1, "Ziemniak: odmiana i ochrona okresu tuberyzacji",
            "Na glebach lekkich wybieraj odmiany o głębszym, wydłużonym systemie korzeniowym i większej "
            "tolerancji suszy (np. w badaniach polskich: Gwiazda, Tajfun; wrażliwe: Oberon, Cekin). Utrzymuj "
            "wilgotność gleby powyżej ok. 65–70% wody użytecznej od zawiązywania bulw do pełni ich przyrostu.",
            f"Ziemniak ma płytki system korzeniowy (strefa korzeniowa do {crop.zr[1]:.1f} m); krytyczny okres: "
            f"{crop.critical}. Na tej działce zapas wody łatwo dostępnej w pełni sezonu to ok. "
            f"{wbs.get('raw_mid_mm', 0):.0f} mm.",
            effect="Fotosynteza ziemniaka spada już przy potencjale wody −0,3…−0,5 MPa; niedobór w okresie "
                   "tuberyzacji zmniejsza liczbę bulw, później – ich masę i jakość.",
            ref="Zinta i in. 2022, Front. Plant Sci. 13:926214; Boguszewska-Mańkowska i in. 2020, Am. J. Potato "
                "Res. 97:54–62; FAO-33 (Ky).",
            level=1, benefit=f"zapas wody łatwo dostępnej ok. {wbs.get('raw_mid_mm', 0):.0f} mm – chroń go w tuberyzacji",
        ))
    if crop.id == "zboza_jare" or crop.id == "straczkowe":
        recs["agrotechnika"].append(_r(
            "agrotechnika", 2, "Wczesny siew – wykorzystaj zapas wody zimowej",
            "Wysiewaj możliwie wcześnie, gdy tylko gleba obeschnie; ogranicz liczbę przejazdów uprawowych.",
            f"Największe ryzyko niedoboru na działce: {vul.get('risk_period_text') or 'maj–lipiec'}; wcześniejszy "
            "siew przesuwa krytyczne fazy przed szczyt niedoborów.",
            ref="IUNG-PIB, zalecenia agrotechniczne dla zbóż jarych.",
            level=1, benefit="fazy krytyczne przed szczytem niedoborów wody",
        ))
    if crop.id in ("kukurydza_ziarno", "kukurydza_kiszonka") and cat in (1, 2):
        recs["agrotechnika"].append(_r(
            "agrotechnika", 2, "Kukurydza na glebie lekkiej – wczesność i obsada",
            "Wybieraj mieszańce wcześniejsze (niższa liczba FAO) i umiarkowaną obsadę; siej w wilgotną glebę "
            "(uprawa pasowa ogranicza przesuszenie).",
            f"Gleba kat. {iung.get('category_roman')}; krytyczny okres kukurydzy (wiechowanie) przypada na lipiec.",
            ref="COBORU – Lista Odmian Zalecanych; FAO-33 (Ky=1,5 w okresie kwitnienia).",
            level=1, benefit="mniejsze zużycie wody w krytycznym lipcu",
        ))
    if crop.id in DRIP_CROPS:
        recs["agrotechnika"].append(_r(
            "agrotechnika", 1, "Ściółkowanie rzędów",
            "Ściółkuj rzędy (słoma, kora, agrowłóknina/folia) i utrzymuj wąski pas herbicydowy lub zadarniony "
            "koszony międzyrzędzia.",
            "Uprawy wieloletnie i warzywa mają wysoką wartość plonu i płytki system korzeniowy.",
            effect="Ściółka organiczna ogranicza parowanie z gleby (FAO-56: ok. 5% na każde 10% pokrycia).",
            ref="FAO-56, rozdz. 11.",
            level=1, benefit="−5% parowania z gleby na każde 10% pokrycia",
        ))
    ranking = ctx.get("crop_ranking") or []
    if vul.get("level") == "wysoka" and ranking:
        better = [r for r in ranking if r["share"] < (vul.get("share_years_kbw_drought") or 1) - 0.15][:3]
        if better:
            recs["agrotechnika"].append(_r(
                "agrotechnika", 2, "Dobór upraw do warunków wodnych działki",
                "Rozważ w płodozmianie uprawy rzadziej zagrożone suszą na tej glebie: "
                + ", ".join(f"{r['crop']} ({r['share'] * 100:.0f}% lat z suszą KBW)" for r in better) + ".",
                f"Dla wybranej uprawy susza wg progów KBW wystąpiła w {vul.get('share_years_kbw_drought', 0) * 100:.0f}% "
                f"z ostatnich {len(vul.get('kbw_years_considered', []))} lat.",
                ref="Progi KBW – Rozporządzenie MRiRW z 11.04.2019 (IUNG-PIB SMSR).",
                level=1, benefit=f"susza w {better[0]['share'] * 100:.0f}% lat zamiast "
                                 f"{vul.get('share_years_kbw_drought', 0) * 100:.0f}%",
            ))

    p80 = vul.get("irrigation_need_p80_mm")
    if vul.get("level") == "wysoka" and p80 and p80 >= 80 and vul.get("n_seasons", 0) >= 5:
        vol = p80 * 10 * area / max(crop.irrigation_efficiency, 0.5)
        recs["retencja"].append(_r(
            "retencja", 3, "Mały zbiornik retencyjny – krok ostateczny",
            "Jeśli zabiegi glebowe i zatrzymanie wody w terenie nie wystarczą, rozważ zbiornik retencyjny "
            "(np. w najniższym miejscu działki lub przy punkcie odpływu) zbierający wodę z roztopów i ulew.",
            f"Na tej działce niedobór wody jest chroniczny: susza wystąpiła w "
            f"{vul.get('share_years_kbw_drought', 0) * 100:.0f}% lat, a w roku suchym (80. percentyl) uprawa "
            f"potrzebowałaby ok. {p80:.0f} mm wody z nawadniania.",
            effect=f"Zbiornik ok. {vol:.0f} m³ pokryłby potrzeby nawadniania roku suchego na całej działce.",
            when="projekt i zgłoszenie/pozwolenie wodnoprawne przed sezonem; budowa poza okresem wegetacji",
            ref="Prawo wodne (zgłoszenie do 1000 m² i 3 m głębokości; większe – pozwolenie); dofinansowanie: "
                "programy retencji ARiMR/WFOŚiGW.",
            level=3, benefit=f"ok. {vol:.0f} m³ wody na rok suchy"))

    # ---------------- IRRIGATION (optional step 3) ----------------
    if plan:
        dose_unit = crop.irrigation_typical
        if not in_season:
            recs["nawadnianie"].append(_r(
                "nawadnianie", 3, "Nawadnianie obecnie niezasadne",
                "Poza sezonem wegetacji wybranej uprawy nie nawadniaj; skup się na zatrzymaniu wody zimowej.",
                f"Data analizy {ctx['analysis_date']} – poza okresem wegetacji ({crop.name}). Zapas wody w profilu "
                f"glebowym: {wbs.get('profile_fill_pct', 0):.0f}% pojemności (brakuje ok. {wbs.get('profile_deficit_mm', 0):.0f} mm "
                "do pełnego nasycenia do polowej pojemności wodnej).",
            ))
        elif plan.get("late_stage_stop"):
            recs["nawadnianie"].append(_r(
                "nawadnianie", 3, "Faza dojrzewania – nawadnianie niecelowe",
                "Nie nawadniaj: w fazie dojrzewania niedobór wody ma już niewielki wpływ na plon, a nawadnianie może "
                "opóźnić dojrzewanie i zbiór.",
                f"Faza: {wbs.get('stage_name')}; zużyto {plan['depletion_pct']:.0f}% wody dostępnej w strefie korzeni "
                f"({plan['dr_mm']:.0f} z {plan['taw_mm']:.0f} mm). Wrażliwość plonu na niedobór w tej fazie: "
                f"Ky = {crop.ky[3]:.1f} (w okresie krytycznym {max(crop.ky):.1f}).",
                ref="FAO-33 (Doorenbos & Kassam 1979) – współczynniki Ky; FAO-56 rozdz. 8.",
            ))
        elif plan.get("irrigate_now"):
            rain3 = plan.get("rain_next3") or 0
            rain_txt = ""
            if rain3 >= 10 and ctx.get("horizon_kind") == "prognoza":
                rain_txt = (f" Prognoza przewiduje {rain3:.0f} mm deszczu w ciągu 3 dni – jeśli prawdopodobieństwo opadu "
                            f"jest wysokie, zmniejsz dawkę o tę wartość lub odłóż zabieg o 1–2 dni.")
            recs["nawadnianie"].append(_r(
                "nawadnianie", 1, "Nawadniaj teraz",
                f"Zastosuj dawkę netto ok. {plan['dose_net_mm']:.0f} mm (brutto ok. {plan['dose_gross_mm']:.0f} mm "
                f"przy sprawności {crop.irrigation_efficiency * 100:.0f}% – {dose_unit}; ≈ {plan['dose_gross_mm'] * 10:.0f} m³/ha, "
                f"{plan['dose_gross_mm'] * 10 * area:.0f} m³ na działkę). Jednorazowa dawka nie przekracza zapasu wody "
                f"łatwo dostępnej – większe dawki przesiąkają poza strefę korzeni." + rain_txt,
                f"Zużyto {plan['depletion_pct']:.0f}% wody dostępnej w strefie korzeni ({plan['dr_mm']:.0f} z "
                f"{plan['taw_mm']:.0f} mm) – przekroczony próg wody łatwo dostępnej (RAW {plan['raw_mm']:.0f} mm, "
                f"p={plan['p']:.2f}); faza: {wbs.get('stage_name')}."
                + (f" Prognoza opadu na 3 dni: {plan['rain_next3']:.0f} mm." if plan.get("rain_next3") is not None else ""),
                effect="Uzupełnienie wody w strefie korzeni do ok. 90% polowej pojemności wodnej (zostaw miejsce na "
                       "opad).",
                when="wcześnie rano lub wieczorem, przy wietrze < 4 m/s" + (
                    "; ziemniak – raczej rano (krótsze zwilżenie liści ogranicza zarazę)" if crop.id in POTATO else ""),
                ref="FAO-56 (Allen i in. 1998) eq. 82–86, Tab. 22.",
            ))
        else:
            nxt = plan.get("next_irrigation_date")
            recs["nawadnianie"].append(_r(
                "nawadnianie", 2, "Na razie nie nawadniaj",
                (f"Prognozowany termin pierwszego nawadniania: {nxt} (dawka netto ok. {plan.get('next_dose_net_mm', 0):.0f} mm), "
                 "o ile nie spadnie deszcz – sprawdź ponownie za 2–3 dni." if nxt else
                 "W horyzoncie 14 dni nawadnianie nie powinno być potrzebne."),
                f"Zużyto {plan['depletion_pct']:.0f}% wody dostępnej w strefie korzeni ({plan['dr_mm']:.0f} z {plan['taw_mm']:.0f} mm); "
                f"do progu stresu (RAW) pozostało ok. {max(plan['raw_mm'] - plan['dr_mm'], 0):.0f} mm"
                + (f", co przy obecnym ETc ≈ {plan['etc_now']:.1f} mm/d wystarczy na ok. {plan['days_to_stress']:.0f} dni."
                   if plan.get("days_to_stress") is not None else ".")
                + (f" Źródło pogody na kolejne dni: {ctx.get('horizon_kind')}." if ctx.get("horizon_kind") else ""),
                ref="FAO-56 – bilans wodny strefy korzeniowej.",
            ))
        if crop.id in CEREAL_LIKE:
            recs["nawadnianie"].append(_r(
                "nawadnianie", 3, "Opłacalność nawadniania",
                "Nawadnianie zbóż, rzepaku i strączkowych w Polsce rzadko jest opłacalne – priorytetem są retencja i "
                "agrotechnika; nawadnianie rozważ przy produkcji nasiennej lub kontraktowej o wysokiej wartości.",
                "Grupa uprawy o niskiej wartości plonu z ha w stosunku do kosztu wody i sprzętu.",
            ))
        if vul.get("irrigation_need_median_mm") is not None and vul.get("n_seasons", 0) >= 3:
            p80 = vul["irrigation_need_p80_mm"]
            vol = p80 * 10 * area / crop.irrigation_efficiency
            recs["nawadnianie"].append(_r(
                "nawadnianie", 2, "Plan zasobów wody na sezon",
                f"Zaplanuj źródło wody (studnia, zbiornik retencyjny) na ok. {vol:.0f} m³ na sezon dla całej działki "
                f"({area:.2f} ha).",
                f"Symulacja 10 ostatnich sezonów: potrzeby nawadniania netto – mediana {vul['irrigation_need_median_mm']:.0f} mm, "
                f"rok suchy (80. percentyl) {p80:.0f} mm, maksimum {vul['irrigation_need_max_mm']:.0f} mm.",
                effect="Pobór na nawadnianie > 5 m³/dobę wymaga zwykle pozwolenia wodnoprawnego (Wody Polskie).",
                ref="Prawo wodne (Dz.U. 2017 poz. 1566 ze zm.) – art. 33, 389; FAO-56.",
            ))

    # ---------------- MONITORING ----------------
    if vul.get("risk_period_text"):
        ms = vul.get("monthly_stress", {})
        probs = ", ".join(f"{k}: {v['probability'] * 100:.0f}%" for k, v in ms.items() if int(k) in vul["risk_months"])
        recs["monitoring"].append(_r(
            "monitoring", 1, f"Okres największego ryzyka: {vul['risk_period_text']}",
            "W tym okresie szczególnie monitoruj stan upraw i wilgotność gleby (np. tensjometr na 15 i 30 cm; "
            "dla ziemniaka nawadnianie zwykle przy −25…−35 kPa na glebach średnich, −20 kPa na lekkich).",
            f"Odsetek sezonów z ≥5 dniami stresu wodnego w miesiącu (symulacja 10 lat): {probs}.",
            ref="FAO-56; zalecenia doradztwa rolniczego dot. tensjometrów.",
        ))
    if sat.get("heterogeneity_ndmi") is not None and sat["heterogeneity_ndmi"] >= 0.15 and sat.get("ndvi", 0) >= 0.4:
        recs["monitoring"].append(_r(
            "monitoring", 2, "Zróżnicowanie uwodnienia w obrębie pola",
            "Sprawdź w terenie strefy o niższym NDMI (warstwa na mapie) – mogą wymagać innego nawadniania lub "
            "nawożenia (rolnictwo precyzyjne).",
            f"Rozrzut NDMI w obrębie działki (P90–P10) = {sat['heterogeneity_ndmi']:.2f} na zobrazowaniu z {sat['date']}.",
            ref="Sentinel-2 L2A; Gao 1996 (NDWI/NDMI).",
            feature="ndmi_grid",
        ))
    for w in hydro.get("warnings", []):
        recs["monitoring"].append(_r(
            "monitoring", 1, f"Ostrzeżenie IMGW: {w.get('event')}",
            "Ogranicz pobór wód powierzchniowych; przygotuj się na ograniczenia w dostępności wody do nawadniania.",
            "; ".join(w.get("areas", [])) + f". {w.get('description') or ''}",
            ref="IMGW-PIB – ostrzeżenia hydrologiczne (API danych publicznych).",
        ))
    heat = ctx.get("heat") or {}
    if heat.get("forecast_days", 0) > 0:
        recs["monitoring"].append(_r(
            "monitoring", 1, "Stres cieplny w prognozie",
            heat["advice"], heat["why"], ref=heat.get("ref"),
        ))
    for k in recs:
        recs[k].sort(key=lambda r: (r["priority"], r.get("level") or 9))
    recs["top"] = top_measures(recs)
    return recs
