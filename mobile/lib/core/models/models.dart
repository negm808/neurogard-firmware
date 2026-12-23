// Data models mirroring the backend JSON (backend/app/assistant_api.py). Parsing is lenient:
// unknown/missing fields fall back to safe defaults instead of crashing a screen.

String _s(dynamic v) => v?.toString() ?? '';
int? _i(dynamic v) => v is int ? v : int.tryParse(_s(v));
double? _d(dynamic v) => v is num ? v.toDouble() : double.tryParse(_s(v));
bool _b(dynamic v) => v == true || v == 1 || v == 'true';
DateTime? _t(dynamic v) => v == null ? null : DateTime.tryParse(v.toString())?.toLocal();
List<Map<String, dynamic>> _list(dynamic v) =>
    v is List ? v.whereType<Map>().map((e) => Map<String, dynamic>.from(e)).toList() : const [];

class Person {
  const Person({
    required this.id,
    required this.name,
    this.relationship = '',
    this.relationshipAr = '',
    this.description = '',
    this.announcement = '',
    this.faceCount = 0,
    this.photoUrl,
  });

  final int id;
  final String name, relationship, relationshipAr, description, announcement;
  final int faceCount;
  final String? photoUrl; // relative API path, needs the auth header

  factory Person.fromJson(Map<String, dynamic> j) => Person(
        id: _i(j['id']) ?? 0,
        name: _s(j['name']),
        relationship: _s(j['relationship']),
        relationshipAr: _s(j['relationship_ar']),
        description: _s(j['description']),
        announcement: _s(j['announcement']),
        faceCount: _i(j['face_count']) ?? 0,
        photoUrl: j['photo_url']?.toString(),
      );
}

class Memory {
  const Memory({required this.id, required this.content, this.title = '', this.verified = false, this.personId, this.personName, this.updatedAt});

  final int id;
  final String title, content;
  final bool verified;
  final int? personId;
  final String? personName;
  final DateTime? updatedAt;

  factory Memory.fromJson(Map<String, dynamic> j) => Memory(
        id: _i(j['id']) ?? 0,
        title: _s(j['title']),
        content: _s(j['content']),
        verified: _b(j['verified']),
        personId: _i(j['person_id']),
        personName: j['person_name']?.toString(),
        updatedAt: _t(j['updated_at']),
      );
}

class Reminder {
  const Reminder({
    required this.id,
    required this.title,
    required this.scheduledTime,
    this.kind = '',
    this.description = '',
    this.recurrence = 'once',
    this.enabled = true,
    this.voiceMessage = '',
    this.nextOccurrence,
    this.when,
    this.done = false,
  });

  final int id;
  final String title, kind, description, recurrence, voiceMessage;
  final DateTime scheduledTime;
  final bool enabled, done;
  final DateTime? nextOccurrence;
  final DateTime? when; // occurrence shown in "today" lists

  factory Reminder.fromJson(Map<String, dynamic> j) => Reminder(
        id: _i(j['id']) ?? 0,
        title: _s(j['title']),
        kind: _s(j['kind']),
        description: _s(j['description']),
        scheduledTime: _t(j['scheduled_time']) ?? DateTime.now(),
        recurrence: _s(j['recurrence']).isEmpty ? 'once' : _s(j['recurrence']),
        enabled: _b(j['enabled']),
        voiceMessage: _s(j['voice_message']),
        nextOccurrence: _t(j['next_occurrence']),
        when: _t(j['when']),
        done: _b(j['done']),
      );
}

class Activity {
  const Activity({required this.kind, required this.title, this.at, this.details = const {}});
  final String kind, title;
  final DateTime? at;
  final Map<String, dynamic> details;

  factory Activity.fromJson(Map<String, dynamic> j) => Activity(
        kind: _s(j['kind']),
        title: _s(j['title']),
        at: _t(j['created_at']),
        details: j['details'] is Map ? Map<String, dynamic>.from(j['details']) : const {},
      );
}

class Alert {
  const Alert({required this.id, required this.category, required this.message, this.at, this.acknowledged = false});
  final int id;
  final String category, message;
  final DateTime? at;
  final bool acknowledged;

  factory Alert.fromJson(Map<String, dynamic> j) => Alert(
        id: _i(j['id']) ?? 0,
        category: _s(j['category']),
        message: _s(j['message']),
        at: _t(j['created_at']),
        acknowledged: j['acknowledged_at'] != null,
      );
}

class Summary {
  const Summary({
    this.people = 0,
    this.memories = 0,
    this.verifiedMemories = 0,
    this.reminders = 0,
    this.openAlerts = 0,
    this.upcoming = const [],
    this.recentActivity = const [],
    this.recentAlerts = const [],
  });

  final int people, memories, verifiedMemories, reminders, openAlerts;
  final List<Reminder> upcoming;
  final List<Activity> recentActivity;
  final List<Alert> recentAlerts;

  factory Summary.fromJson(Map<String, dynamic> j) => Summary(
        people: _i(j['people']) ?? 0,
        memories: _i(j['memories']) ?? 0,
        verifiedMemories: _i(j['verified_memories']) ?? 0,
        reminders: _i(j['reminders']) ?? 0,
        openAlerts: _i(j['open_alerts']) ?? 0,
        upcoming: _list(j['upcoming']).map((e) => Reminder.fromJson({...e, 'when': e['when']})).toList(),
        recentActivity: _list(j['recent_activity']).map(Activity.fromJson).toList(),
        recentAlerts: _list(j['recent_alerts']).map(Alert.fromJson).toList(),
      );
}

class VoiceTurn {
  const VoiceTurn({this.transcript = '', this.intent = 'unknown', this.replyText = '', this.audioUrl, this.errors = const []});
  final String transcript, intent, replyText;
  final String? audioUrl;
  final List<String> errors;

  factory VoiceTurn.fromJson(Map<String, dynamic> j) => VoiceTurn(
        transcript: _s(j['transcript']),
        intent: _s(j['intent']),
        replyText: _s(j['reply_text']),
        audioUrl: j['audio_url']?.toString(),
        errors: (j['errors'] is List) ? (j['errors'] as List).map((e) => e.toString()).toList() : const [],
      );
}

class RecognizedFace {
  const RecognizedFace({required this.status, this.person, this.similarity, this.qualityIssues = const [], this.bbox = const []});
  final String status; // known | unknown | ambiguous | unclear
  final Person? person;
  final double? similarity;
  final List<String> qualityIssues;
  final List<double> bbox;

  factory RecognizedFace.fromJson(Map<String, dynamic> j) => RecognizedFace(
        status: _s(j['status']),
        person: j['person'] is Map ? Person.fromJson(Map<String, dynamic>.from(j['person'])) : null,
        similarity: _d(j['similarity']),
        qualityIssues: (j['quality_issues'] is List) ? (j['quality_issues'] as List).map((e) => '$e').toList() : const [],
        bbox: (j['bbox'] is List) ? (j['bbox'] as List).map((v) => _d(v) ?? 0).toList() : const [],
      );
}

class Recognition {
  const Recognition({this.faces = const [], this.best, this.message = '', this.audioUrl, this.source = '', this.imageSize = const []});
  final List<RecognizedFace> faces;
  final RecognizedFace? best;
  final String message, source;
  final String? audioUrl;
  final List<double> imageSize;

  factory Recognition.fromJson(Map<String, dynamic> j) => Recognition(
        faces: _list(j['faces']).map(RecognizedFace.fromJson).toList(),
        best: j['best'] is Map ? RecognizedFace.fromJson(Map<String, dynamic>.from(j['best'])) : null,
        message: _s(j['message']),
        audioUrl: j['audio_url']?.toString(),
        source: _s(j['source']),
        imageSize: (j['image_size'] is List) ? (j['image_size'] as List).map((v) => _d(v) ?? 0).toList() : const [],
      );
}

class PhotoUploadResult {
  const PhotoUploadResult({required this.saved, required this.results});
  final int saved;
  final List<Map<String, dynamic>> results; // per file: status, message, similarity …

  factory PhotoUploadResult.fromJson(Map<String, dynamic> j) =>
      PhotoUploadResult(saved: _i(j['saved']) ?? 0, results: _list(j['results']));
}

class DeviceComponent {
  const DeviceComponent({required this.deviceId, required this.component, required this.connected, this.ageSeconds, this.details = const {}});
  final String deviceId, component;
  final bool connected;
  final double? ageSeconds;
  final Map<String, dynamic> details;

  factory DeviceComponent.fromJson(Map<String, dynamic> j) => DeviceComponent(
        deviceId: _s(j['device_id']),
        component: _s(j['component']),
        connected: _b(j['connected']),
        ageSeconds: _d(j['age_seconds']),
        details: j['details'] is Map ? Map<String, dynamic>.from(j['details']) : const {},
      );
}

class HardwareStatus {
  const HardwareStatus({
    this.backendOk = false,
    this.cameraConfigured = false,
    this.cameraReachable,
    this.cameraStatus,
    this.cameraError,
    this.cameraStreamUrl,
    this.devices = const [],
    this.gps,
    this.lastValidGps,
    this.sensors,
    this.assistant = const {},
  });

  final bool backendOk, cameraConfigured;
  final bool? cameraReachable;
  final Map<String, dynamic>? cameraStatus;
  final String? cameraError;
  final String? cameraStreamUrl;
  final List<DeviceComponent> devices;
  final Map<String, dynamic>? gps;
  final Map<String, dynamic>? lastValidGps;
  final Map<String, dynamic>? sensors;
  final Map<String, dynamic> assistant;

  factory HardwareStatus.fromJson(Map<String, dynamic> j) {
    final cam = j['camera'] is Map ? Map<String, dynamic>.from(j['camera']) : <String, dynamic>{};
    return HardwareStatus(
      backendOk: j['backend'] is Map && _b((j['backend'] as Map)['ok']),
      cameraConfigured: _b(cam['configured']),
      cameraReachable: cam.containsKey('reachable') ? _b(cam['reachable']) : null,
      cameraStatus: cam['status'] is Map ? Map<String, dynamic>.from(cam['status']) : null,
      cameraError: cam['error']?.toString(),
      cameraStreamUrl: cam['stream_url']?.toString(),
      devices: _list(j['pico_devices']).map(DeviceComponent.fromJson).toList(),
      gps: j['gps'] is Map ? Map<String, dynamic>.from(j['gps']) : null,
      lastValidGps: j['last_valid_gps'] is Map ? Map<String, dynamic>.from(j['last_valid_gps']) : null,
      sensors: j['sensors'] is Map ? Map<String, dynamic>.from(j['sensors']) : null,
      assistant: j['assistant'] is Map ? Map<String, dynamic>.from(j['assistant']) : const {},
    );
  }
}

class PatientProfile {
  const PatientProfile({this.displayName = '', this.caregiverName = '', this.caregiverPhone = ''});
  final String displayName, caregiverName, caregiverPhone;
  factory PatientProfile.fromJson(Map<String, dynamic> j) => PatientProfile(
        displayName: _s(j['display_name']),
        caregiverName: _s(j['caregiver_name']),
        caregiverPhone: _s(j['caregiver_phone']),
      );
}
