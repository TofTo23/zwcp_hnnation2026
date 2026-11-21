import 'package:flutter/material.dart';

class SoilCylindersCard extends StatelessWidget {
  final double waterPct;
  final String cropName;

  const SoilCylindersCard({
    super.key,
    required this.waterPct,
    required this.cropName,
  });

  @override
  Widget build(BuildContext context) {
    final pct = waterPct.clamp(0.0, 100.0);
    final isLow = pct < 40;
    final isOptimal = pct >= 40 && pct <= 70;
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
    final statusText = isLow
        ? 'Deficyt wody'
        : isOptimal
            ? 'Optimum'
            : 'Pełny zapas';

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
              const Text(
                'wody łatwo dostępnej (RAW)',
                style: TextStyle(fontSize: 12.5, color: Color(0xFF6B7C71)),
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
                          Expanded(
                            flex: 40,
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
                            flex: 30,
                            child: Container(
                              height: 10,
                              color: const Color(0xFF6EE7B7),
                            ),
                          ),
                          const SizedBox(width: 3),
                          Expanded(
                            flex: 30,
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
          const Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Text('Stres (<40%)', style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: Color(0xFFDC2626))),
              Text('Optimum (40–70%)', style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: Color(0xFF146C43))),
              Text('Zapas (>70%)', style: TextStyle(fontSize: 10.5, fontWeight: FontWeight.w600, color: Color(0xFF0284C7))),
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
            child: const Row(
              mainAxisAlignment: MainAxisAlignment.spaceBetween,
              children: [
                _MiniStat('Głębokość korzeni', '55 cm'),
                _MiniStat('Zapas w glebie', '16 / 48 mm'),
                _MiniStat('Próg stresu', '50%'),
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
