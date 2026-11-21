import 'package:flutter/material.dart';

class SoilCylindersCard extends StatelessWidget {
  final double? waterPct;
  final String cropName;
  final String waterLabel;
  final bool inSeason;
  final int? rootDepthCm;
  final double? tawRootMm;
  final int? stressPct;

  const SoilCylindersCard({
    super.key,
    required this.waterPct,
    required this.cropName,
    required this.waterLabel,
    required this.inSeason,
    this.rootDepthCm,
    this.tawRootMm,
    this.stressPct,
  });

  // "full" above 90 % – the refill target of the irrigation plan (backend water balance)
  static const int full = 90;

  @override
  Widget build(BuildContext context) {
    final pct = (waterPct ?? 0).clamp(0.0, 100.0);
    // stress zone from the FAO-56 balance of this crop and stage: below (1 − p)·100 %
    final int? thr = (inSeason && stressPct != null) ? (stressPct! < full - 5 ? stressPct! : full - 5) : null;
    final isLow = thr != null && pct < thr;
    final isOptimal = !isLow && pct < full;
    final statusColor = isLow
        ? const Color(0xFFDC2626)
        : isOptimal
            ? const Color(0xFF146C43)
            : const Color(0xFF0284C7);
    final statusBg = isLow
        ? const Color(0xFFFEF2F2)
        : isOptimal
            ? const Color(0xFFE8F5EE)
            : const Color(0xFFF0F9FF);
    final statusText = waterPct == null
        ? 'Brak danych'
        : isLow
            ? 'Stres wodny'
            : isOptimal
                ? (thr == null ? 'Poza sezonem uprawy' : 'Bez stresu')
                : 'Pełny zapas';
    final availMm = (tawRootMm != null && waterPct != null) ? (tawRootMm! * pct / 100).round() : null;

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE4E9E5)),
      ),
      padding: const EdgeInsets.all(18),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Profil wilgotności (FAO-56)',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: Color(0xFF14211A),
                    ),
                  ),
                  Text(
                    'Strefa korzeniowa · $cropName',
                    style: const TextStyle(fontSize: 11.5, color: Color(0xFF6B7C71)),
                  ),
                ],
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: statusBg,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  statusText,
                  style: TextStyle(
                    fontSize: 11.5,
                    fontWeight: FontWeight.w700,
                    color: statusColor,
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 18),

          // Big Hero Readout
          Row(
            crossAxisAlignment: CrossAxisAlignment.baseline,
            textBaseline: TextBaseline.alphabetic,
            children: [
              Text(
                '${pct.toStringAsFixed(0)}%',
                style: const TextStyle(
                  fontSize: 32,
                  fontWeight: FontWeight.w800,
                  color: Color(0xFF14211A),
                  letterSpacing: -1,
                ),
              ),
              const SizedBox(width: 8),
              Flexible(
                child: Text(
                  waterLabel,
                  style: const TextStyle(fontSize: 12.5, color: Color(0xFF6B7C71)),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),

          // Original 3-Zone Segmented Soil Moisture Gauge with Pin Marker
          LayoutBuilder(
            builder: (context, constraints) {
              final markerX = (constraints.maxWidth * (pct / 100.0)).clamp(10.0, constraints.maxWidth - 10.0);
              return SizedBox(
                height: 36,
                child: Stack(
                  clipBehavior: Clip.none,
                  children: [
                    Positioned(
                      top: 10,
                      left: 0,
                      right: 0,
                      child: Row(
                        children: [
                          if (thr != null && thr > 0) Expanded(
                            flex: thr,
                            child: Container(
                              height: 10,
                              decoration: const BoxDecoration(
                                color: Color(0xFFFCA5A5),
                                borderRadius: BorderRadius.horizontal(left: Radius.circular(999)),
                              ),
                            ),
                          ),
                          const SizedBox(width: 3),
                          Expanded(
                            flex: thr == null ? full : full - thr,
                            child: Container(
                              height: 10,
                              color: const Color(0xFF6EE7B7),
                            ),
                          ),
                          const SizedBox(width: 3),
                          Expanded(
                            flex: 100 - full,
                            child: Container(
                              height: 10,
                              decoration: const BoxDecoration(
                                color: Color(0xFF7DD3FC),
                                borderRadius: BorderRadius.horizontal(right: Radius.circular(999)),
                              ),
                            ),
                          ),
                        ],
                      ),
                    ),
                    // Crisp dark marker indicator
                    Positioned(
                      left: markerX - 9,
                      top: 6,
                      child: Container(
                        width: 18,
                        height: 18,
                        decoration: BoxDecoration(
                          color: const Color(0xFF14211A),
                          shape: BoxShape.circle,
                          border: Border.all(color: Colors.white, width: 3),
                          boxShadow: const [
                            BoxShadow(color: Color(0x33000000), blurRadius: 6, offset: Offset(0, 2)),
                          ],
                        ),
                      ),
                    ),
                  ],
                ),
              );
            },
          ),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text(thr == null ? '' : 'Stres (<$thr%)', style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: Color(0xFFDC2626))),
              Text(thr == null ? 'Zapas w profilu glebowym' : 'Bez stresu ($thr–$full%)', style: const TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: Color(0xFF146C43))),
              const Text('Pełny (>$full%)', style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: Color(0xFF0284C7))),
            ],
          ),
          const SizedBox(height: 14),

          // Root-Zone Agronomy Strip
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
            decoration: BoxDecoration(
              color: const Color(0xFFF5F7F5),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                _MiniStat('Głębokość korzeni', rootDepthCm != null ? '$rootDepthCm cm' : '–'),
                _MiniStat('Zapas w glebie', (availMm != null && tawRootMm != null) ? '$availMm / ${tawRootMm!.round()} mm' : '–'),
                _MiniStat('Próg stresu', thr != null ? '$thr%' : '–'),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _MiniStat extends StatelessWidget {
  final String label;
  final String value;

  const _MiniStat(this.label, this.value);

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: const TextStyle(fontSize: 10, color: Color(0xFF6B7C71))),
        const SizedBox(height: 2),
        Text(value, style: const TextStyle(fontSize: 12.5, fontWeight: FontWeight.w700, color: Color(0xFF14211A))),
      ],
    );
  }
}
