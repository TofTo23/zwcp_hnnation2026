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
        color: const Color(0xFFF7F6F2),
        borderRadius: BorderRadius.circular(24),
      ),
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'Wilgotność gleby',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w600,
                  color: Color(0xFF222222),
                ),
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
                decoration: BoxDecoration(
                  color: const Color(0xFFEFECE6),
                  borderRadius: BorderRadius.circular(14),
                ),
                child: const Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      'Dziś',
                      style: TextStyle(
                        fontSize: 12.5,
                        fontWeight: FontWeight.w500,
                        color: Color(0xFF6B6860),
                      ),
                    ),
                    SizedBox(width: 8),
                    Icon(
                      Icons.calendar_today_outlined,
                      size: 15,
                      color: Color(0xFF262626),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 18),
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceAround,
            children: [
              _buildPrismColumn(
                topLabel: '${waterPct < 40 ? waterPct.toStringAsFixed(0) : 34}% RAW',
                bottomLabel: 'Niska',
                fillRatio: isLow ? 0.28 : 0.22,
                baseColor: const Color(0xFFD94B4B),
                isActive: isLow,
              ),
              _buildPrismColumn(
                topLabel: '40–70%',
                bottomLabel: 'Optymalna',
                fillRatio: isOptimal ? 0.62 : 0.56,
                baseColor: const Color(0xFF21B573),
                isActive: isOptimal,
              ),
              _buildPrismColumn(
                topLabel: '> 70%',
                bottomLabel: 'Wysoka',
                fillRatio: isHigh ? 0.90 : 0.86,
                baseColor: const Color(0xFF2998B8),
                isActive: isHigh,
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildPrismColumn({
    required String topLabel,
    required String bottomLabel,
    required double fillRatio,
    required Color baseColor,
    required bool isActive,
  }) {
    return Column(
      children: [
        Text(
          topLabel,
          style: TextStyle(
            fontSize: 12,
            fontWeight: isActive ? FontWeight.w700 : FontWeight.w500,
            color: isActive ? const Color(0xFF222222) : const Color(0xFF55524B),
          ),
        ),
        const SizedBox(height: 10),
        SizedBox(
          width: 66,
          height: 92,
          child: CustomPaint(
            painter: _IsometricPrismPainter(
              fillRatio: fillRatio,
              baseColor: baseColor,
            ),
          ),
        ),
        const SizedBox(height: 8),
        Text(
          bottomLabel,
          style: TextStyle(
            fontSize: 12,
            fontWeight: isActive ? FontWeight.w700 : FontWeight.w400,
            color: isActive ? const Color(0xFF222222) : const Color(0xFF8C8980),
          ),
        ),
      ],
    );
  }
}

class _IsometricPrismPainter extends CustomPainter {
  final double fillRatio;
  final Color baseColor;

  _IsometricPrismPainter({required this.fillRatio, required this.baseColor});

  @override
  void paint(Canvas canvas, Size size) {
    final w = size.width;
    final h = size.height;
    final cx = w / 2;
    final rx = w * 0.42;
    final ry = h * 0.12;
    final topY = h * 0.14;
    final botY = h * 0.84;
    final bodyH = botY - topY;
    final liqTopY = botY - bodyH * fillRatio.clamp(0.15, 0.95);

    // Subtle hexagonal shadow pedestal at bottom
    final shadowPath = _hexPath(cx, botY + 3, rx * 1.08, ry * 1.1);
    canvas.drawPath(shadowPath, Paint()..color = const Color(0xFFE6E3DB));

    // Translucent glass shell (back/body)
    final shellPaint = Paint()..color = baseColor.withOpacity(0.16);
    final shellBody = Path()
      ..moveTo(cx - rx, topY)
      ..lineTo(cx - rx, botY)
      ..lineTo(cx, botY + ry)
      ..lineTo(cx + rx, botY)
      ..lineTo(cx + rx, topY)
      ..lineTo(cx, topY - ry)
      ..close();
    canvas.drawPath(shellBody, shellPaint);

    // Liquid Left Face (slightly darker)
    final leftFace = Path()
      ..moveTo(cx - rx, liqTopY)
      ..lineTo(cx, liqTopY + ry)
      ..lineTo(cx, botY + ry)
      ..lineTo(cx - rx, botY)
      ..close();
    canvas.drawPath(leftFace, Paint()..color = _darken(baseColor, 0.08));

    // Liquid Right Face (lighter)
    final rightFace = Path()
      ..moveTo(cx, liqTopY + ry)
      ..lineTo(cx + rx, liqTopY)
      ..lineTo(cx + rx, botY)
      ..lineTo(cx, botY + ry)
      ..close();
    canvas.drawPath(rightFace, Paint()..color = _lighten(baseColor, 0.08));

    // Liquid Top Cap (hex/diamond)
    final topCap = _hexPath(cx, liqTopY, rx, ry);
    canvas.drawPath(topCap, Paint()..color = baseColor);

    // Glass Top Rim
    final glassTop = _hexPath(cx, topY, rx, ry);
    canvas.drawPath(glassTop, Paint()..color = baseColor.withOpacity(0.12));
  }

  Path _hexPath(double cx, double cy, double rx, double ry) {
    return Path()
      ..moveTo(cx, cy - ry)
      ..lineTo(cx + rx, cy)
      ..lineTo(cx, cy + ry)
      ..lineTo(cx - rx, cy)
      ..close();
  }

  Color _darken(Color c, double amount) {
    final hsl = HSLColor.fromColor(c);
    return hsl.withLightness((hsl.lightness - amount).clamp(0.0, 1.0)).toColor();
  }

  Color _lighten(Color c, double amount) {
    final hsl = HSLColor.fromColor(c);
    return hsl.withLightness((hsl.lightness + amount).clamp(0.0, 1.0)).toColor();
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
