import 'package:flutter/material.dart';

import '../models/parcel_config.dart';
import '../models/report_data.dart';
import '../services/api_service.dart';
import '../widgets/hp_ui.dart';
import 'qr_scanner_screen.dart';

/// Farmer home screen: aerial photo of the parcel with a weather card on top,
/// a white bottom sheet with today's decision, and a floating bottom bar.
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
  final _scroll = ScrollController();
  bool _saving = false;


  @override
  void initState() {
    super.initState();
    _currentConfig = widget.config;
    _api = ApiService(_currentConfig);
    _loadReport();
  }

  @override
  void dispose() {
    _scroll.dispose();
    super.dispose();
  }

  Future<void> _loadReport() async {
    setState(() {
      _isLoading = true;
      _error = null;
    });
    try {
      final rep = await _api.fetchReport();
      if (!mounted) return;
      setState(() {
        _report = rep;
        _isLoading = false;
      });
    } catch (e) {
      if (!mounted) return;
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
    final r = _report;
    return Scaffold(
      backgroundColor: Hp.soft,
      body: Stack(children: [
        RefreshIndicator(
          color: Hp.green,
          onRefresh: _loadReport,
          child: ListView(
            controller: _scroll,
            padding: EdgeInsets.fromLTRB(16, MediaQuery.of(context).padding.top + 12, 16, 120),
            children: [
              // top bar
              Row(children: [
                Container(
                  padding: const EdgeInsets.fromLTRB(6, 6, 16, 6),
                  decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(99)),
                  child: const Row(mainAxisSize: MainAxisSize.min, children: [
                    RoundIcon(Icons.water_drop, fg: Colors.white, bg: Hp.blue, size: 32),
                    SizedBox(width: 8),
                    Text('HydroPlon', style: TextStyle(fontSize: 15, fontWeight: FontWeight.w800, color: Hp.ink)),
                  ]),
                ),
              ]),
              const SizedBox(height: 16),
              ..._content(r),
            ],
          ),
        ),

        // floating bottom bar
        Positioned(
          left: 0,
          right: 0,
          bottom: 18,
          child: SafeArea(
            top: false,
            child: Center(
              child: Container(
                padding: const EdgeInsets.all(6),
                decoration: BoxDecoration(
                  color: Colors.white,
                  borderRadius: BorderRadius.circular(99),
                  boxShadow: const [BoxShadow(color: Color(0x400F172A), blurRadius: 24, offset: Offset(0, 8))],
                ),
                child: Row(mainAxisSize: MainAxisSize.min, children: [
                  _navButton(Icons.home_outlined, 'Moje pole', true,
                      () => _scroll.animateTo(0, duration: const Duration(milliseconds: 300), curve: Curves.easeOut)),
                  const SizedBox(width: 6),
                  _navButton(Icons.qr_code_scanner_rounded, 'Skanuj kod QR', false, _scanNewParcel),
                  const SizedBox(width: 6),
                  _navButton(Icons.refresh_rounded, 'Odśwież', false, _loadReport),
                ]),
              ),
            ),
          ),
        ),
      ]),
    );
  }

  /// Only what helps on the field: which field, what to do today, how much water, weather.
  List<Widget> _content(ReportData? r) {
    if (_isLoading) {
      return const [
        SizedBox(height: 80),
        Center(child: CircularProgressIndicator(color: Hp.green)),
        SizedBox(height: 12),
        Text('Sprawdzam wodę w glebie i pogodę…', textAlign: TextAlign.center, style: TextStyle(color: Hp.muted)),
      ];
    }
    if (_error != null || r == null) {
      return [
        const SizedBox(height: 40),
        const Center(child: RoundIcon(Icons.cloud_off_rounded, fg: Hp.muted, bg: Colors.white, size: 56)),
        const SizedBox(height: 12),
        Text(_error ?? 'Brak danych', textAlign: TextAlign.center, style: const TextStyle(fontSize: 14, color: Hp.ink)),
        const SizedBox(height: 16),
        _pillButton('Spróbuj ponownie', _loadReport),
        const SizedBox(height: 8),
        _pillButton('Zeskanuj kod QR', _scanNewParcel, ghost: true),
      ];
    }

    final crop = cropStyle(_currentConfig.cropId);
    final area = r.parcelAreaHa ?? _currentConfig.areaHa;
    final planting = _currentConfig.plantingDate;

    return [
      // field
      Container(
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(28)),
        child: Row(children: [
          RoundIcon(crop.icon, fg: crop.fg, bg: crop.bg, size: 48),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(_currentConfig.cropName,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: const TextStyle(fontSize: 20, fontWeight: FontWeight.w800, color: Hp.ink)),
              Text(
                'Działka ${r.parcelLabel ?? _currentConfig.parcelId}${planting != null ? ' · siew $planting' : ''}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontSize: 13, color: Hp.muted),
              ),
            ]),
          ),
          if (area != null)
            Text('${area.toStringAsFixed(2).replaceAll('.', ',')} ha',
                style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: Hp.ink)),
        ]),
      ),
      const SizedBox(height: 12),

      // what to do today
      DecisionCard(r: r),
      if (r.doseGrossMm != null) ...[
        const SizedBox(height: 12),
        Row(children: [
          Expanded(child: _bigNumber('Ustaw na urządzeniu', '${r.doseGrossMm!.round()} mm')),
          if (r.m3Parcel != null) ...[
            const SizedBox(width: 10),
            Expanded(child: _bigNumber('Na całą działkę', '${r.m3Parcel!.round()} m³')),
          ],
        ]),
        const SizedBox(height: 12),
        _pillButton(_saving ? 'Zapisuję…' : 'Podlałem – zapisz', _saving ? () {} : () => _logWatering(r)),
      ],
      const SizedBox(height: 12),

      // weather
      WeatherGlassCard(r: r),
    ];
  }

  Future<void> _logWatering(ReportData r) async {
    if (r.doseNetMm == null) return;
    setState(() => _saving = true);
    final ok = await _api.logWatering(r.doseNetMm!);
    if (!mounted) return;
    setState(() => _saving = false);
    ScaffoldMessenger.of(context).showSnackBar(SnackBar(
      content: Text(ok ? 'Zapisano podlewanie.' : 'Nie udało się zapisać – sprawdź internet.'),
    ));
  }

  Widget _bigNumber(String label, String value) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
        decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(22)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(label, style: const TextStyle(fontSize: 12, color: Hp.muted, fontWeight: FontWeight.w600)),
          Text(value, style: const TextStyle(fontSize: 24, fontWeight: FontWeight.w800, color: Hp.ink)),
        ]),
      );

  Widget _pillButton(String label, VoidCallback onTap, {bool ghost = false}) => SizedBox(
        height: 52,
        child: ghost
            ? OutlinedButton(
                onPressed: onTap,
                style: OutlinedButton.styleFrom(
                  foregroundColor: Hp.green,
                  side: const BorderSide(color: Hp.green, width: 1.5),
                  shape: const StadiumBorder(),
                ),
                child: Text(label, style: const TextStyle(fontWeight: FontWeight.w700)),
              )
            : FilledButton(
                onPressed: onTap,
                style: FilledButton.styleFrom(backgroundColor: Hp.green, shape: const StadiumBorder()),
                child: Text(label, style: const TextStyle(fontWeight: FontWeight.w700)),
              ),
      );

  Widget _navButton(IconData icon, String tip, bool active, VoidCallback onTap) => Tooltip(
        message: tip,
        child: Material(
          color: active ? Hp.green : Colors.transparent,
          shape: const CircleBorder(),
          child: InkWell(
            customBorder: const CircleBorder(),
            onTap: onTap,
            child: SizedBox(
              width: 52,
              height: 52,
              child: Icon(icon, color: active ? Colors.white : Hp.ink2, size: 24),
            ),
          ),
        ),
      );
}
