import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/localization/strings.dart';
import '../../core/models/models.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/person_avatar.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';
import '../voice_assistant/voice_controller.dart';
import 'recognition_controller.dart';

class RecognitionScreen extends ConsumerWidget {
  const RecognitionScreen({super.key});

  Future<void> _photo(WidgetRef ref, ImageSource source) async {
    final file = await ImagePicker().pickImage(source: source, maxWidth: 1600, imageQuality: 88);
    if (file == null) return;
    await ref.read(recognitionControllerProvider.notifier).fromPhoto(await file.readAsBytes());
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(recognitionControllerProvider);
    final t = Theme.of(context).textTheme;
    return Scaffold(
      extendBodyBehindAppBar: true,
      appBar: AppBar(title: Text(context.tr('recognize_title'))),
      body: SoftBackground(
        child: SafeArea(
          child: ListView(padding: const EdgeInsets.fromLTRB(20, 8, 20, 28), children: [
            AnimatedSwitcher(
              duration: const Duration(milliseconds: 350),
              child: state.when(
                loading: () => _Searching(key: const ValueKey('loading'), label: context.tr('recognizing')),
                error: (e, _) => ErrorView(
                  key: const ValueKey('error'),
                  error: e,
                  onRetry: () => ref.read(recognitionControllerProvider.notifier).reset(),
                ),
                data: (r) => r == null
                    ? Padding(
                        key: const ValueKey('intro'),
                        padding: const EdgeInsets.symmetric(vertical: 18),
                        child: Column(children: [
                          const ClayIcon(icon: Icons.face_retouching_natural_rounded, colors: ClayPalette.blue, size: 110),
                          const SizedBox(height: 16),
                          Text(context.tr('who_is_this'), style: t.headlineMedium),
                        ]),
                      )
                    : _ResultCard(key: ValueKey(r.hashCode), result: r),
              ),
            ),
            const SizedBox(height: 20),
            if (!state.isLoading) ...[
              GradientButton(
                label: context.tr('use_external_cam'),
                icon: Icons.videocam_rounded,
                onPressed: () => ref.read(recognitionControllerProvider.notifier).fromExternalCamera(),
              ),
              const SizedBox(height: 12),
              Row(children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => _photo(ref, ImageSource.camera),
                    icon: const Icon(Icons.photo_camera_rounded),
                    label: FittedBox(child: Text(context.tr('use_phone_cam'))),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: () => _photo(ref, ImageSource.gallery),
                    icon: const Icon(Icons.photo_library_rounded),
                    label: FittedBox(child: Text(context.tr('from_gallery'))),
                  ),
                ),
              ]),
            ],
          ]),
        ),
      ),
    );
  }
}

class _Searching extends StatelessWidget {
  const _Searching({super.key, required this.label});
  final String label;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 30),
        child: Column(children: [
          TweenAnimationBuilder<double>(
            tween: Tween(begin: 0.9, end: 1.05),
            duration: const Duration(milliseconds: 900),
            curve: Curves.easeInOut,
            builder: (_, v, child) => Transform.scale(scale: v, child: child),
            child: const ClayIcon(icon: Icons.center_focus_strong_rounded, colors: ClayPalette.purple, size: 110),
          ),
          const SizedBox(height: 18),
          const SizedBox(width: 160, child: LinearProgressIndicator(minHeight: 6, borderRadius: BorderRadius.all(Radius.circular(8)))),
          const SizedBox(height: 14),
          Text(label, style: Theme.of(context).textTheme.headlineSmall),
        ]),
      );
}

/// Warm, reassuring result: big photo, name, relationship, and the spoken sentence.
class _ResultCard extends ConsumerWidget {
  const _ResultCard({super.key, required this.result});
  final Recognition result;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = Theme.of(context).textTheme;
    final person = result.best?.person;
    final unclear = result.faces.isNotEmpty && result.faces.every((f) => f.status == 'unclear');
    final title = person?.name ?? (result.faces.isEmpty ? context.tr('no_face') : unclear ? context.tr('face_unclear') : context.tr('unknown_person'));
    final rel = person == null ? '' : (person.relationshipAr.isNotEmpty ? person.relationshipAr : relationshipsAr[person.relationship] ?? person.relationship);

    return GlassCard(
      padding: const EdgeInsets.fromLTRB(20, 26, 20, 18),
      tint: person != null ? AppColors.mint : AppColors.amber,
      child: Column(children: [
        if (person != null)
          Container(
            padding: const EdgeInsets.all(6),
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              gradient: const LinearGradient(colors: [Color(0xFFB8F0D8), Color(0xFFC9B8FF)]),
              boxShadow: AppColors.softShadow(AppColors.mint, 1.2),
            ),
            child: PersonAvatar(person: person, size: 150, ring: false),
          )
        else
          ClayIcon(
            icon: result.faces.isEmpty ? Icons.no_photography_rounded : (unclear ? Icons.blur_on_rounded : Icons.help_outline_rounded),
            colors: ClayPalette.orange,
            size: 110,
          ),
        const SizedBox(height: 16),
        Text(title, textAlign: TextAlign.center, style: t.displaySmall?.copyWith(fontSize: 34)),
        if (rel.isNotEmpty) ...[
          const SizedBox(height: 6),
          StatusPill(label: rel, color: AppColors.purple, icon: Icons.favorite_rounded),
        ],
        const SizedBox(height: 14),
        Text(result.message, textAlign: TextAlign.center, style: t.titleLarge?.copyWith(fontSize: 21, height: 1.55)),
        if (result.audioUrl != null)
          TextButton.icon(
            onPressed: () => ref.read(voiceControllerProvider.notifier).playUrl(result.audioUrl!),
            icon: const Icon(Icons.volume_up_rounded),
            label: Text(context.tr('play_again')),
          ),
        if (result.faces.length > 1)
          Text('${result.faces.length} 👤', style: t.bodyMedium),
      ]),
    );
  }
}
