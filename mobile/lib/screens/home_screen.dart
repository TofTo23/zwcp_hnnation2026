import 'package:flutter/material.dart';
import '../models/parcel_config.dart';
import '../models/report_data.dart';
import '../services/api_service.dart';
import '../widgets/weather_card.dart';
import '../widgets/soil_cylinders_card.dart';
import '../widgets/watering_advice_card.dart';
import 'qr_scanner_screen.dart';

class HomeScreen extends StatefulWidget {
  final ParcelConfig config;

  const HomeScreen({super.key, required this.config});

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  late ParcelConfig _currentConfig;
  late ApiService _api;
  ReportData? _report;
  String? _error;
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _currentConfig = widget.config;
    _api = ApiService(_currentConfig);
    _loadReport();
  }

  Future<void> _loadReport() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final rep = await _api.fetchReport();
      setState(() {
        _report = rep;
        _isLoading = false;
      });
    } catch (e) {
      setState(() {
        _report = null;
        _error = e.toString();
        _isLoading = false;
      });
    }
  }

  void _scanNewParcel() async {
    final result = await Navigator.of(context).push<ParcelConfig>(
      MaterialPageRoute(builder: (_) => const QrScannerScreen()),
    );
    if (result != null) {
      setState(() {
        _currentConfig = result;
        _api = ApiService(_currentConfig);
      });
      _loadReport();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: const Color(0xFFF5F7F5),
      appBar: AppBar(
        elevation: 0,
        scrolledUnderElevation: 0,
        backgroundColor: Colors.white,
        surfaceTintColor: Colors.transparent,
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(1),
          child: Container(height: 1, color: const Color(0xFFE4E9E5)),
        ),
        title: Row(
          children: [
            Container(
              width: 34,
              height: 34,
              decoration: BoxDecoration(
                color: const Color(0xFF146C43),
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Icon(Icons.water_drop_rounded, color: Colors.white, size: 19),
            ),
            const SizedBox(width: 10),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'HydroPlon',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: Color(0xFF14211A)),
                ),
                Text(
                  '${_currentConfig.region} · ${_currentConfig.cropName}',
                  style: const TextStyle(fontSize: 11.5, color: Color(0xFF6B7C71), fontWeight: FontWeight.w500),
                ),
              ],
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Sparuj inną działkę (QR)',
            onPressed: _scanNewParcel,
            icon: const Icon(Icons.qr_code_scanner_rounded, color: Color(0xFF146C43), size: 22),
          ),
          IconButton(
            tooltip: 'Odśwież',
            onPressed: _loadReport,
            icon: const Icon(Icons.refresh_rounded, color: Color(0xFF6B7C71), size: 22),
          ),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator(color: Color(0xFF146C43)))
          : _error != null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    const Icon(Icons.cloud_off_rounded, size: 40, color: Color(0xFF6B7C71)),
                    const SizedBox(height: 12),
                    Text(_error!, textAlign: TextAlign.center,
                        style: const TextStyle(fontSize: 14, color: Color(0xFF14211A))),
                    const SizedBox(height: 16),
                    Wrap(spacing: 10, alignment: WrapAlignment.center, children: [
                      ElevatedButton(onPressed: _loadReport, child: const Text('Spróbuj ponownie')),
                      OutlinedButton(onPressed: _scanNewParcel, child: const Text('Zeskanuj kod QR')),
                    ]),
                  ],
                ),
              ),
            )
          : RefreshIndicator(
              color: const Color(0xFF146C43),
              onRefresh: _loadReport,
              child: ListView(
                padding: const EdgeInsets.fromLTRB(16, 14, 16, 24),
                children: [
                  // Modern SaaS Active Field Context Pill
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                    decoration: BoxDecoration(
                      color: const Color(0xFFE8F5EE),
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: const Color(0xFFC2E5D2)),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.verified_outlined, size: 16, color: Color(0xFF146C43)),
                            const SizedBox(width: 6),
                            Text(
                              'Działka ${_currentConfig.parcelId}',
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF146C43)),
                            ),
                          ],
                        ),
                        Text(
                          (_report?.parcelAreaHa ?? _currentConfig.areaHa) != null
                              ? '${(_report?.parcelAreaHa ?? _currentConfig.areaHa)!.toStringAsFixed(2)} ha'
                              : '',
                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF146C43)),
                        ),
                      ],
                    ),
                  ),
                  Padding(
                    padding: const EdgeInsets.only(top: 8, left: 4),
                    child: Text(
                      'Ustawienia z przeglądarki: ${_currentConfig.cropName}'
                      '${_currentConfig.plantingDate != null ? ' · siew ${_currentConfig.plantingDate}' : ' · siew: typowy termin'}',
                      style: const TextStyle(fontSize: 12, color: Color(0xFF6B7C71)),
                    ),
                  ),
                  const SizedBox(height: 14),

                  // 1. Decision first – what to do today
                  if (_report != null)
                    WateringAdviceCard(
                      report: _report!,
                      onLogWatering: (dose) => _api.logWatering(dose),
                    ),
                  const SizedBox(height: 14),

                  // 2. Two numbers a farmer needs: water in soil, rain coming
                  if (_report != null)
                    Row(children: [
                      Expanded(child: _bigTile(Icons.water_drop_rounded, 'Woda w glebie',
                          _report!.waterPct != null ? '${_report!.waterPct!.round()}%' : '–', _report!.waterLabel)),
                      const SizedBox(width: 12),
                      Expanded(child: _bigTile(Icons.umbrella_rounded, 'Deszcz w 3 dni',
                          _report!.rainNext3Mm != null ? '${_report!.rainNext3Mm!.round()} mm' : '–', 'prognoza pogody')),
                    ]),
                  const SizedBox(height: 14),

                  // 3. Technical details hidden by default
                  if (_report != null)
                    Container(
                      decoration: BoxDecoration(
                        color: Colors.white,
                        borderRadius: BorderRadius.circular(20),
                        border: Border.all(color: const Color(0xFFE4E9E5)),
                      ),
                      child: Theme(
                        data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
                        child: ExpansionTile(
                          title: const Text('Więcej szczegółów',
                              style: TextStyle(fontSize: 15, fontWeight: FontWeight.w700, color: Color(0xFF14211A))),
                          subtitle: const Text('gleba, pogoda – dla doradcy',
                              style: TextStyle(fontSize: 12, color: Color(0xFF6B7C71))),
                          childrenPadding: const EdgeInsets.fromLTRB(8, 0, 8, 12),
                          children: [
                            SoilCylindersCard(
                              waterPct: _report!.waterPct,
                              cropName: _currentConfig.cropName,
                              waterLabel: _report!.waterLabel,
                              inSeason: _report!.inSeason,
                              rootDepthCm: _report!.rootDepthCm,
                              tawRootMm: _report!.tawRootMm,
                              stressPct: _report!.stressPct,
                            ),
                            const SizedBox(height: 12),
                            WeatherCard(
                              rain3Mm: _report!.rainNext3Mm,
                              et0Mm: _report!.et0Next7Mm,
                              region: _currentConfig.region,
                              airTempC: _report!.airTempC,
                              windMs: _report!.windMs,
                              station: _report!.synopStation,
                              stationKm: _report!.synopDistanceKm,
                              etcMmDay: _report!.etcMmDay,
                              radarSsmPct: _report!.radarSsmPct,
                              radarDate: _report!.radarDate,
                            ),
                          ],
                        ),
                      ),
                    ),
                ],
              ),
            ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
          child: Row(children: [
            Expanded(
              child: OutlinedButton.icon(
                onPressed: _loadReport,
                icon: const Icon(Icons.refresh_rounded),
                label: const Text('Odśwież'),
                style: OutlinedButton.styleFrom(
                  minimumSize: const Size.fromHeight(52),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(26)),
                  foregroundColor: const Color(0xFF146C43),
                ),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: FilledButton.icon(
                onPressed: _scanNewParcel,
                icon: const Icon(Icons.qr_code_scanner_rounded),
                label: const Text('Inne pole'),
                style: FilledButton.styleFrom(
                  minimumSize: const Size.fromHeight(52),
                  shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(26)),
                  backgroundColor: const Color(0xFF146C43),
                ),
              ),
            ),
          ]),
        ),
      ),
    );
  }

  Widget _bigTile(IconData icon, String title, String value, String sub) {
    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: const Color(0xFFE4E9E5)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, color: const Color(0xFF146C43), size: 22),
          const SizedBox(height: 8),
          Text(title, style: const TextStyle(fontSize: 13, color: Color(0xFF6B7C71), fontWeight: FontWeight.w600)),
          const SizedBox(height: 2),
          Text(value, style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w800, color: Color(0xFF14211A))),
          Text(sub, maxLines: 2, overflow: TextOverflow.ellipsis,
              style: const TextStyle(fontSize: 11.5, color: Color(0xFF6B7C71))),
        ],
      ),
    );
  }
}
