import 'dart:convert';
import 'package:shared_preferences/shared_preferences.dart';
import '../models/parcel_config.dart';

class StorageService {
  static const _keyConfig = 'hydroplon_parcel_config';

  static Future<ParcelConfig?> loadConfig() async {
    final prefs = await SharedPreferences.getInstance();
    final raw = prefs.getString(_keyConfig);
    if (raw == null) return null;
    try {
      final decoded = jsonDecode(raw);
      return ParcelConfig.fromJson(decoded);
    } catch (_) {
      return null;
    }
  }

  static Future<void> saveConfig(ParcelConfig config) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_keyConfig, jsonEncode(config.toJson()));
  }

  static Future<void> clearConfig() async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.remove(_keyConfig);
  }
}
