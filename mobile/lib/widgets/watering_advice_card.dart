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
          // Main Decision Banner
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: isNow ? const Color(0xFFDC2626) : const Color(0xFF15803D),
              borderRadius: BorderRadius.circular(16),
            ),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Icon(
                  isNow ? Icons.water_drop_rounded : Icons.check_circle_rounded,
                  color: Colors.white,
                  size: 28,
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
                          fontSize: 16,
                          fontWeight: FontWeight.w800,
                        ),
                      ),
                      const SizedBox(height: 4),
                      Text(
                        a.reason,
                        style: const TextStyle(
                          color: Colors.white70,
                          fontSize: 12,
                          height: 1.3,
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),

          if (a.doseNetMm != null) ...[
            const SizedBox(height: 16),
            Row(
              children: [
                Expanded(
                  child: _buildDoseBox('Dawka netto', '${a.doseNetMm!.toStringAsFixed(0)} mm', 'do strefy korzeni'),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _buildDoseBox('Ustaw urządzenie', '${a.doseGrossMm?.toStringAsFixed(0) ?? 33} mm', 'ze stratami'),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: _buildDoseBox('Na całe pole', '${a.m3Parcel?.toStringAsFixed(0) ?? 4900} m³', 'woda łączna'),
                ),
              ],
            ),
          ],

          // 48h Comparison Table
          if (sim != null) ...[
            const SizedBox(height: 20),
            const Divider(color: Color(0xFFF1F5F9), height: 1),
            const SizedBox(height: 16),
            const Text(
              'Podlać czy poczekać 48 godzin?',
              style: TextStyle(
                fontSize: 15,
                fontWeight: FontWeight.w700,
                color: Color(0xFF0F172A),
              ),
            ),
            const SizedBox(height: 6),
            Text(
              'Jeśli poczekasz: ${(sim.waitWaterM3 - sim.nowWaterM3).abs() < 5 ? "takie samo zużycie wody" : "${(sim.waitWaterM3 - sim.nowWaterM3).abs().toStringAsFixed(0)} m³ więcej"}, ${sim.waitStressDays - sim.nowStressDays} dni stresu.',
              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Color(0xFF0F172A)),
            ),
            const SizedBox(height: 8),
            GestureDetector(
              onTap: () => setState(() => _noRainScenario = !_noRainScenario),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(
                  color: const Color(0xFFF8FAFC),
                  borderRadius: BorderRadius.circular(8),
                  border: Border.all(color: const Color(0xFFE2E8F0)),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Checkbox(
                      value: _noRainScenario,
                      onChanged: (v) => setState(() => _noRainScenario = v ?? false),
                      activeColor: const Color(0xFF15803D),
                      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    const SizedBox(width: 4),
                    const Text('Wariant: brak deszczu przez 2 dni', style: TextStyle(fontSize: 12)),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 10),
            // Table
            Table(
              border: TableBorder.all(color: const Color(0xFFE2E8F0), borderRadius: BorderRadius.circular(10)),
              children: [
                const TableRow(
                  decoration: BoxDecoration(color: Color(0xFFF8FAFC)),
                  children: [
                    Padding(padding: EdgeInsets.all(8), child: Text('Wariant', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
                    Padding(padding: EdgeInsets.all(8), child: Text('Woda', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
                    Padding(padding: EdgeInsets.all(8), child: Text('Dni stresu', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 11))),
                  ],
                ),
                TableRow(
                  children: [
                    const Padding(padding: EdgeInsets.all(8), child: Text('Podlej od razu', style: TextStyle(fontSize: 11))),
                    Padding(padding: const EdgeInsets.all(8), child: Text('${sim.nowWaterM3.toStringAsFixed(0)} m³', style: const TextStyle(fontSize: 11))),
                    Padding(padding: const EdgeInsets.all(8), child: Text('${sim.nowStressDays}', style: const TextStyle(fontSize: 11))),
                  ],
                ),
                TableRow(
                  children: [
                    const Padding(padding: EdgeInsets.all(8), child: Text('Poczekaj 48h', style: TextStyle(fontSize: 11))),
                    Padding(padding: const EdgeInsets.all(8), child: Text('${sim.waitWaterM3.toStringAsFixed(0)} m³', style: const TextStyle(fontSize: 11))),
                    Padding(padding: const EdgeInsets.all(8), child: Text('${sim.waitStressDays}', style: const TextStyle(fontSize: 11))),
                  ],
                ),
              ],
            ),
          ],

          // 1-Tap Log Watering Action
          const SizedBox(height: 18),
          if (_statusMsg != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(_statusMsg!, style: const TextStyle(fontSize: 12, color: Color(0xFF047857), fontWeight: FontWeight.w600)),
            ),
          SizedBox(
            width: double.infinity,
            height: 46,
            child: ElevatedButton.icon(
              onPressed: _isSaving
                  ? null
                  : () async {
                      setState(() => _isSaving = true);
                      await widget.onLogWatering(a.doseGrossMm ?? 33.0);
                      setState(() {
                        _isSaving = false;
                        _statusMsg = 'Zapisano wykonanie podlewania na działce!';
                      });
                    },
              icon: _isSaving
                  ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Icon(Icons.check_circle_outline, size: 18),
              label: Text(_isSaving ? 'Zapisuję...' : 'Zapisz podlewanie (${(a.doseGrossMm ?? 33).toStringAsFixed(0)} mm)'),
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF15803D),
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(12)),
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
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: const Color(0xFFF8FAFC),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: const Color(0xFFE2E8F0)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: const TextStyle(fontSize: 10, color: Color(0xFF64748B), fontWeight: FontWeight.w600)),
          const SizedBox(height: 2),
          Text(val, style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w800, color: Color(0xFF0F172A))),
          Text(sub, style: const TextStyle(fontSize: 9, color: Color(0xFF94A3B8))),
        ],
      ),
    );
  }
}
