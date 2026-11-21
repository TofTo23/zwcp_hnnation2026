import 'package:flutter/material.dart';
import 'models/parcel_config.dart';
import 'services/storage_service.dart';
import 'screens/home_screen.dart';
import 'screens/qr_scanner_screen.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final savedConfig = await StorageService.loadConfig();
  runApp(HydroPlonApp(initialConfig: savedConfig));
}

class HydroPlonApp extends StatelessWidget {
  final ParcelConfig? initialConfig;

  const HydroPlonApp({super.key, this.initialConfig});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'HydroPlon Mobilny',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF109E6B),
          primary: const Color(0xFF109E6B),
          secondary: const Color(0xFFE89A4E),
        ),
        useMaterial3: true,
        scaffoldBackgroundColor: Colors.white,
      ),
      home: initialConfig != null
          ? HomeScreen(config: initialConfig!)
          : const WelcomeSetupScreen(),
    );
  }
}

class WelcomeSetupScreen extends StatelessWidget {
  const WelcomeSetupScreen({super.key});

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.white,
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(28.0),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            crossAxisAlignment: CrossAxisAlignment.center,
            children: [
              const Spacer(),
              Container(
                width: 80,
                height: 80,
                decoration: BoxDecoration(
                  color: const Color(0xFFF7F6F2),
                  borderRadius: BorderRadius.circular(24),
                ),
                child: const Icon(Icons.water_drop_rounded, size: 40, color: Color(0xFF109E6B)),
              ),
              const SizedBox(height: 24),
              const Text(
                'HydroPlon Mobilny',
                style: TextStyle(
                  fontSize: 24,
                  fontWeight: FontWeight.w700,
                  color: Color(0xFF222222),
                  letterSpacing: -0.5,
                ),
              ),
              const SizedBox(height: 10),
              const Text(
                'Zarządzaj wodą i sprawdzaj wilgotność gleby na swojej działce rolnej bezpośrednio w telefonie.',
                textAlign: TextAlign.center,
                style: TextStyle(
                  fontSize: 14,
                  color: Color(0xFF8C8980),
                  height: 1.5,
                ),
              ),
              const Spacer(),
              Container(
                padding: const EdgeInsets.all(18),
                decoration: BoxDecoration(
                  color: const Color(0xFFF7F6F2),
                  borderRadius: BorderRadius.circular(20),
                ),
                child: const Column(
                  children: [
                    Row(
                      children: [
                        Icon(Icons.qr_code_2_rounded, color: Color(0xFFE89A4E)),
                        SizedBox(width: 12),
                        Expanded(
                          child: Text(
                            '1. Wybierz pole na stronie HydroPlon w przeglądarce.',
                            style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500, color: Color(0xFF222222)),
                          ),
                        ),
                      ],
                    ),
                    SizedBox(height: 12),
                    Row(
                      children: [
                        Icon(Icons.camera_alt_outlined, color: Color(0xFF109E6B)),
                        SizedBox(width: 12),
                        Expanded(
                          child: Text(
                            '2. Kliknij "Aplikacja mobilna (QR)" i skieruj aparat na kod.',
                            style: TextStyle(fontSize: 12.5, fontWeight: FontWeight.w500, color: Color(0xFF222222)),
                          ),
                        ),
                      ],
                    ),
                  ],
                ),
              ),
              const SizedBox(height: 20),
              SizedBox(
                width: double.infinity,
                height: 52,
                child: ElevatedButton.icon(
                  onPressed: () async {
                    final config = await Navigator.of(context).push<ParcelConfig>(
                      MaterialPageRoute(builder: (_) => const QrScannerScreen()),
                    );
                    if (config != null && context.mounted) {
                      Navigator.of(context).pushReplacement(
                        MaterialPageRoute(builder: (_) => HomeScreen(config: config)),
                      );
                    }
                  },
                  icon: const Icon(Icons.qr_code_scanner_rounded),
                  label: const Text('Zeskanuj kod QR działki'),
                  style: ElevatedButton.styleFrom(
                    backgroundColor: const Color(0xFF109E6B),
                    foregroundColor: Colors.white,
                    shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                    elevation: 0,
                    textStyle: const TextStyle(fontSize: 15, fontWeight: FontWeight.w600),
                  ),
                ),
              ),
              const SizedBox(height: 12),
              TextButton(
                onPressed: () {
                  final demoConfig = ParcelConfig(
                    apiBaseUrl: '', // set by the QR code of the web app (address of the HydroPlon server)
                    parcelId: '040301_2.0010.273/12',
                    cropId: 'ziemniak',
                    cropName: 'Ziemniak',
                    region: 'Zielonka 273/12',
                    areaHa: 0.30,
                  );
                  Navigator.of(context).pushReplacement(
                    MaterialPageRoute(builder: (_) => HomeScreen(config: demoConfig)),
                  );
                },
                child: const Text(
                  'Uruchom wersję demonstracyjną (Zielonka 273/12)',
                  style: TextStyle(color: Color(0xFF8C8980), fontSize: 13),
                ),
              ),
              const SizedBox(height: 12),
            ],
          ),
        ),
      ),
    );
  }
}
