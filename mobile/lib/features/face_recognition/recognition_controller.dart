import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/models/models.dart';
import '../../core/networking/api_client.dart';
import '../voice_assistant/voice_controller.dart';

/// Requests recognition from the EXISTING InsightFace pipeline on the laptop — either a live
/// frame from the external ESP32-CAM or a photo taken on the phone. No recognition runs on
/// the phone and no result is ever invented: unknown / unclear faces are shown as such.
class RecognitionController extends Notifier<AsyncValue<Recognition?>> {
  @override
  AsyncValue<Recognition?> build() => const AsyncData(null);

  Future<void> fromExternalCamera() => _run(() => ref.read(apiClientProvider).recognizeFromCamera());

  Future<void> fromPhoto(Uint8List bytes) => _run(() => ref.read(apiClientProvider).recognizePhoto(bytes));

  Future<void> _run(Future<Recognition> Function() call) async {
    state = const AsyncLoading();
    state = await AsyncValue.guard(call);
    final audio = state.value?.audioUrl;
    if (audio != null) await ref.read(voiceControllerProvider.notifier).playUrl(audio);
  }

  void reset() => state = const AsyncData(null);
}

final recognitionControllerProvider =
    NotifierProvider.autoDispose<RecognitionController, AsyncValue<Recognition?>>(RecognitionController.new);
