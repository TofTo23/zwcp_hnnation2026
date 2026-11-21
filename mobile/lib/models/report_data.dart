double? _num(dynamic v) => (v as num?)?.toDouble();

class ReportData {
  final String headline;
  final String reason;
  final String decision;
  final double? waterPct;
  final String waterLabel;
  final bool inSeason;
  final double? doseNetMm;
  final double? doseGrossMm;
  final double? m3Parcel;
  final double? rainNext3Mm;
  final double? rainNext14Mm;
  final double? et0Next7Mm;
  // water balance of this crop and stage (FAO-56)
  final int? rootDepthCm;
  final double? tawRootMm;
  final int? stressPct; // (1 − p)·100: below this share of available water the crop is stressed
  final double? etcMmDay;
  // nearest IMGW synoptic station (live, only for today's analysis)
  final double? airTempC;
  final double? windMs;
  final String? synopStation;
  final double? synopDistanceKm;
  // Sentinel-1 radar: surface soil moisture on this parcel's dry–wet scale
  final int? radarSsmPct;
  final String? radarDate;
  final double? parcelAreaHa;
  final ComparisonData? comparison;
  // for the redesigned home screen
  final String analysisDate; // YYYY-MM-DD
  final String? stage;
  final String? method;
  final String? forecastSource;
  final String? tip;
  final String? parcelLabel; // e.g. "273/12"
  final String? parcelPlace; // obręb · gmina
  final List<PlanEvent> events;

  ReportData({
    required this.headline,
    required this.reason,
    required this.decision,
    required this.waterPct,
    required this.waterLabel,
    required this.inSeason,
    this.doseNetMm,
    this.doseGrossMm,
    this.m3Parcel,
    this.rainNext3Mm,
    this.rainNext14Mm,
    this.et0Next7Mm,
    this.rootDepthCm,
    this.tawRootMm,
    this.stressPct,
    this.etcMmDay,
    this.airTempC,
    this.windMs,
    this.synopStation,
    this.synopDistanceKm,
    this.radarSsmPct,
    this.radarDate,
    this.parcelAreaHa,
    this.comparison,
    required this.analysisDate,
    this.stage,
    this.method,
    this.forecastSource,
    this.tip,
    this.parcelLabel,
    this.parcelPlace,
    this.events = const [],
  });

  factory ReportData.fromJson(Map<String, dynamic> json) {
    final advice = json['advice'] as Map<String, dynamic>? ?? {};
    final sim = advice['comparison'] as Map<String, dynamic>?;
    final s1 = json['step1_assessment'] as Map<String, dynamic>? ?? {};
    final wb = s1['water_balance'] as Map<String, dynamic>? ?? {};
    final plan = (json['step3_irrigation'] as Map<String, dynamic>?)?['plan'] as Map<String, dynamic>?;
    final synop = (s1['hydrology'] as Map<String, dynamic>?)?['synop'] as Map<String, dynamic>?;
    final radar = (s1['sentinel1'] as Map<String, dynamic>?)?['latest'] as Map<String, dynamic>?;
    final inSeason = wb['in_season'] == true;
    final p = _num(plan?['p']);
    final root = _num(wb['root_depth_m']);
    final parcel = json['parcel'] as Map<String, dynamic>? ?? {};
    final region = parcel['region'] as String?;
    final commune = parcel['commune'] as String?;

    return ReportData(
      headline: advice['headline'] as String? ?? 'Brak zalecenia',
      reason: advice['reason'] as String? ?? '',
      decision: advice['decision'] as String? ?? 'none',
      waterPct: _num(advice['water_pct']),
      waterLabel: advice['water_label'] as String? ?? 'woda dostępna dla korzeni',
      inSeason: inSeason,
      doseNetMm: _num(advice['dose_net_mm']),
      doseGrossMm: _num(advice['dose_gross_mm']),
      m3Parcel: _num(advice['m3_parcel']),
      rainNext3Mm: _num(advice['rain_next3_mm']),
      rainNext14Mm: _num(advice['rain_next14_mm']),
      et0Next7Mm: _num(advice['et0_next7_mm']),
      rootDepthCm: root != null ? (root * 100).round() : null,
      tawRootMm: _num(wb['taw_root_mm']),
      stressPct: (inSeason && p != null) ? ((1 - p) * 100).round() : null,
      etcMmDay: inSeason ? _num(wb['etc_mm_day']) : null,
      airTempC: _num(synop?['temperature_c']),
      windMs: _num(synop?['wind_ms']),
      synopStation: synop?['station'] as String?,
      synopDistanceKm: _num(synop?['distance_km']),
      radarSsmPct: (radar?['ssm_pct'] as num?)?.round(),
      radarDate: radar?['date'] as String?,
      parcelAreaHa: _num((json['parcel'] as Map<String, dynamic>?)?['area_ha']),
      comparison: sim != null ? ComparisonData.fromJson(sim) : null,
      analysisDate: json['analysis_date'] as String? ?? DateTime.now().toIso8601String().substring(0, 10),
      stage: advice['stage'] as String?,
      method: advice['method'] as String?,
      forecastSource: advice['forecast_source'] as String?,
      tip: advice['tip'] as String?,
      parcelLabel: parcel['parcel'] as String?,
      parcelPlace: [if (region != null && region.isNotEmpty) region, if (commune != null && commune.isNotEmpty) 'gm. $commune'].join(' · '),
      events: ((advice['events'] as List?) ?? [])
          .whereType<Map<String, dynamic>>()
          .map(PlanEvent.fromJson)
          .where((e) => e.date.isNotEmpty)
          .toList(),
    );
  }
}

class Rain48hForecast {
  final int? probPct;
  final double precipMm;
  final String source;
  final int? tomorrowProbPct;
  final double tomorrowMm;
  final int? dayAfterProbPct;
  final double dayAfterMm;

  Rain48hForecast({
    required this.probPct,
    required this.precipMm,
    required this.source,
    required this.tomorrowProbPct,
    required this.tomorrowMm,
    required this.dayAfterProbPct,
    required this.dayAfterMm,
  });

  factory Rain48hForecast.fromJson(Map<String, dynamic> json) {
    final days = (json['days'] as List?) ?? [];
    final d0 = days.isNotEmpty ? days[0] as Map<String, dynamic> : {};
    final d1 = days.length > 1 ? days[1] as Map<String, dynamic> : {};
    return Rain48hForecast(
      probPct: (json['prob_pct'] as num?)?.round(),
      precipMm: (json['precip_mm'] as num?)?.toDouble() ?? 0.0,
      source: json['source'] as String? ?? 'Open-Meteo API',
      tomorrowProbPct: (d0['prob_pct'] as num?)?.round(),
      tomorrowMm: (d0['precip_mm'] as num?)?.toDouble() ?? 0.0,
      dayAfterProbPct: (d1['prob_pct'] as num?)?.round(),
      dayAfterMm: (d1['precip_mm'] as num?)?.toDouble() ?? 0.0,
    );
  }
}

class ComparisonData {
  final double? netMm;
  final double nowWaterM3;
  final int nowStressDays;
  final double waitWaterM3;
  final int waitStressDays;
  final double dryNowWaterM3;
  final int dryNowStressDays;
  final double dryWaitWaterM3;
  final int dryWaitStressDays;
  final Rain48hForecast? rain48h;

  ComparisonData({
    required this.netMm,
    required this.nowWaterM3,
    required this.nowStressDays,
    required this.waitWaterM3,
    required this.waitStressDays,
    required this.dryNowWaterM3,
    required this.dryNowStressDays,
    required this.dryWaitWaterM3,
    required this.dryWaitStressDays,
    this.rain48h,
  });

  factory ComparisonData.fromJson(Map<String, dynamic> json) {
    final exp = json['expected'] as Map<String, dynamic>? ?? {};
    final now = exp['now'] as Map<String, dynamic>? ?? {};
    final wait = exp['wait'] as Map<String, dynamic>? ?? {};
    final dry = json['dry'] as Map<String, dynamic>? ?? exp;
    final dryNow = dry['now'] as Map<String, dynamic>? ?? now;
    final dryWait = dry['wait'] as Map<String, dynamic>? ?? wait;
    final r48 = json['rain_48h'] as Map<String, dynamic>?;

    return ComparisonData(
      netMm: (json['net_mm'] as num?)?.toDouble(),
      nowWaterM3: (now['water_m3'] as num?)?.toDouble() ?? 0.0,
      nowStressDays: (now['stress_days'] as num?)?.toInt() ?? 0,
      waitWaterM3: (wait['water_m3'] as num?)?.toDouble() ?? 0.0,
      waitStressDays: (wait['stress_days'] as num?)?.toInt() ?? 0,
      dryNowWaterM3: (dryNow['water_m3'] as num?)?.toDouble() ?? 0.0,
      dryNowStressDays: (dryNow['stress_days'] as num?)?.toInt() ?? 0,
      dryWaitWaterM3: (dryWait['water_m3'] as num?)?.toDouble() ?? 0.0,
      dryWaitStressDays: (dryWait['stress_days'] as num?)?.toInt() ?? 0,
      rain48h: r48 != null ? Rain48hForecast.fromJson(r48) : null,
    );
  }
}

class PlanEvent {
  final String date; // YYYY-MM-DD
  final double netMm;
  PlanEvent(this.date, this.netMm);
  factory PlanEvent.fromJson(Map<String, dynamic> j) =>
      PlanEvent(j['date'] as String? ?? '', (j['net_mm'] as num?)?.toDouble() ?? 0);
}
