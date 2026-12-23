import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Build-time defaults (optional):
///   flutter run --dart-define=API_BASE_URL=http://192.168.1.3:8100
/// Android emulator reaches the laptop at http://10.0.2.2:8100; a physical phone uses the
/// laptop's Wi-Fi IPv4. Nothing is hard-coded to localhost.
const kDefaultBaseUrl = String.fromEnvironment('API_BASE_URL', defaultValue: '');
const kDefaultToken = String.fromEnvironment('API_TOKEN', defaultValue: '');

enum AppMode { patient, caregiver }

class AppConfig {
  const AppConfig({
    required this.baseUrl,
    required this.token,
    this.mode = AppMode.patient,
    this.languageCode = 'ar',
    this.voiceOutput = 'phone',
  });

  final String baseUrl; // e.g. http://192.168.1.3:8100 (no trailing slash)
  final String token; // backend admin token (.env BRACELET_ADMIN_TOKEN), kept in secure storage
  final AppMode mode;
  final String languageCode; // ar (default) | en
  final String voiceOutput; // phone | speaker (Pico W)

  bool get isConfigured => baseUrl.isNotEmpty && token.isNotEmpty;

  AppConfig copyWith({String? baseUrl, String? token, AppMode? mode, String? languageCode, String? voiceOutput}) =>
      AppConfig(
        baseUrl: baseUrl ?? this.baseUrl,
        token: token ?? this.token,
        mode: mode ?? this.mode,
        languageCode: languageCode ?? this.languageCode,
        voiceOutput: voiceOutput ?? this.voiceOutput,
      );

  static String normalizeBaseUrl(String raw) {
    var url = raw.trim();
    if (url.isEmpty) return url;
    if (!url.startsWith('http://') && !url.startsWith('https://')) url = 'http://$url';
    while (url.endsWith('/')) {
      url = url.substring(0, url.length - 1);
    }
    final uri = Uri.tryParse(url);
    if (uri != null && uri.hasPort == false && uri.scheme == 'http') url = '$url:8100';
    return url;
  }
}

/// Persistence: URL/mode/language in shared preferences, the token in secure storage.
class ConfigStore {
  ConfigStore({FlutterSecureStorage? secure}) : _secure = secure ?? const FlutterSecureStorage();
  final FlutterSecureStorage _secure;

  static const _kUrl = 'base_url', _kMode = 'mode', _kLang = 'lang', _kOut = 'voice_output', _kToken = 'admin_token';

  Future<AppConfig> load() async {
    final prefs = await SharedPreferences.getInstance();
    String token = kDefaultToken;
    try {
      token = await _secure.read(key: _kToken) ?? kDefaultToken;
    } catch (_) {/* secure storage unavailable (e.g. web preview) */}
    return AppConfig(
      baseUrl: prefs.getString(_kUrl) ?? AppConfig.normalizeBaseUrl(kDefaultBaseUrl),
      token: token,
      mode: prefs.getString(_kMode) == 'caregiver' ? AppMode.caregiver : AppMode.patient,
      languageCode: prefs.getString(_kLang) ?? 'ar',
      voiceOutput: switch (prefs.getString(_kOut)) { 'speaker' || 'bracelet' => 'speaker', _ => 'phone' },
    );
  }

  Future<void> save(AppConfig c) async {
    final prefs = await SharedPreferences.getInstance();
    await prefs.setString(_kUrl, c.baseUrl);
    await prefs.setString(_kMode, c.mode.name);
    await prefs.setString(_kLang, c.languageCode);
    await prefs.setString(_kOut, c.voiceOutput);
    try {
      await _secure.write(key: _kToken, value: c.token);
    } catch (_) {/* web preview: token stays in memory only */}
  }
}

final configStoreProvider = Provider<ConfigStore>((ref) => ConfigStore());

class ConfigNotifier extends AsyncNotifier<AppConfig> {
  @override
  Future<AppConfig> build() => ref.read(configStoreProvider).load();

  Future<void> change(AppConfig Function(AppConfig) transform) async {
    final current = state.value ?? await future;
    final next = transform(current);
    state = AsyncData(next);
    await ref.read(configStoreProvider).save(next);
  }
}

final configProvider = AsyncNotifierProvider<ConfigNotifier, AppConfig>(ConfigNotifier.new);
