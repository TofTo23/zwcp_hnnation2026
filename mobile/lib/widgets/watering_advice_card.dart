import 'package:flutter/material.dart';
import '../models/report_data.dart';

class WateringAdviceCard extends StatefulWidget {
  final ReportData report;
  final Future<bool> Function(double netMm) onLogWatering;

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
    final rain48 = sim?.rain48h;

    final nowM3 = sim == null ? 0.0 : (_noRainScenario ? sim.dryNowWaterM3 : sim.nowWaterM3);
    final nowStress = sim == null ? 0 : (_noRainScenario ? sim.dryNowStressDays : sim.nowStressDays);
    final waitM3 = sim == null ? 0.0 : (_noRainScenario ? sim.dryWaitWaterM3 : sim.waitWaterM3);
    final waitStress = sim == null ? 0 : (_noRainScenario ? sim.dryWaitStressDays : sim.waitStressDays);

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
          // Main Decision Banner
          Container(
            padding: const EdgeInsets.all(16),
            decoration: BoxDecoration(
              color: isNow ? const Color(0xFFDC2626) : const Color(0xFF146C43),
              borderRadius: BorderRadius.circular(16),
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
                          fontWeight: FontWeight.w800,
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
                  child: _buildDoseBox('Urządzenie', a.doseGrossMm != null ? '${a.doseGrossMm!.toStringAsFixed(0)} mm' : '–', 'brutto'),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: _buildDoseBox('Całe pole', a.m3Parcel != null ? '${a.m3Parcel!.toStringAsFixed(0)} m³' : '–', 'łącznie'),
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
                fontWeight: FontWeight.w700,
                color: Color(0xFF14211A),
              ),
            ),
            const SizedBox(height: 8),

            // Open-Meteo 48h Rain Probability & Expected mm Banner
            if (rain48 != null) ...[
              Container(
                width: double.infinity,
                padding: const EdgeInsets.all(12),
                decoration: BoxDecoration(
                  color: const Color(0xFFF5F7F5),
                  borderRadius: BorderRadius.circular(14),
                  border: Border.all(color: const Color(0xFFE4E9E5)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Text(
                          'Prognoza 48h (${rain48.source})',
                          style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFF14211A)),
                        ),
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                          decoration: BoxDecoration(
                            color: const Color(0xFFE8F5EE),
                            borderRadius: BorderRadius.circular(999),
                            border: Border.all(color: const Color(0xFFC2E5D2)),
                          ),
                          child: Text(
                            'Szansa: ${rain48.probPct != null ? '${rain48.probPct}%' : 'brak danych'} · ${rain48.precipMm.toStringAsFixed(1)} mm',
                            style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: Color(0xFF146C43)),
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 6),
                    Text(
                      'Jutro: ${rain48.tomorrowProbPct != null ? '${rain48.tomorrowProbPct}%' : '–'} (${rain48.tomorrowMm.toStringAsFixed(1)} mm) · Pojutrze: ${rain48.dayAfterProbPct != null ? '${rain48.dayAfterProbPct}%' : '–'} (${rain48.dayAfterMm.toStringAsFixed(1)} mm)',
                      style: const TextStyle(fontSize: 11, color: Color(0xFF47574D)),
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 10),
            ],

            Text(
              'Jeśli poczekasz: ${(waitM3 - nowM3).abs() < 5 ? "takie samo zużycie" : "${(waitM3 - nowM3).abs().toStringAsFixed(0)} m³ więcej"}, ${waitStress - nowStress} dni stresu.',
              style: const TextStyle(fontSize: 12, color: Color(0xFF47574D), fontWeight: FontWeight.w600),
            ),
            const SizedBox(height: 8),
            GestureDetector(
              onTap: () => setState(() => _noRainScenario = !_noRainScenario),
              child: Container(
                padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
                decoration: BoxDecoration(
                  color: const Color(0xFFF5F7F5),
                  borderRadius: BorderRadius.circular(10),
                  border: Border.all(color: const Color(0xFFE4E9E5)),
                ),
                child: Row(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Checkbox(
                      value: _noRainScenario,
                      onChanged: (v) => setState(() => _noRainScenario = v ?? false),
                      activeColor: const Color(0xFF146C43),
                      materialTapTargetSize: MaterialTapTargetSize.shrinkWrap,
                    ),
                    const SizedBox(width: 4),
                    const Text(
                      'Jeśli deszcz ominie pole (2 dni)',
                      style: TextStyle(fontSize: 12, color: Color(0xFF14211A)),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 12),
            ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: Container(
                decoration: BoxDecoration(
                  color: Colors.white,
                  border: Border.all(color: const Color(0xFFE4E9E5)),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Table(
                  border: const TableBorder(
                    horizontalInside: BorderSide(color: Color(0xFFE4E9E5)),
                  ),
                  children: [
                    const TableRow(
                      decoration: BoxDecoration(color: Color(0xFFF5F7F5)),
                      children: [
                        Padding(padding: EdgeInsets.all(10), child: Text('Wariant', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 11.5))),
                        Padding(padding: EdgeInsets.all(10), child: Text('Woda', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 11.5))),
                        Padding(padding: EdgeInsets.all(10), child: Text('Stres', style: TextStyle(fontWeight: FontWeight.w700, fontSize: 11.5))),
                      ],
                    ),
                    TableRow(
                      children: [
                        const Padding(padding: EdgeInsets.all(10), child: Text('Podlej od razu', style: TextStyle(fontSize: 12))),
                        Padding(padding: const EdgeInsets.all(10), child: Text('${nowM3.toStringAsFixed(0)} m³', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700))),
                        Padding(padding: const EdgeInsets.all(10), child: Text('$nowStress dni', style: const TextStyle(fontSize: 12))),
                      ],
                    ),
                    TableRow(
                      children: [
                        const Padding(padding: EdgeInsets.all(10), child: Text('Poczekaj 48h', style: TextStyle(fontSize: 12))),
                        Padding(padding: const EdgeInsets.all(10), child: Text('${waitM3.toStringAsFixed(0)} m³', style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700))),
                        Padding(padding: const EdgeInsets.all(10), child: Text('$waitStress dni', style: const TextStyle(fontSize: 12))),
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
              child: Text(_statusMsg!, style: const TextStyle(fontSize: 12, color: Color(0xFF146C43), fontWeight: FontWeight.w600)),
            ),
          SizedBox(
            width: double.infinity,
            height: 48,
            child: ElevatedButton.icon(
              onPressed: (_isSaving || a.doseNetMm == null)
                  ? null
                  : () async {
                      setState(() => _isSaving = true);
                      final ok = await widget.onLogWatering(a.doseNetMm!);
                      setState(() {
                        _isSaving = false;
                        _statusMsg = ok
                            ? 'Zapisano podlewanie (${a.doseNetMm!.toStringAsFixed(0)} mm do gleby).'
                            : 'Nie udało się zapisać podlewania – brak połączenia z serwerem.';
                      });
                    },
              icon: _isSaving
                  ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white))
                  : const Icon(Icons.check_rounded, size: 18),
              label: Text(_isSaving ? 'Zapisuję...' : a.doseGrossMm != null ? 'Zapisz podlewanie (${a.doseGrossMm!.toStringAsFixed(0)} mm)' : 'Brak zaleconej dawki'),
              style: ElevatedButton.styleFrom(
                backgroundColor: const Color(0xFF146C43),
                foregroundColor: Colors.white,
                shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(14)),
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
      padding: const EdgeInsets.all(11),
      decoration: BoxDecoration(
        color: const Color(0xFFF5F7F5),
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: const Color(0xFFE4E9E5)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(title, style: const TextStyle(fontSize: 10, color: Color(0xFF6B7C71), fontWeight: FontWeight.w600)),
          const SizedBox(height: 3),
          Text(val, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Color(0xFF14211A))),
          Text(sub, style: const TextStyle(fontSize: 9.5, color: Color(0xFF6B7C71))),
        ],
      ),
    );
  }
}
