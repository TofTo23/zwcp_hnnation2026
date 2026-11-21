import 'dart:convert';

class ParcelConfig {
  final String apiBaseUrl;
  final String parcelId;
  final String cropId;
  final String cropName;
  final String region;
  final double? areaHa; // from the QR code of the web app; the report's own area takes precedence

  ParcelConfig({
    required this.apiBaseUrl,
    required this.parcelId,
    required this.cropId,
    required this.cropName,
    required this.region,
    this.areaHa,
  });

  factory ParcelConfig.fromJson(Map<String, dynamic> json) {
    return ParcelConfig(
      apiBaseUrl: json['api'] as String? ?? '',
      parcelId: json['parcel'] as String? ?? json['parcel_id'] as String? ?? '',
      cropId: json['crop'] as String? ?? 'ziemniak',
      cropName: json['crop_name'] as String? ?? 'Ziemniak',
      region: json['region'] as String? ?? 'Moje Pole',
      areaHa: (json['area_ha'] as num?)?.toDouble(),
    );
  }

  Map<String, dynamic> toJson() => {
    'api': apiBaseUrl,
    'parcel': parcelId,
    'crop': cropId,
    'crop_name': cropName,
    'region': region,
    'area_ha': areaHa,
  };

  static ParcelConfig? tryParse(String raw) {
    try {
      final decoded = jsonDecode(raw);
      if (decoded is Map<String, dynamic>) {
        return ParcelConfig.fromJson(decoded);
      }
    } catch (_) {
      // try parsing query format: hydroplon://config?parcel=...&crop=...
      final uri = Uri.tryParse(raw);
      if (uri != null && uri.queryParameters.isNotEmpty) {
        return ParcelConfig(
          apiBaseUrl: uri.queryParameters['api'] ?? '',
          parcelId: uri.queryParameters['parcel'] ?? '',
          cropId: uri.queryParameters['crop'] ?? 'ziemniak',
          cropName: uri.queryParameters['crop_name'] ?? 'Ziemniak',
          region: uri.queryParameters['region'] ?? 'Moje Pole',
          areaHa: double.tryParse(uri.queryParameters['area_ha'] ?? ''),
        );
      }
    }
    return null;
  }
}
