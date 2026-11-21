import 'package:flutter/material.dart';
import '../models/report_data.dart';

class WateringAdviceCard extends StatefulWidget {
  final ReportData report;
  final Function(double grossMm) onLogWatering;

  const WateringAdviceCard({
    super.key,
    required this.report,
    required this.onLogWatering,
  });

  @override
  State<WateringAdviceCard> createState() => _WateringAdviceCardState();
}

class _WateringAdviceCardState extends State<WateringAdviceCard> {
  bool _noRainScenario = false;
  bool _isSaving = false;
  String? _statusMsg;

  @override
  Widget build(BuildContext context) {
    final a = widget.report;
    final isNow = a.decision == 'now';
    final sim = a.comparison;

    return Container(
      decoration: BoxDecoration(
        color: const Color(0xFFF7F6F2),
        borderRadius: BorderRadius.circular(24),
      ),
      padding: const EdgeInsets.all(20),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          // Main Decision Banner
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: isNow ? const Color(0xFFD94B4B) : const Color(0xFF109E6B),
              borderRadius: BorderRadius.circular(18),
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(
                  isNow ? Icons.water_drop_rounded : Icons.check_circle_rounded,
                  color: Colors.white,
                  size: 26,
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        a.headline,
                        style: const TextStyle(
                          color: Colors.white,
                          fontSize: 15.5,
                          fontWeight: FontWeight.w700,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        a.reason,
                        style: const TextStyle(
                          color: Colors.white70,
                          fontSize: 12,
                          height: 1.35,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),

          if (a.doseNetMm != null) ...[
            const SizedBox(height: 14),
            Row(
              children: [
                Expanded(
                  child: _buildDoseBox('Dawka netto', '${a.doseNetMm!.toStringAsFixed(0)} mm', 'do gleby'),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _buildDoseBox('Urządzenie', '${a.doseGrossMm?.toStringAsFixed(0) ?? 33} mm', 'brutto'),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _buildDoseBox('Całe pole', '${a.m3Parcel?.toStringAsFixed(0) ?? 4900} m³', 'łącznie'),
                ),
              ],
            ),
          ],

          if (sim != null) ...[
            const SizedBox(height: 18),
            const Text(
              'Podlać czy poczekać 48 godzin?',
              style: TextStyle(
                fontSize: 15,
                fontWeight: FontWeight.w600,
                color: Color(0xFF222222),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Jeśli poczekasz: ${(sim.waitWaterM3 - sim.nowWaterM3).abs() < 5 ? "takie samo zużycie" : "${(sim.waitWaterM3 - sim.nowWaterM3).abs().toStringAsFixed(0)} m³ więcej"}, ${sim.waitStressDays - sim.nowStressDays} dni stresu.',
              style: const TextStyle(fontSize: 12, color: Color(0xFF6B6860)),
            ),
            const SizedBox(height: 10),
            GestureDetector(
              onTap: () => setState(() => _noRainScenario = !_noRainScenario),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(
                  color: const Color(0xFFEFECE6),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Checkbox(
                      value: _noRainScenario,
                      onChanged: (v) => setState(() => _noRainScenario = v ?? false),
                      activeColor: const Color(0xFFE89A4E),
                      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    const SizedBox(width: 4),
                    const Text(
                      'Jeśli deszcz ominie pole (2 dni)',
                      style: TextStyle(fontSize: 12, color: Color(0xFF262626)),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            ClipRRect(
              borderRadius: BorderRadius.circular(14),
              child: Container(
                color: Colors.white,
                child: Table(
                  border: const TableBorder(
                    horizontalInside: BorderSide(color: Color(0xFFF0EEE8)),
                  ),
                  children: [
                    const TableRow(
                      decoration: BoxDecoration(color: Color(0xFFEFECE6)),
                      children: [
                        Padding(padding: EdgeInsets.all(10), child: Text('Wariant', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 11.5))),
                        Padding(padding: EdgeInsets.all(10), child: Text('Woda', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 11.5))),
                        Padding(padding: EdgeInsets.all(10), child: Text('Stres', style: TextStyle(fontWeight: FontWeight.w600, fontSize: 11.5))),
                      ],
                    ),
                    TableRow(
                      children: [
                        const Padding(padding: EdgeInsets.all(10), child: Text('Podlej od razu', style: TextStyle(fontSize: 12))),
                        Padding(padding: const EdgeInsets.all(10), child: Text('${sim.nowWaterM3.toStringAsFixed(0)} m³', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600))),
                        Padding(padding: const EdgeInsets.all(10), child: Text('${sim.nowStressDays} dni', style: const TextStyle(fontSize: 12))),
                      ],
                    ),
                    TableRow(
                      children: [
                        const Padding(padding: EdgeInsets.all(10), child: Text('Poczekaj 48h', style: TextStyle(fontSize: 12))),
                        Padding(padding: const EdgeInsets.all(10), child: Text('${sim.waitWaterM3.toStringAsFixed(0)} m³', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600))),
                        Padding(padding: const EdgeInsets.all(10), child: Text('${sim.waitStressDays} dni', style: const TextStyle(fontSize: 12))),
                      ],
                    ),
                  ],
                ),
              ),
            ),
          ],

          const SizedBox(height: 16),
          if (_statusMsg != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(_statusMsg!, style: const TextStyle(fontSize: 12, color: Color(0xFF109E6B), fontWeight: FontWeight.w600)),
            ),
          SizedBox(
            width: double.infinity,
            height: 48,
            child: ElevatedButton.icon(
              onPressed: _isSaving
                  ? null
                  : () async {
                      setState(() => _isSaving = true);
                      await widget.onLogWatering(a.doseGrossMm ?? 33.0);
                      setState(() {
                        _isSaving = false;
                        _statusMsg = 'Zapisano wykonanie podlewania na działce.';
                      });
                    },
              icon: _isSaving
                  ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Icon(Icons.check_rounded, size: 18),
              label: Text(_isSaving ? 'Zapisuję...' : 'Zapisz podlewanie (${(a.doseGrossMm ?? 33).toStringAsFixed(0)} mm)'),
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF109E6B),
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                elevation: 0,
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildDoseBox(String title, String val, String sub) {
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: const TextStyle(fontSize: 10.5, color: Color(0xFF8C8980), fontWeight: FontWeight.w500)),
          const SizedBox(height: 3),
          Text(val, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: Color(0xFF222222))),
          Text(sub, style: const TextStyle(fontSize: 10, color: Color(0xFF8C8980))),
        ],
      ),
    );
  }
}
