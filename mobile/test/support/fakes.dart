// TEST-ONLY doubles. The app itself never uses fake data: every screen calls ApiClient,
// which these tests replace through Riverpod overrides to exercise UI states deterministically.
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart';
import 'package:memory_assistant/app.dart';
import 'package:memory_assistant/main.dart' show noAutoRetry;
import 'package:memory_assistant/core/config/app_config.dart';
import 'package:memory_assistant/core/models/models.dart';
import 'package:memory_assistant/core/networking/api_client.dart';
import 'package:memory_assistant/core/networking/api_exception.dart';

class FakeConfigNotifier extends ConfigNotifier {
  FakeConfigNotifier(this.initial);
  final AppConfig initial;
  @override
  Future<AppConfig> build() async => initial;
  @override
  Future<void> change(AppConfig Function(AppConfig) transform) async => state = AsyncData(transform(state.value ?? initial));
}

class FakeApi extends ApiClient {
  FakeApi({this.fail})
      : super(const AppConfig(baseUrl: 'http://test:8100', token: 't'));

  final ApiException? fail;
  final calls = <String>[];

  Future<T> _r<T>(String name, T value) async {
    calls.add(name);
    if (fail != null) throw fail!;
    return value;
  }

  static final sara = Person.fromJson({
    'id': 1, 'name': 'سارة', 'relationship': 'Daughter', 'relationship_ar': 'بنتك', 'face_count': 4,
  });

  @override
  Future<bool> backendHealth() => _r('health', true);
  @override
  Future<Map<String, dynamic>> assistantHealth() => _r('assistantHealth', {'core': true});
  @override
  Future<PatientProfile> profile() => _r('profile', const PatientProfile(displayName: 'حاج محمد'));
  @override
  Future<Summary> summary() => _r(
        'summary',
        Summary.fromJson({
          'people': 3, 'memories': 5, 'verified_memories': 4, 'reminders': 2, 'open_alerts': 1,
          'upcoming': [
            {'id': 7, 'title': 'دوا الضغط', 'kind': 'Medication', 'scheduled_time': DateTime.now().toIso8601String(),
             'when': DateTime.now().add(const Duration(hours: 1)).toIso8601String(), 'enabled': true}
          ],
          'recent_activity': [
            {'kind': 'recognition', 'title': 'سارة', 'created_at': DateTime.now().toUtc().toIso8601String(), 'details': {}}
          ],
        }),
      );
  @override
  Future<List<Person>> people() => _r('people', [sara]);
  @override
  Future<List<Memory>> memories({String query = '', int? personId, bool verifiedOnly = false}) => _r('memories', [
        Memory.fromJson({'id': 1, 'title': 'الجمعة', 'content': 'سارة بتزورك كل جمعة', 'verified': true, 'person_id': 1, 'person_name': 'سارة'}),
        if (!verifiedOnly) Memory.fromJson({'id': 2, 'content': 'رحلة إسكندرية', 'verified': false}),
      ]);
  @override
  Future<(List<Reminder>, List<String>)> reminders() => _r('reminders', (
        [Reminder.fromJson({'id': 7, 'title': 'دوا الضغط', 'kind': 'Medication', 'recurrence': 'daily', 'enabled': true,
          'scheduled_time': DateTime.now().toIso8601String(), 'next_occurrence': DateTime.now().add(const Duration(hours: 1)).toIso8601String()})],
        ['Medication', 'Appointment'],
      ));
  @override
  Future<List<Reminder>> remindersToday() => _r('today', [
        Reminder.fromJson({'id': 7, 'title': 'دوا الضغط', 'voice_message': 'معاد دوا الضغط', 'kind': 'Medication',
          'scheduled_time': DateTime.now().toIso8601String(), 'when': DateTime.now().toIso8601String(), 'done': false, 'enabled': true}),
      ]);
  @override
  Future<HardwareStatus> hardware() => _r(
        'hardware',
        HardwareStatus.fromJson({
          'backend': {'ok': true},
          'camera': {'configured': true, 'reachable': false, 'error': 'URLError'},
          'pico_devices': [],
          'gps': null,
        }),
      );
  @override
  Future<String> requestHelp({String message = ''}) => _r('help', 'تمام، بعت تنبيه للي بيراعيك على شاشة المتابعة.');
  @override
  Future<Recognition> recognizeFromCamera({bool speak = true}) => _r(
        'recognizeCamera',
        Recognition.fromJson({'faces': [{'status': 'unknown', 'similarity': 0.21}], 'message': 'مش عارف الشخص ده.'}),
      );
  @override
  Future<Recognition> recognizePhoto(Uint8List image, {bool speak = true}) => _r(
        'recognizePhoto',
        Recognition.fromJson({
          'faces': [{'status': 'known', 'similarity': 0.74, 'person': {'id': 1, 'name': 'سارة', 'relationship': 'Daughter', 'relationship_ar': 'بنتك'}}],
          'best': {'status': 'known', 'similarity': 0.74, 'person': {'id': 1, 'name': 'سارة', 'relationship': 'Daughter', 'relationship_ar': 'بنتك'}},
          'message': 'دي سارة، بنتك.',
        }),
      );
  final pron = <(String, String)>[];
  @override
  Future<(List<(String, String)>, List<String>)> pronunciation() => _r('pronunciation', (List.of(pron), pron.isEmpty ? ['سارة'] : <String>[]));
  @override
  Future<void> addPronunciation(String word, String vocalized) async {
    calls.add('addPronunciation');
    pron.add((word, vocalized));
  }
  @override
  Future<(String, List<String>, String?)> previewPronunciation(String text) =>
      _r('preview', ('صَبَاح الْخِير', pron.isEmpty ? ['سارة'] : <String>[], null));
  @override
  Future<List<Alert>> alerts({int limit = 50}) => _r('alerts', [
        Alert.fromJson({'id': 1, 'category': 'help_request', 'message': 'Help button', 'created_at': DateTime.now().toUtc().toIso8601String()}),
      ]);
}

Future<void> pumpApp(
  WidgetTester tester, {
  required ApiClient api,
  AppMode mode = AppMode.patient,
  String lang = 'ar',
  Size size = const Size(390, 844),
  bool configured = true,
}) async {
  await initializeDateFormatting('ar');
  await initializeDateFormatting('en');
  tester.view.physicalSize = size * 3;
  tester.view.devicePixelRatio = 3;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(ProviderScope(
    retry: noAutoRetry,
    overrides: [
      configProvider.overrideWith(() => FakeConfigNotifier(
          AppConfig(baseUrl: configured ? 'http://test:8100' : '', token: configured ? 't' : '', mode: mode, languageCode: lang))),
      apiClientProvider.overrideWithValue(api),
    ],
    child: const MemoryAssistantApp(),
  ));
  // MicOrb animates forever, so never pumpAndSettle: advance time explicitly.
  for (var i = 0; i < 8; i++) {
    await tester.pump(const Duration(milliseconds: 120));
  }
}

Future<void> settle(WidgetTester tester, [int frames = 10]) async {
  for (var i = 0; i < frames; i++) {
    await tester.pump(const Duration(milliseconds: 100));
  }
}
