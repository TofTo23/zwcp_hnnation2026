import 'dart:math' as math;
import 'package:flutter/material.dart';

class WeatherCard extends StatelessWidget {
  final double rain3Mm;
  final double et0Mm;
  final String region;

  const WeatherCard({
    super.key,
    required this.rain3Mm,
    required this.et0Mm,
    required this.region,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: const Color(0xFFF7F6F2),
        borderRadius: BorderRadius.circular(24),
      ),
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Top row: Title + Cloud/Sun & Temperature
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              const Text(
                'Pogoda',
                style: TextStyle(
                  fontSize: 16,
                  fontWeight: FontWeight.w600,
                  color: Color(0xFF222222),
                ),
              ),
              Row(
                children: [
                  SizedBox(
                    width: 34,
                    height: 26,
                    child: CustomPaint(painter: _CloudSunPainter()),
                  ),
                  const SizedBox(width: 8),
                  const Text(
                    '+25°C',
                    style: TextStyle(
                      fontSize: 21,
                      fontWeight: FontWeight.w700,
                      color: Color(0xFF222222),
                      letterSpacing: -0.5,
                    ),
                  ),
                ],
              ),
            ],
          ),
          const SizedBox(height: 20),

          // 4 minimal thin-line metrics
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              _buildMetric(Icons.thermostat_outlined, '+22°C', 'Gleba'),
              _buildMetric(Icons.water_drop_outlined, '59%', 'Wilgotność'),
              _buildMetric(Icons.air_rounded, '6 m/s', 'Wiatr'),
              _buildMetric(
                Icons.grain_rounded,
                '${rain3Mm.toStringAsFixed(0)} mm',
                'Opad',
              ),
            ],
          ),
          const SizedBox(height: 22),

          // Sunrise / Dashed Arc / Sunset
          Row(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              const Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    '05:25',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: Color(0xFF222222),
                    ),
                  ),
                  Text(
                    'Wschód',
                    style: TextStyle(fontSize: 11, color: Color(0xFF8C8980)),
                  ),
                ],
              ),
              Expanded(
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 10),
                  child: SizedBox(
                    height: 32,
                    child: CustomPaint(painter: _SunArcPainter()),
                  ),
                ),
              ),
              const Column(
                crossAxisAlignment: CrossAxisAlignment.end,
                children: [
                  Text(
                    '20:04',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                      color: Color(0xFF222222),
                    ),
                  ),
                  Text(
                    'Zachód',
                    style: TextStyle(fontSize: 11, color: Color(0xFF8C8980)),
                  ),
                ],
              ),
            ],
          ),
        ],
      ),
    );
  }

  Widget _buildMetric(IconData icon, String val, String lbl) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 22, color: const Color(0xFF262626)),
        const SizedBox(height: 6),
        Text(
          val,
          style: const TextStyle(
            fontSize: 13.5,
            fontWeight: FontWeight.w600,
            color: Color(0xFF222222),
          ),
        ),
        const SizedBox(height: 2),
        Text(
          lbl,
          style: const TextStyle(
            fontSize: 11,
            color: Color(0xFF8C8980),
          ),
        ),
      ],
    );
  }
}

class _CloudSunPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    // Amber sun peeking behind top-right of cloud
    final sunPaint = Paint()..color = const Color(0xFFE89A4E);
    canvas.drawCircle(Offset(size.width * 0.72, size.height * 0.34), 6.5, sunPaint);

    // Clean outline cloud
    final cloudFill = Paint()..color = const Color(0xFFF7F6F2);
    final cloudStroke = Paint()
      ..color = const Color(0xFF222222)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.7
      ..strokeJoin = StrokeJoin.round;

    final path = Path()
      ..moveTo(size.width * 0.25, size.height * 0.85)
      ..lineTo(size.width * 0.72, size.height * 0.85)
      ..arcToPoint(Offset(size.width * 0.72, size.height * 0.42),
          radius: const Radius.circular(6), clockwise: false)
      ..arcToPoint(Offset(size.width * 0.32, size.height * 0.36),
          radius: const Radius.circular(9), clockwise: false)
      ..arcToPoint(Offset(size.width * 0.25, size.height * 0.85),
          radius: const Radius.circular(7), clockwise: false)
      ..close();

    canvas.drawPath(path, cloudFill);
    canvas.drawPath(path, cloudStroke);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}

class _SunArcPainter extends CustomPainter {
  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = const Color(0xFF222222)
      ..style = PaintingStyle.stroke
      ..strokeWidth = 1.4
      ..strokeCap = StrokeCap.round;

    // Dashed quadratic arc
    const steps = 16;
    for (int i = 0; i < steps; i += 2) {
      final t0 = i / steps;
      final t1 = math.min(1.0, (i + 1) / steps);
      final p0 = _quadPoint(size, t0);
      final p1 = _quadPoint(size, t1);
      canvas.drawLine(p0, p1, paint);
    }

    // Sun indicator at t = 0.75
    final sunCenter = _quadPoint(size, 0.76);
    canvas.drawCircle(sunCenter, 4.5, Paint()..color = const Color(0xFFE89A4E));
    canvas.drawCircle(
      sunCenter,
      4.5,
      Paint()
        ..color = const Color(0xFF222222)
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1.2,
    );
  }

  Offset _quadPoint(Size size, double t) {
    final x = size.width * t;
    final y = size.height * (0.85 - 0.65 * math.sin(math.pi * t));
    return Offset(x, y);
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) => false;
}
