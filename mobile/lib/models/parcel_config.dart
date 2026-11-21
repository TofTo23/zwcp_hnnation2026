import 'dart:convert';

/// Parameters the farmer set in the web app, carried to the phone by its QR code.
/// Nothing is filled in by default: a code without server, parcel or crop is rejected.
class ParcelConfig {
  final String apiBaseUrl;
  final String parcelId;
  final String cropId;
  final String cropName;
  final String region;
  final double? areaHa; // from the QR code of the web app; the report's own area takes precedence
  final String? plantingDate; // sowing date typed by the farmer in the browser (YYYY-MM-DD), optional

  ParcelConfig({
    required this.apiBaseUrl,
    required this.parcelId,
    required this.cropId,
    required this.cropName,
    required this.region,
    this.areaHa,
    this.plantingDate,
  });

  static String _s(dynamic v) => v is String ? v.trim() : '';

  static ParcelConfig? _fromMap(Map<String, dynamic> m) {
    final api = _s(m['api']);
    final parcel = _s(m['parcel']).isNotEmpty ? _s(m['parcel']) : _s(m['parcel_id']);
    final crop = _s(m['crop']);
    if (api.isEmpty || parcel.isEmpty || crop.isEmpty) return null;
    final planting = _s(m['planting_date']);
    final area = m['area_ha'];
    return ParcelConfig(
      apiBaseUrl: api.endsWith('/') ? api.substring(0, api.length - 1) : api,
      parcelId: parcel,
      cropId: crop,
      cropName: _s(m['crop_name']).isNotEmpty ? _s(m['crop_name']) : crop,
      region: _s(m['region']).isNotEmpty ? _s(m['region']) : parcel,
      areaHa: area is num ? area.toDouble() : double.tryParse('${area ?? ''}'),
      plantingDate: RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(planting) ? planting : null,
    );
  }

  /// Used for the config saved on the phone (always written by [toJson]).
  factory ParcelConfig.fromJson(Map<String, dynamic> json) {
    final c = _fromMap(json);
    if (c == null) throw const FormatException('Niekompletna konfiguracja działki');
    return c;
  }

  Map<String, dynamic> toJson() => {
    'api': apiBaseUrl,
    'parcel': parcelId,
    'crop': cropId,
    'crop_name': cropName,
    'region': region,
    'area_ha': areaHa,
    if (plantingDate != null) 'planting_date': plantingDate,
  };

  /// Parses the QR content of the web app (JSON, or hydroplon://config?api=…&parcel=…&crop=…).
  /// Returns null when the server address, parcel or crop is missing.
  static ParcelConfig? tryParse(String raw) {
    try {
      final decoded = jsonDecode(raw);
      if (decoded is Map<String, dynamic>) return _fromMap(decoded);
    } catch (_) {
      final uri = Uri.tryParse(raw.trim());
      if (uri != null && uri.queryParameters.isNotEmpty) return _fromMap(uri.queryParameters);
    }
    return null;
  }
}
