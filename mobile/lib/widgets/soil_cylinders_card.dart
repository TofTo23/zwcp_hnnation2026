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
    final isLow = waterPct < 40;
    final isOptimal = waterPct >= 40 && waterPct <= 70;
    final isHigh = waterPct > 70;

    return Container(
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE2E8F0)),
        boxShadow: const [
          BoxShadow(
            color: Color(0x0A000000),
            blurRadius: 10,
            offset: Offset(0, 4),
          ),
        ],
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
                    'Wilgotność profilu (RAW)',
                    style: TextStyle(
                      fontSize: 16,
                      fontWeight: FontWeight.w700,
                      color: Color(0xFF0F172A),
                    ),
                  ),
                  Text(
                    'Strefa korzeniowa: $cropName',
                    style: const TextStyle(
                      fontSize: 12,
                      color: Color(0xFF64748B),
                    ),
                  ),
                ],
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
                decoration: BoxDecoration(
                  color: const Color(0xFFECFDF5),
                  borderRadius: BorderRadius.circular(999),
                  border: Border.all(color: const Color(0xFFA7F3D0)),
                ),
                child: const Text(
                  'Dziś',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                    color: Color(0xFF047857),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 18),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              _buildCylinder(
                title: 'STRES',
                range: '< 40%',
                fillPercent: isLow ? (waterPct / 40.0 * 0.5 + 0.15) : 0.30,
                color1: const Color(0xFFF87171),
                color2: const Color(0xFFEF4444),
                isActive: isLow,
              ),
              _buildCylinder(
                title: 'OPTIMUM',
                range: '40 - 70%',
                fillPercent: isOptimal ? ((waterPct - 40) / 30.0 * 0.45 + 0.35) : 0.60,
                color1: const Color(0xFF34D399),
                color2: const Color(0xFF10B981),
                isActive: isOptimal,
              ),
              _buildCylinder(
                title: 'ZAPAS',
                range: '> 70%',
                fillPercent: isHigh ? ((waterPct - 70) / 30.0 * 0.3 + 0.65) : 0.88,
                color1: const Color(0xFF60A5FA),
                color2: const Color(0xFF3B82F6),
                isActive: isHigh,
              ),
            ],
          ),
          const SizedBox(height: 16),
          Container(
            width: double.infinity,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
            decoration: BoxDecoration(
              color: isLow
                  ? const Color(0xFFFEF2F2)
                  : isOptimal
                      ? const Color(0xFFECFDF5)
                      : const Color(0xFFEFF6FF),
              borderRadius: BorderRadius.circular(999),
              border: Border.all(
                color: isLow
                    ? const Color(0xFFFECACA)
                    : isOptimal
                        ? const Color(0xFFA7F3D0)
                        : const Color(0xFFBFDBFE),
              ),
            ),
            child: Text(
              'Stan na polu: ${waterPct.toStringAsFixed(0)}% RAW – ${isLow ? 'Deficyt wody (podlej)' : isOptimal ? 'Optymalna wilgotność' : 'Wysoki zapas wilgoci'}',
              textAlign: TextAlign.center,
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: isLow
                    ? const Color(0xFFB91C1C)
                    : isOptimal
                        ? const Color(0xFF047857)
                        : const Color(0xFF1D4ED8),
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildCylinder({
    required String title,
    required String range,
    required double fillPercent,
    required Color color1,
    required Color color2,
    required bool isActive,
  }) {
    final clampedFill = fillPercent.clamp(0.1, 0.95);

    return Column(
      children: [
        Text(
          title,
          style: TextStyle(
            fontSize: 11,
            fontWeight: FontWeight.w700,
            color: isActive ? const Color(0xFF0F172A) : const Color(0xFF94A3B8),
            letterSpacing: 0.5,
          ),
        ),
        const SizedBox(height: 8),
        AnimatedContainer(
          duration: const Duration(milliseconds: 250),
          width: 64,
          height: 105,
          decoration: BoxDecoration(
            color: const Color(0xFFF1F5F9).withOpacity(0.7),
            borderRadius: BorderRadius.circular(32),
            border: Border.all(
              color: isActive ? const Color(0xFF15803D) : const Color(0xFFCBD5E1),
              width: isActive ? 2.5 : 1.5,
            ),
            boxShadow: isActive
                ? [
                    BoxShadow(
                      color: const Color(0xFF15803D).withOpacity(0.2),
                      blurRadius: 10,
                      offset: const Offset(0, 4),
                    ),
                  ]
                : [],
          ),
          child: Stack(
            alignment: Alignment.bottomCenter,
            children: [
              // Liquid fill
              FractionallySizedBox(
                heightFactor: clampedFill,
                child: Container(
                  width: double.infinity,
                  decoration: BoxDecoration(
                    gradient: LinearGradient(
                      begin: Alignment.topCenter,
                      end: Alignment.bottomCenter,
                      colors: [color1, color2],
                    ),
                    borderRadius: const BorderRadius.only(
                      bottomLeft: Radius.circular(30),
                      bottomRight: Radius.circular(30),
                    ),
                  ),
                ),
              ),
              // Glass reflection line
              Positioned(
                top: 8,
                left: 6,
                bottom: 8,
                child: Container(
                  width: 5,
                  decoration: BoxDecoration(
                    color: Colors.white.withOpacity(0.4),
                    borderRadius: BorderRadius.circular(3),
                  ),
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 6),
        Text(
          range,
          style: TextStyle(
            fontSize: 10,
            fontWeight: isActive ? FontWeight.w700 : FontWeight.w500,
            color: isActive ? const Color(0xFF0F172A) : const Color(0xFF94A3B8),
          ),
        ),
      ],
    );
  }
}
