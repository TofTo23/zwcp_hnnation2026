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
  bool _isLoading = true;

  @override
  void initState() {
    super.initState();
    _currentConfig = widget.config;
    _api = ApiService(_currentConfig);
    _loadReport();
  }

  Future<void> _loadReport() async {
    setState(() => _isLoading = true);
    final rep = await _api.fetchReport();
    setState(() {
      _report = rep;
      _isLoading = false;
    });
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
      backgroundColor: const Color(0xFFF8FAFC),
      appBar: AppBar(
        elevation: 0,
        backgroundColor: Colors.white,
        foregroundColor: const Color(0xFF0F172A),
        title: Row(
          children: [
            Container(
              padding: const EdgeInsets.all(6),
              decoration: BoxDecoration(
                color: const Color(0xFFECFDF5),
                borderRadius: BorderRadius.circular(10),
              ),
              child: const Icon(Icons.eco_rounded, color: Color(0xFF15803D), size: 22),
            ),
            const SizedBox(width: 10),
            Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Dzień dobry!',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800),
                ),
                Text(
                  '${_currentConfig.region} · ${_currentConfig.cropName}',
                  style: const TextStyle(fontSize: 12, color: Color(0xFF64748B), fontWeight: FontWeight.w500),
                ),
              ],
            ),
          ],
        ),
        actions: [
          IconButton(
            tooltip: 'Zeskanuj kod QR innej działki',
            icon: const Icon(Icons.qr_code_scanner_rounded, color: Color(0xFF15803D)),
            onPressed: _scanNewParcel,
          ),
          IconButton(
            tooltip: 'Odśwież',
            icon: const Icon(Icons.refresh_rounded, color: Color(0xFF64748B)),
            onPressed: _loadReport,
          ),
        ],
      ),
      body: _isLoading
          ? const Center(child: CircularProgressIndicator(color: Color(0xFF15803D)))
          : RefreshIndicator(
              color: const Color(0xFF15803D),
              onRefresh: _loadReport,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  // Active Parcel Card Banner
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
                    decoration: BoxDecoration(
                      color: const Color(0xFFECFDF5),
                      borderRadius: BorderRadius.circular(14),
                      border: Border.all(color: const Color(0xFFA7F3D0)),
                    ),
                    child: Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Row(
                          children: [
                            const Icon(Icons.place_rounded, size: 18, color: Color(0xFF047857)),
                            const SizedBox(width: 6),
                            Text(
                              'Działka: ${_currentConfig.parcelId}',
                              style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w700, color: Color(0xFF047857)),
                            ),
                          ],
                        ),
                        Text(
                          '${_currentConfig.areaHa.toStringAsFixed(1)} ha',
                          style: const TextStyle(fontSize: 12, fontWeight: FontWeight.w600, color: Color(0xFF047857)),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(height: 14),

                  // 1. Agrotech Weather Card
                  if (_report != null)
                    WeatherCard(
                      rain3Mm: _report!.rainNext3Mm,
                      et0Mm: _report!.et0Next7Mm,
                      region: _currentConfig.region,
                    ),
                  const SizedBox(height: 14),

                  // 2. 3D Soil Moisture Cylinders Card
                  if (_report != null)
                    SoilCylindersCard(
                      waterPct: _report!.waterPct,
                      cropName: _currentConfig.cropName,
                    ),
                  const SizedBox(height: 14),

                  // 3. Watering Decision & 48h Comparison Card
                  if (_report != null)
                    WateringAdviceCard(
                      report: _report!,
                      onLogWatering: (dose) => _api.logWatering(dose),
                    ),
                  const SizedBox(height: 24),
                ],
              ),
            ),
    );
  }
}
