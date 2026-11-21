import 'package:flutter/material.dart';

class WeatherCard extends StatelessWidget {
  final double rain3Mm;
  final double et0Mm;
  final String region;
  final double airTempC;
  final double soilTempC;
  final int humidityPct;
  final double windMs;

  const WeatherCard({
    super.key,
    required this.rain3Mm,
    required this.et0Mm,
    required this.region,
    this.airTempC = 24.0,
    this.soilTempC = 21.0,
    this.humidityPct = 58,
    this.windMs = 3.8,
  });

  Color _tempColor(double c) {
    if (c < 10) return const Color(0xFF0284C7); // cold blue
    if (c < 20) return const Color(0xFF16A34A); // mild green
    if (c <= 27) return const Color(0xFFEA580C); // warm orange
    return const Color(0xFFDC2626); // hot red
  }

  Color _humidityColor(int pct) {
    if (pct < 40) return const Color(0xFFEA580C); // dry orange
    if (pct <= 70) return const Color(0xFF0D9488); // optimal teal
    return const Color(0xFF2563EB); // humid blue
  }

  @override
  Widget build(BuildContext context) {
    final dailyEt0 = et0Mm / 7.0;
    final et0Ratio = (dailyEt0 / 7.0).clamp(0.1, 1.0);
    final hasRain = rain3Mm > 0.1;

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
                    'Warunki agrometeo',
                    style: TextStyle(
                      fontSize: 15,
                      fontWeight: FontWeight.w700,
                      color: Color(0xFF14211A),
                    ),
                  ),
                  Text(
                    'IMGW & Open-Meteo · $region',
                    style: const TextStyle(fontSize: 11.5, color: Color(0xFF6B7C71)),
                  ),
                ],
              ),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
                decoration: BoxDecoration(
                  color: const Color(0xFFF5F7F5),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: const Color(0xFFE4E9E5)),
                ),
                child: Row(
                  children: [
                    Icon(Icons.wb_sunny_outlined, size: 16, color: _tempColor(airTempC)),
                    const SizedBox(width: 5),
                    Text(
                      '+${airTempC.toStringAsFixed(0)}°C',
                      style: const TextStyle(
                        fontSize: 14,
                        fontWeight: FontWeight.w700,
                        color: Color(0xFF14211A),
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          // 2x2 Modern SaaS Bento Grid with semantic value-reactive icon colors
          Row(
            children: [
              Expanded(
                child: _kpiTile(
                  'Temp. gleby (20 cm)',
                  '+${soilTempC.toStringAsFixed(0)}°C',
                  Icons.thermostat_outlined,
                  _tempColor(soilTempC),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _kpiTile(
                  'Wilgotność pow.',
                  '$humidityPct%',
                  Icons.water_drop_outlined,
                  _humidityColor(humidityPct),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Row(
            children: [
              Expanded(
                child: _kpiTile(
                  'Wiatr na polu',
                  '${windMs.toStringAsFixed(1)} m/s',
                  Icons.air_rounded,
                  const Color(0xFF0284C7), // blue wind icon
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: _kpiTile(
                  'Opad (3 dni)',
                  '${rain3Mm.toStringAsFixed(1)} mm',
                  hasRain ? Icons.umbrella_rounded : Icons.cloud_outlined,
                  hasRain ? const Color(0xFF2563EB) : const Color(0xFF64748B),
                ),
              ),
            ],
          ),
          const SizedBox(height: 14),
          // Evaporative Demand Bar (ET0)
          Container(
            padding: const EdgeInsets.all(12),
            decoration: BoxDecoration(
              color: const Color(0xFFF5F7F5),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Column(
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    const Text(
                      'Parowanie dzienne (ET0)',
                      style: TextStyle(fontSize: 11.5, fontWeight: FontWeight.w600, color: Color(0xFF47574D)),
                    ),
                    Text(
                      '${dailyEt0.toStringAsFixed(1)} mm/d · wysokie',
                      style: const TextStyle(fontSize: 11.5, fontWeight: FontWeight.w700, color: Color(0xFFD97706)),
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                ClipRRect(
                  borderRadius: BorderRadius.circular(999),
                  child: LinearProgressIndicator(
                    value: et0Ratio,
                    minHeight: 6,
                    backgroundColor: const Color(0xFFE4E9E5),
                    valueColor: const AlwaysStoppedAnimation<Color>(Color(0xFFD97706)),
                  ),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _kpiTile(String label, String value, IconData icon, Color iconColor) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: const Color(0xFFF5F7F5),
        borderRadius: BorderRadius.circular(14),
      ),
      child: Row(
        children: [
          Icon(icon, size: 19, color: iconColor),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(label, style: const TextStyle(fontSize: 10.5, color: Color(0xFF6B7C71))),
                const SizedBox(height: 2),
                Text(
                  value,
                  style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: Color(0xFF14211A)),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}
