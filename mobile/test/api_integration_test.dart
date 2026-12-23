// API integration test against the REAL backend (no fakes). Skipped unless configured:
//
//   flutter test test/api_integration_test.dart \
//     --dart-define=API_BASE_URL=http://127.0.0.1:8100 --dart-define=API_TOKEN=<BRACELET_ADMIN_TOKEN>
//
// It only creates its own clearly-named test records and deletes them again.
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:memory_assistant/core/config/app_config.dart';
import 'package:memory_assistant/core/networking/api_client.dart';
import 'package:memory_assistant/core/networking/api_exception.dart';

const _url = String.fromEnvironment('API_BASE_URL');
const _token = String.fromEnvironment('API_TOKEN');
const _skip = _url == '' || _token == '' ? 'set --dart-define API_BASE_URL and API_TOKEN' : false;

void main() {
  final api = ApiClient(const AppConfig(baseUrl: _url, token: _token));

  test('backend health and admin auth', () async {
    expect(await api.backendHealth(), isTrue);
    expect((await api.assistantHealth())['core'], isTrue);
    final bad = ApiClient(const AppConfig(baseUrl: _url, token: 'wrong-token'));
    await expectLater(bad.people(), throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.unauthorized)));
  }, skip: _skip);

  test('people, memories, reminders round trip (test records only)', () async {
    final p = await api.addPerson(name: 'اختبار فلاتر', relationship: 'Friend');
    try {
      expect(p.relationshipAr, 'صاحبك');
      final m = await api.addMemory(content: 'ذكرى اختبار من فلاتر', personId: p.id, verified: true);
      expect(m.personName, 'اختبار فلاتر');
      final found = await api.memories(query: 'ذكرى اختبار');
      expect(found.any((x) => x.id == m.id), isTrue);
      await api.deleteMemory(m.id);

      final r = await api.addReminder(
          title: 'موعد اختبار فلاتر', scheduledTime: DateTime.now().add(const Duration(days: 2)), kind: 'Appointment', recurrence: 'once');
      expect(r.kind, 'Appointment');
      final upd = await api.updateReminder(r.id, enabled: false);
      expect(upd.enabled, isFalse);
      await api.deleteReminder(r.id);
    } finally {
      await api.deletePerson(p.id);
    }
  }, skip: _skip);

  test('voice text turn returns a reply and KemeTone audio', () async {
    final turn = await api.voiceText('الساعه كام', output: 'none');
    expect(turn.intent, 'time');
    expect(turn.replyText, contains('الساعة'));
    expect(turn.audioUrl, isNotNull);
  }, skip: _skip, timeout: const Timeout(Duration(minutes: 3)));

  // SYNTHETIC speech (KemeTone) — proves the phone→HuBERT plumbing, not real-world accuracy.
  test('voice audio turn (synthetic WAV) goes through HuBERT', () async {
    final wav = File('test/data/question_synthetic_kemetone.wav');
    if (!wav.existsSync()) {
      markTestSkipped('no test WAV');
      return;
    }
    final turn = await api.voiceTurn(Uint8List.fromList(wav.readAsBytesSync()), output: 'none');
    expect(turn.transcript, isNotEmpty);
  }, skip: _skip, timeout: const Timeout(Duration(minutes: 3)));

  test('face recognition rejects a non-image cleanly', () async {
    await expectLater(api.recognizePhoto(Uint8List.fromList([1, 2, 3]), speak: false),
        throwsA(isA<ApiException>().having((e) => e.kind, 'kind', ApiErrorKind.validation)));
  }, skip: _skip);

  test('hardware status is real data', () async {
    final h = await api.hardware();
    expect(h.backendOk, isTrue);
  }, skip: _skip);
}
