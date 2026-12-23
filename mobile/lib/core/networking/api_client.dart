import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../config/app_config.dart';
import '../models/models.dart';
import 'api_exception.dart';

/// Single place that talks to the backend (FastAPI on the laptop, port 8100).
/// Only routes that exist in backend/app/main.py and backend/app/assistant_api.py are used.
class ApiClient {
  ApiClient(this.config, {Dio? dio}) : _dio = dio ?? Dio() {
    _dio.options
      ..baseUrl = config.baseUrl
      ..connectTimeout = const Duration(seconds: 6)
      ..receiveTimeout = const Duration(seconds: 20)
      ..sendTimeout = const Duration(seconds: 30)
      ..headers = authHeaders;
  }

  final AppConfig config;
  final Dio _dio;

  /// Voice/recognition may load AI models on first use (~20–40 s on the laptop).
  static const _slow = Duration(seconds: 120);

  Map<String, String> get authHeaders => {'X-Admin-Token': config.token};

  /// Absolute URL for a relative API path returned by the server (photos, audio).
  String absolute(String path) => path.startsWith('http') ? path : '${config.baseUrl}$path';

  Future<T> _run<T>(Future<Response<dynamic>> Function() call, T Function(dynamic) parse) async {
    try {
      final res = await call();
      return parse(res.data);
    } on DioException catch (e) {
      throw ApiException.fromDio(e);
    }
  }

  Map<String, dynamic> _map(dynamic d) => d is Map ? Map<String, dynamic>.from(d) : <String, dynamic>{};
  List<Map<String, dynamic>> _items(dynamic d, String key) {
    final v = _map(d)[key];
    return v is List ? v.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList() : [];
  }

  // ---- connection ---------------------------------------------------------------
  Future<bool> backendHealth() => _run(() => _dio.get('/health'), (d) => _map(d)['status'] == 'ok');

  /// Confirms URL + token by calling an admin-protected route.
  Future<Map<String, dynamic>> assistantHealth() => _run(() => _dio.get('/api/v1/assistant/health'), _map);

  Future<Summary> summary() => _run(() => _dio.get('/api/v1/assistant/summary'), (d) => Summary.fromJson(_map(d)));

  Future<PatientProfile> profile() => _run(() => _dio.get('/api/v1/profile'), (d) => PatientProfile.fromJson(_map(d)));

  // ---- people -----------------------------------------------------------------
  Future<List<Person>> people() =>
      _run(() => _dio.get('/api/v1/assistant/people'), (d) => _items(d, 'people').map(Person.fromJson).toList());

  Future<Person> addPerson({required String name, String relationship = '', String description = '', String announcement = ''}) =>
      _run(
        () => _dio.post('/api/v1/assistant/people',
            data: {'name': name, 'relationship': relationship, 'description': description, 'announcement': announcement}),
        (d) => Person.fromJson(_map(d)),
      );

  Future<Person> updatePerson(int id, {String? name, String? relationship, String? description, String? announcement}) => _run(
        () => _dio.put('/api/v1/assistant/people/$id', data: {
          'name': ?name,
          'relationship': ?relationship,
          'description': ?description,
          'announcement': ?announcement,
        }),
        (d) => Person.fromJson(_map(d)),
      );

  Future<void> deletePerson(int id) => _run(() => _dio.delete('/api/v1/assistant/people/$id'), (_) {});

  Future<PhotoUploadResult> uploadPhotos(int personId, List<(String, Uint8List)> files,
      {int? faceIndex, bool allowSimilar = false}) {
    final form = FormData();
    for (final (name, bytes) in files) {
      form.files.add(MapEntry('images', MultipartFile.fromBytes(bytes, filename: name)));
    }
    if (faceIndex != null) form.fields.add(MapEntry('face_index', '$faceIndex'));
    form.fields.add(MapEntry('allow_similar', allowSimilar ? 'true' : 'false'));
    return _run(
      () => _dio.post('/api/v1/assistant/people/$personId/photos', data: form, options: Options(receiveTimeout: _slow)),
      (d) => PhotoUploadResult.fromJson(_map(d)),
    );
  }

  // ---- memories ---------------------------------------------------------------
  Future<List<Memory>> memories({String query = '', int? personId, bool verifiedOnly = false}) => _run(
        () => _dio.get('/api/v1/assistant/memories', queryParameters: {
          if (query.trim().isNotEmpty) 'q': query.trim(),
          'person_id': ?personId,
          if (verifiedOnly) 'verified_only': true,
        }),
        (d) => _items(d, 'memories').map(Memory.fromJson).toList(),
      );

  Future<Memory> addMemory({String title = '', required String content, int? personId, bool verified = false}) => _run(
        () => _dio.post('/api/v1/assistant/memories',
            data: {'title': title, 'content': content, 'person_id': personId, 'verified': verified}),
        (d) => Memory.fromJson(_map(d)),
      );

  Future<Memory> updateMemory(int id, {String? title, String? content, int? personId, bool clearPerson = false, bool? verified}) =>
      _run(
        () => _dio.put('/api/v1/assistant/memories/$id', data: {
          'title': ?title,
          'content': ?content,
          'person_id': ?personId,
          'verified': ?verified,
          'clear_person': clearPerson,
        }),
        (d) => Memory.fromJson(_map(d)),
      );

  Future<void> deleteMemory(int id) => _run(() => _dio.delete('/api/v1/assistant/memories/$id'), (_) {});

  // ---- reminders --------------------------------------------------------------
  Future<(List<Reminder>, List<String>)> reminders() => _run(
        () => _dio.get('/api/v1/assistant/reminders'),
        (d) => (
          _items(d, 'reminders').map(Reminder.fromJson).toList(),
          ((_map(d)['kinds'] as List?) ?? const []).map((e) => '$e').toList(),
        ),
      );

  Future<List<Reminder>> remindersToday() =>
      _run(() => _dio.get('/api/v1/assistant/reminders/today'), (d) => _items(d, 'reminders').map(Reminder.fromJson).toList());

  Map<String, dynamic> _reminderBody({
    String? title,
    DateTime? scheduledTime,
    String? recurrence,
    String? kind,
    String? description,
    String? voiceMessage,
    bool? enabled,
  }) =>
      {
        'title': ?title,
        if (scheduledTime != null) 'scheduled_time': scheduledTime.toIso8601String(),
        'recurrence': ?recurrence,
        'kind': ?kind,
        'description': ?description,
        'voice_message': ?voiceMessage,
        'enabled': ?enabled,
      };

  Future<Reminder> addReminder({
    required String title,
    required DateTime scheduledTime,
    String recurrence = 'once',
    String kind = '',
    String description = '',
    String voiceMessage = '',
    bool enabled = true,
  }) =>
      _run(
        () => _dio.post('/api/v1/assistant/reminders',
            data: _reminderBody(
                title: title,
                scheduledTime: scheduledTime,
                recurrence: recurrence,
                kind: kind,
                description: description,
                voiceMessage: voiceMessage,
                enabled: enabled)),
        (d) => Reminder.fromJson(_map(d)),
      );

  Future<Reminder> updateReminder(int id,
          {String? title, DateTime? scheduledTime, String? recurrence, String? kind, String? description, String? voiceMessage, bool? enabled}) =>
      _run(
        () => _dio.put('/api/v1/assistant/reminders/$id',
            data: _reminderBody(
                title: title,
                scheduledTime: scheduledTime,
                recurrence: recurrence,
                kind: kind,
                description: description,
                voiceMessage: voiceMessage,
                enabled: enabled)),
        (d) => Reminder.fromJson(_map(d)),
      );

  Future<void> deleteReminder(int id) => _run(() => _dio.delete('/api/v1/assistant/reminders/$id'), (_) {});

  // ---- voice assistant (HuBERT → intents → KemeTone, all on the laptop) ---------
  Future<VoiceTurn> voiceTurn(Uint8List wav, {String output = 'phone'}) => _run(
        () => _dio.post('/api/v1/assistant/voice/turn',
            data: FormData.fromMap({
              'audio': MultipartFile.fromBytes(wav, filename: 'question.wav', contentType: DioMediaType('audio', 'wav')),
              'output': output,
            }),
            options: Options(receiveTimeout: _slow)),
        (d) => VoiceTurn.fromJson(_map(d)),
      );

  Future<VoiceTurn> voiceText(String text, {String output = 'phone'}) => _run(
        () => _dio.post('/api/v1/assistant/voice/text', data: {'text': text, 'output': output}, options: Options(receiveTimeout: _slow)),
        (d) => VoiceTurn.fromJson(_map(d)),
      );

  // ---- face recognition (InsightFace on the laptop) --------------------------
  Future<Recognition> recognizePhoto(Uint8List image, {bool speak = true}) => _run(
        () => _dio.post('/api/v1/assistant/face/recognize',
            data: FormData.fromMap({'image': MultipartFile.fromBytes(image, filename: 'photo.jpg'), 'speak': speak ? 'true' : 'false'}),
            options: Options(receiveTimeout: _slow)),
        (d) => Recognition.fromJson(_map(d)),
      );

  Future<Recognition> recognizeFromCamera({bool speak = true}) => _run(
        () => _dio.post('/api/v1/assistant/face/recognize-camera',
            data: FormData.fromMap({'speak': speak ? 'true' : 'false'}), options: Options(receiveTimeout: _slow)),
        (d) => Recognition.fromJson(_map(d)),
      );

  // ---- pronunciation (Egyptian tashkeel lexicon used by KemeTone) -------------
  Future<(List<(String, String)>, List<String>)> pronunciation() => _run(
        () => _dio.get('/api/v1/assistant/pronunciation'),
        (d) => (
          _items(d, 'entries').map((e) => ('${e['word']}', '${e['vocalized']}')).toList(),
          ((_map(d)['names_missing_tashkeel'] as List?) ?? const []).map((e) => '$e').toList(),
        ),
      );

  Future<void> addPronunciation(String word, String vocalized) =>
      _run(() => _dio.post('/api/v1/assistant/pronunciation', data: {'word': word, 'vocalized': vocalized}), (_) {});

  Future<void> deletePronunciation(String word) =>
      _run(() => _dio.delete('/api/v1/assistant/pronunciation/${Uri.encodeComponent(word)}'), (_) {});

  /// Returns (text with tashkeel, words still without tashkeel, KemeTone audio url).
  Future<(String, List<String>, String?)> previewPronunciation(String text) => _run(
        () => _dio.post('/api/v1/assistant/pronunciation/preview', data: {'text': text, 'speak': true}, options: Options(receiveTimeout: _slow)),
        (d) => (
          '${_map(d)['tashkeel'] ?? ''}',
          ((_map(d)['missing'] as List?) ?? const []).map((e) => '$e').toList(),
          _map(d)['audio_url']?.toString(),
        ),
      );

  // ---- help, alerts, hardware -------------------------------------------------
  Future<String> requestHelp({String message = ''}) =>
      _run(() => _dio.post('/api/v1/assistant/help', data: {'message': message}), (d) => _map(d)['reply_text']?.toString() ?? '');

  Future<List<Alert>> alerts({int limit = 50}) =>
      _run(() => _dio.get('/api/v1/alerts', queryParameters: {'limit': limit}), (d) => _items(d, 'alerts').map(Alert.fromJson).toList());

  Future<void> acknowledgeAlert(int id, String by) =>
      _run(() => _dio.post('/api/v1/alerts/$id/acknowledge', data: {'acknowledged_by': by}), (_) {});

  Future<HardwareStatus> hardware() =>
      _run(() => _dio.get('/api/v1/assistant/hardware', options: Options(receiveTimeout: const Duration(seconds: 25))),
          (d) => HardwareStatus.fromJson(_map(d)));
}

final apiClientProvider = Provider<ApiClient>((ref) {
  final config = ref.watch(configProvider).value ?? const AppConfig(baseUrl: '', token: '');
  return ApiClient(config);
});
