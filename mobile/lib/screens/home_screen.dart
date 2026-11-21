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
  int _selectedCropIdx = 1;
  int _navIdx = 0;

  final List<String> _cropTabs = ['Przegląd', 'Ziemniak', 'Pszenica', 'Kukurydza'];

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
      backgroundColor: Colors.white,
      body: SafeArea(
        child: _isLoading
            ? const Center(child: CircularProgressIndicator(color: Color(0xFF109E6B)))
            : RefreshIndicator(
                color: const Color(0xFF109E6B),
                onRefresh: _loadReport,
                child: ListView(
                  padding: const EdgeInsets.fromLTRB(20, 16, 20, 24),
                  children: [
                    // Header: "Dzień dobry!" + circular notification/QR button with coral dot
                    Row(
                      mainAxisAlignment: MainAxisAlignment.spaceBetween,
                      children: [
                        Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              'Dzień dobry!',
                              style: TextStyle(
                                fontSize: 22,
                                fontWeight: FontWeight.w700,
                                color: Color(0xFF222222),
                                letterSpacing: -0.4,
                              ),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              '${_currentConfig.region} · ${_currentConfig.areaHa.toStringAsFixed(1)} ha',
                              style: const TextStyle(
                                fontSize: 12,
                                color: Color(0xFF8C8980),
                              ),
                            ),
                          ],
                        ),
                        GestureDetector(
                          onTap: _scanNewParcel,
                          child: Stack(
                            clipBehavior: Clip.none,
                            children: [
                              Container(
                                width: 42,
                                height: 42,
                                decoration: const BoxDecoration(
                                  color: Color(0xFFF7F6F2),
                                  shape: BoxShape.circle,
                                ),
                                child: const Icon(
                                  Icons.notifications_none_rounded,
                                  color: Color(0xFF222222),
                                  size: 22,
                                ),
                              ),
                              Positioned(
                                top: 2,
                                right: 2,
                                child: Container(
                                  width: 8,
                                  height: 8,
                                  decoration: const BoxDecoration(
                                    color: Color(0xFFD94B4B),
                                    shape: BoxShape.circle,
                                  ),
                                ),
                              ),
                            ],
                          ),
                        ),
                      ],
                    ),
                    const SizedBox(height: 20),

                    // Horizontal Crop Filter Pills (matching Agrotech Farmer App)
                    SizedBox(
                      height: 42,
                      child: ListView.separated(
                        scrollDirection: Axis.horizontal,
                        itemCount: _cropTabs.length,
                        separatorBuilder: (_, __) => const SizedBox(width: 8),
                        itemBuilder: (context, index) {
                          final active = index == _selectedCropIdx;
                          return GestureDetector(
                            onTap: () => setState(() => _selectedCropIdx = index),
                            child: Container(
                              padding: const EdgeInsets.symmetric(horizontal: 16),
                              decoration: BoxDecoration(
                                color: active ? const Color(0xFFE89A4E) : const Color(0xFFEFECE6),
                                borderRadius: BorderRadius.circular(16),
                              ),
                              child: Row(
                                children: [
                                  Text(
                                    _cropTabs[index],
                                    style: TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w500,
                                      color: active ? Colors.white : const Color(0xFF262626),
                                    ),
                                  ),
                                  if (index > 0) ...[
                                    const SizedBox(width: 6),
                                    Icon(
                                      Icons.eco_outlined,
                                      size: 16,
                                      color: active ? Colors.white : const Color(0xFF262626),
                                    ),
                                  ],
                                ],
                              ),
                            ),
                          );
                        },
                      ),
                    ),
                    const SizedBox(height: 20),

                    // 1. Warm Cream Weather Card
                    if (_report != null)
                      WeatherCard(
                        rain3Mm: _report!.rainNext3Mm,
                        et0Mm: _report!.et0Next7Mm,
                        region: _currentConfig.region,
                      ),
                    const SizedBox(height: 16),

                    // 2. Warm Cream 3D Isometric Soil Moisture Card
                    if (_report != null)
                      SoilCylindersCard(
                        waterPct: _report!.waterPct,
                        cropName: _currentConfig.cropName,
                      ),
                    const SizedBox(height: 16),

                    // 3. Watering Decision & 48h Comparison Card
                    if (_report != null)
                      WateringAdviceCard(
                        report: _report!,
                        onLogWatering: (dose) => _api.logWatering(dose),
                      ),
                  ],
                ),
              ),
      ),
      bottomNavigationBar: Container(
        height: 68,
        decoration: const BoxDecoration(
          color: Colors.white,
          border: Border(top: BorderSide(color: Color(0xFFF2F0EA))),
        ),
        child: Row(
          mainAxisAlignment: MainAxisAlignment.spaceAround,
          children: [
            _navIcon(0, Icons.grid_view_rounded),
            _navIcon(1, Icons.show_chart_rounded),
            _navIcon(2, Icons.location_on_outlined),
            IconButton(
              onPressed: _scanNewParcel,
              icon: const Icon(Icons.qr_code_scanner_rounded, color: Color(0xFF8C8980), size: 24),
              tooltip: 'Zeskanuj kod QR',
            ),
          ],
        ),
      ),
    );
  }

  Widget _navIcon(int index, IconData icon) {
    final active = _navIdx == index;
    return IconButton(
      onPressed: () => setState(() => _navIdx = index),
      icon: Icon(
        icon,
        size: 24,
        color: active ? const Color(0xFF109E6B) : const Color(0xFF8C8980),
      ),
    );
  }
}
