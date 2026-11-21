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

class ComparisonData {
  final double netMm;
  final double nowWaterM3;
  final int nowStressDays;
  final double waitWaterM3;
  final int waitStressDays;

  ComparisonData({
    required this.netMm,
    required this.nowWaterM3,
    required this.nowStressDays,
    required this.waitWaterM3,
    required this.waitStressDays,
  });

  factory ComparisonData.fromJson(Map<String, dynamic> json) {
    final exp = json['expected'] as Map<String, dynamic>? ?? {};
    final now = exp['now'] as Map<String, dynamic>? ?? {};
    final wait = exp['wait'] as Map<String, dynamic>? ?? {};

    return ComparisonData(
      netMm: (json['net_mm'] as num?)?.toDouble() ?? 25.0,
      nowWaterM3: (now['water_m3'] as num?)?.toDouble() ?? 0.0,
      nowStressDays: (now['stress_days'] as num?)?.toInt() ?? 0,
      waitWaterM3: (wait['water_m3'] as num?)?.toDouble() ?? 0.0,
      waitStressDays: (wait['stress_days'] as num?)?.toInt() ?? 0,
    );
  }
}
