import 'dart:async';
import 'dart:convert';
import 'package:http/http.dart' as http;
import '../models/parcel_config.dart';
import '../models/report_data.dart';

class ApiService {
  final ParcelConfig config;

  ApiService(this.config);

  /// Fetches the analysis of the configured parcel from the HydroPlon server. No offline substitute is
  /// invented: on failure an [ApiException] with a message for the farmer is thrown.
  Future<ReportData> fetchReport() async {
    if (config.apiBaseUrl.isEmpty) {
      throw ApiException('Brak adresu serwera HydroPlon. Zeskanuj kod QR z aplikacji webowej '
          '(przycisk „Aplikacja mobilna (QR)” przy wyniku analizy) – zawiera adres serwera i działkę.');
    }
    final uri = Uri.parse('${config.apiBaseUrl}/api/analyze');
    http.Response response;
    try {
      response = await http
          .post(
            uri,
            headers: {'Content-Type': 'application/json; charset=utf-8'},
            body: jsonEncode({
              'parcel_id': config.parcelId,
              'crop': config.cropId,
              if (config.plantingDate != null) 'planting_date': config.plantingDate,
            }),
          )
          // a first (cold) analysis downloads data from ~15 public services and can take up to ~30 s
          .timeout(const Duration(seconds: 45));
    } on TimeoutException {
      throw ApiException('Serwer ${config.apiBaseUrl} nie odpowiedział w 45 s. Spróbuj ponownie.');
    } catch (_) {
      throw ApiException('Brak połączenia z serwerem ${config.apiBaseUrl}. Sprawdź internet i spróbuj ponownie.');
    }
    if (response.statusCode != 200) {
      String detail = '';
      try {
        detail = (jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>)['detail']?.toString() ?? '';
      } catch (_) {}
      throw ApiException('Serwer zwrócił błąd ${response.statusCode}${detail.isNotEmpty ? ': $detail' : ''}.');
    }
    final decoded = jsonDecode(utf8.decode(response.bodyBytes)) as Map<String, dynamic>;
    return ReportData.fromJson(decoded);
  }

  /// Logs an irrigation as net water that reached the soil (the backend balance works with net mm).
  Future<bool> logWatering(double netMm) async {
    if (config.apiBaseUrl.isEmpty) return false;
    final uri = Uri.parse('${config.apiBaseUrl}/api/observations/${Uri.encodeComponent(config.parcelId)}');
    try {
      final now = DateTime.now().toIso8601String().substring(0, 10);
      final resp = await http.post(
        uri,
        headers: {'Content-Type': 'application/json'},
        body: jsonEncode({
          'observations': [
            {
              'date': now,
              'type': 'irrigation',
              'value': netMm,
              'unit': 'mm'
            }
          ]
        }),
      );
      return resp.statusCode == 200;
    } catch (_) {
      return false;
    }
  }
}

class ApiException implements Exception {
  final String message;
  ApiException(this.message);
  @override
  String toString() => message;
}
