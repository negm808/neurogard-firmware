import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/config/app_config.dart';
import '../../core/models/models.dart';
import '../../core/networking/api_client.dart';
import '../../core/widgets/mic_orb.dart';
import '../../services/audio_services.dart';

class VoiceState {
  const VoiceState({this.mic = MicState.idle, this.level = 0, this.turn, this.error});
  final MicState mic;
  final double level;
  final VoiceTurn? turn;
  final Object? error; // ApiException | MicPermissionDenied | RecordingUnsupported

  VoiceState copyWith({MicState? mic, double? level, VoiceTurn? turn, Object? error, bool clearError = false}) => VoiceState(
        mic: mic ?? this.mic,
        level: level ?? this.level,
        turn: turn ?? this.turn,
        error: clearError ? null : (error ?? this.error),
      );
}

/// Phone side of the EXISTING pipeline: record → POST /assistant/voice/turn (HuBERT STT,
/// intents, caregiver data, KemeTone TTS all run on the laptop) → play the returned WAV.
class VoiceController extends Notifier<VoiceState> {
  StreamSubscription<double>? _levels;
  StreamSubscription<bool>? _playing;

  @override
  VoiceState build() {
    ref.onDispose(() {
      _levels?.cancel();
      _playing?.cancel();
    });
    return const VoiceState();
  }

  ApiClient get _api => ref.read(apiClientProvider);
  String get _output => ref.read(configProvider).value?.voiceOutput ?? 'phone';

  Future<void> toggle() async {
    switch (state.mic) {
      case MicState.idle:
        await _start();
      case MicState.recording:
        await _stopAndSend();
      case MicState.speaking:
        await ref.read(playerProvider).stop();
        state = state.copyWith(mic: MicState.idle);
      case MicState.processing:
        break; // wait for the reply
    }
  }

  Future<void> _start() async {
    final rec = ref.read(recorderProvider);
    await ref.read(playerProvider).stop();
    try {
      await rec.start();
    } catch (e) {
      state = state.copyWith(mic: MicState.idle, error: e);
      return;
    }
    state = state.copyWith(mic: MicState.recording, level: 0, clearError: true);
    _levels?.cancel();
    _levels = rec.levels().listen((l) => state = state.copyWith(level: l));
  }

  Future<void> _stopAndSend() async {
    await _levels?.cancel();
    state = state.copyWith(mic: MicState.processing, level: 0);
    try {
      final wav = await ref.read(recorderProvider).stop();
      if (wav == null || wav.length < 2000) {
        state = state.copyWith(mic: MicState.idle);
        return;
      }
      await _handle(await _api.voiceTurn(wav, output: _output));
    } catch (e) {
      state = state.copyWith(mic: MicState.idle, error: e);
    }
  }

  /// Typed question (caregiver testing / users who prefer typing). Same backend pipeline.
  Future<void> ask(String text) async {
    if (text.trim().isEmpty || state.mic == MicState.processing) return;
    state = state.copyWith(mic: MicState.processing, clearError: true);
    try {
      await _handle(await _api.voiceText(text.trim(), output: _output));
    } catch (e) {
      state = state.copyWith(mic: MicState.idle, error: e);
    }
  }

  Future<void> _handle(VoiceTurn turn) async {
    state = state.copyWith(turn: turn, clearError: true);
    if (turn.audioUrl != null && _output == 'phone') {
      await playUrl(turn.audioUrl!);
    } else {
      state = state.copyWith(mic: MicState.idle);
    }
  }

  /// Plays any KemeTone WAV from the backend and tracks the speaking state.
  Future<void> playUrl(String relative) async {
    final player = ref.read(playerProvider);
    state = state.copyWith(mic: MicState.speaking);
    _playing?.cancel();
    var started = false;
    _playing = player.playing.listen((p) {
      if (p) started = true;
      if (started && !p && state.mic == MicState.speaking) state = state.copyWith(mic: MicState.idle);
    });
    try {
      await player.playUrl(_api.absolute(relative), _api.authHeaders);
    } catch (e) {
      state = state.copyWith(mic: MicState.idle, error: e);
    }
  }

  void clearError() => state = state.copyWith(clearError: true);
}

final voiceControllerProvider = NotifierProvider<VoiceController, VoiceState>(VoiceController.new);
