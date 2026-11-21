class ReportData {
  final String headline;
  final String reason;
  final String decision;
  final double waterPct;
  final double? doseNetMm;
  final double? doseGrossMm;
  final double? m3Parcel;
  final double rainNext3Mm;
  final double et0Next7Mm;
  final ComparisonData? comparison;

  ReportData({
    required this.headline,
    required this.reason,
    required this.decision,
    required this.waterPct,
    this.doseNetMm,
    this.doseGrossMm,
    this.m3Parcel,
    required this.rainNext3Mm,
    required this.et0Next7Mm,
    this.comparison,
  });

  factory ReportData.fromJson(Map<String, dynamic> json) {
    final advice = json['advice'] as Map<String, dynamic>? ?? {};
    final sim = advice['comparison'] as Map<String, dynamic>?;

    return ReportData(
      headline: advice['headline'] as String? ?? 'Brak zalecenia',
      reason: advice['reason'] as String? ?? '',
      decision: advice['decision'] as String? ?? 'none',
      waterPct: (advice['water_pct'] as num?)?.toDouble() ?? 50.0,
      doseNetMm: (advice['dose_net_mm'] as num?)?.toDouble(),
      doseGrossMm: (advice['dose_gross_mm'] as num?)?.toDouble(),
      m3Parcel: (advice['m3_parcel'] as num?)?.toDouble(),
      rainNext3Mm: (advice['rain_next3_mm'] as num?)?.toDouble() ?? 0.0,
      et0Next7Mm: (advice['et0_next7_mm'] as num?)?.toDouble() ?? 30.0,
      comparison: sim != null ? ComparisonData.fromJson(sim) : null,
    );
  }
}

class Rain48hForecast {
  final int probPct;
  final double precipMm;
  final String source;
  final int tomorrowProbPct;
  final double tomorrowMm;
  final int dayAfterProbPct;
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
      probPct: (json['prob_pct'] as num?)?.round() ?? 0,
      precipMm: (json['precip_mm'] as num?)?.toDouble() ?? 0.0,
      source: json['source'] as String? ?? 'Open-Meteo API',
      tomorrowProbPct: (d0['prob_pct'] as num?)?.round() ?? 0,
      tomorrowMm: (d0['precip_mm'] as num?)?.toDouble() ?? 0.0,
      dayAfterProbPct: (d1['prob_pct'] as num?)?.round() ?? 0,
      dayAfterMm: (d1['precip_mm'] as num?)?.toDouble() ?? 0.0,
    );
  }
}

class ComparisonData {
  final double netMm;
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
      netMm: (json['net_mm'] as num?)?.toDouble() ?? 25.0,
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
