import 'dart:async';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:just_audio/just_audio.dart';
import 'package:path_provider/path_provider.dart';
import 'package:record/record.dart';

class MicPermissionDenied implements Exception {}

class RecordingUnsupported implements Exception {}

/// Records the question as 16 kHz mono WAV — exactly what the laptop's HuBERT STT expects
/// (the backend still resamples/validates; nothing is transcribed on the phone).
class RecorderService {
  RecorderService() : _rec = AudioRecorder();
  final AudioRecorder _rec;
  String? _path;

  Stream<double> levels() => _rec
      .onAmplitudeChanged(const Duration(milliseconds: 120))
      .map((a) => ((a.current + 50) / 50).clamp(0.0, 1.0).toDouble());

  Future<void> start() async {
    if (kIsWeb) throw RecordingUnsupported();
    if (!await _rec.hasPermission()) throw MicPermissionDenied();
    final dir = await getTemporaryDirectory();
    _path = '${dir.path}/question_${DateTime.now().millisecondsSinceEpoch}.wav';
    await _rec.start(const RecordConfig(encoder: AudioEncoder.wav, sampleRate: 16000, numChannels: 1), path: _path!);
  }

  Future<Uint8List?> stop() async {
    final path = await _rec.stop() ?? _path;
    if (path == null) return null;
    final f = File(path);
    if (!await f.exists()) return null;
    final bytes = await f.readAsBytes();
    unawaited(f.delete().catchError((_) => f));
    return bytes;
  }

  Future<void> cancel() async {
    if (await _rec.isRecording()) await _rec.cancel();
  }

  Future<void> dispose() => _rec.dispose();
}

/// Plays KemeTone WAVs streamed from the laptop (needs the auth header).
class PlayerService {
  PlayerService() : _player = AudioPlayer();
  final AudioPlayer _player;

  Stream<bool> get playing => _player.playerStateStream
      .map((s) => s.playing && s.processingState != ProcessingState.completed)
      .distinct();

  Future<void> playUrl(String url, Map<String, String> headers) async {
    await _player.stop();
    await _player.setAudioSource(AudioSource.uri(Uri.parse(url), headers: kIsWeb ? null : headers));
    await _player.play();
  }

  Future<void> stop() => _player.stop();
  Future<void> dispose() => _player.dispose();
}

final recorderProvider = Provider<RecorderService>((ref) {
  final r = RecorderService();
  ref.onDispose(r.dispose);
  return r;
});

final playerProvider = Provider<PlayerService>((ref) {
  final p = PlayerService();
  ref.onDispose(p.dispose);
  return p;
});
