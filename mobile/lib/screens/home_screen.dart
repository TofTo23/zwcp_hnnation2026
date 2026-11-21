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
  int _navIdx = 0;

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
                  const SizedBox(height: 14),

                  // 1. Soil Profile Segmented Gauge (FAO-56)
                  if (_report != null)
                    SoilCylindersCard(
                      waterPct: _report!.waterPct,
                      cropName: _currentConfig.cropName,
                      waterLabel: _report!.waterLabel,
                      inSeason: _report!.inSeason,
                      rootDepthCm: _report!.rootDepthCm,
                      tawRootMm: _report!.tawRootMm,
                      stressPct: _report!.stressPct,
                    ),
                  const SizedBox(height: 14),

                  // 2. Agrometeo Bento Grid + ET0 Bar
                  if (_report != null)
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
                  const SizedBox(height: 14),

                  // 3. Watering Decision & 48h Comparison Card
                  if (_report != null)
                    WateringAdviceCard(
                      report: _report!,
                      onLogWatering: (dose) => _api.logWatering(dose),
                    ),
                ],
              ),
            ),
      bottomNavigationBar: Container(
        height: 64,
        decoration: const BoxDecoration(
          color: Colors.white,
          border: Border(top: BorderSide(color: Color(0xFFE4E9E5))),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceAround,
          children: [
            _navItem(0, Icons.dashboard_outlined, 'Pulpit'),
            _navItem(1, Icons.water_drop_outlined, 'Bilans 48h'),
            GestureDetector(
              onTap: _scanNewParcel,
              child: const Column(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  Icon(Icons.qr_code_scanner_rounded, size: 22, color: Color(0xFF6B7C71)),
                  SizedBox(height: 2),
                  Text('Skanuj QR', style: TextStyle(fontSize: 10.5, color: Color(0xFF6B7C71), fontWeight: FontWeight.w500)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _navItem(int idx, IconData icon, String label) {
    final active = _navIdx == idx;
    final color = active ? const Color(0xFF146C43) : const Color(0xFF6B7C71);
    return GestureDetector(
      onTap: () => setState(() => _navIdx = idx),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(icon, size: 22, color: color),
          const SizedBox(height: 2),
          Text(
            label,
            style: TextStyle(
              fontSize: 10.5,
              color: color,
              fontWeight: active ? FontWeight.w700 : FontWeight.w500,
            ),
          ),
        ],
      ),
    );
  }
}
