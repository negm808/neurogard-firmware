import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config/app_config.dart';
import '../../core/data/providers.dart';
import '../../core/localization/strings.dart';
import '../../core/networking/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/mic_orb.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';
import '../../services/audio_services.dart';
import '../voice_assistant/voice_controller.dart';

/// Patient Mode home: one big microphone, four large tiles, nothing else to navigate.
class PatientHomeScreen extends ConsumerWidget {
  const PatientHomeScreen({super.key});

  String _greeting(BuildContext c) => DateTime.now().hour < 12 ? c.tr('good_morning') : c.tr('good_evening');

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final voice = ref.watch(voiceControllerProvider);
    final profile = ref.watch(profileProvider).value;
    final t = Theme.of(context).textTheme;

    ref.listen(voiceControllerProvider.select((v) => v.error), (_, err) {
      if (err == null) return;
      final msg = switch (err) {
        MicPermissionDenied() => context.tr('mic_denied'),
        RecordingUnsupported() => context.tr('mic_web'),
        _ => errorText(context, err),
      };
      showSnack(context, msg);
      ref.read(voiceControllerProvider.notifier).clearError();
    });

    final status = switch (voice.mic) {
      MicState.recording => context.tr('listening'),
      MicState.processing => context.tr('thinking'),
      MicState.speaking => context.tr('speaking'),
      MicState.idle => context.tr('tap_to_talk'),
    };
    final hint = voice.mic == MicState.recording ? context.tr('tap_to_stop') : context.tr('or_say');
    final name = profile?.displayName ?? '';

    return Scaffold(
      body: SoftBackground(
        child: SafeArea(
          child: LayoutBuilder(builder: (context, box) {
            final orb = (box.maxWidth * 0.5).clamp(150.0, 230.0);
            return CustomScrollView(slivers: [
              SliverPadding(
                padding: const EdgeInsets.fromLTRB(20, 12, 20, 24),
                sliver: SliverList.list(children: [
                  // Greeting. Long-press opens caregiver mode (kept out of the patient's way).
                  GestureDetector(
                    onLongPress: () async {
                      HapticFeedback.mediumImpact();
                      await ref.read(configProvider.notifier).change((c) => c.copyWith(mode: AppMode.caregiver));
                      if (context.mounted) context.go('/caregiver');
                    },
                    child: Row(children: [
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(name.isEmpty ? _greeting(context) : '${_greeting(context)} يا $name',
                              style: t.headlineMedium?.copyWith(fontSize: 30)),
                          Text(context.tr('how_help'), style: t.titleMedium?.copyWith(color: AppColors.inkSoft)),
                        ]),
                      ),
                      Icon(DateTime.now().hour < 18 ? Icons.wb_sunny_rounded : Icons.nights_stay_rounded,
                          size: 44, color: AppColors.amber, semanticLabel: context.tr('hold_for_caregiver')),
                    ]),
                  ),
                  const SizedBox(height: 8),
                  Center(
                    child: MicOrb(
                      state: voice.mic,
                      level: voice.level,
                      size: orb,
                      semanticLabel: status,
                      onTap: () {
                        HapticFeedback.selectionClick();
                        ref.read(voiceControllerProvider.notifier).toggle();
                      },
                    ),
                  ),
                  AnimatedSwitcher(
                    duration: const Duration(milliseconds: 250),
                    child: Column(key: ValueKey(voice.mic), children: [
                      Text(status, textAlign: TextAlign.center, style: t.headlineSmall?.copyWith(fontSize: 26)),
                      const SizedBox(height: 2),
                      if (voice.mic == MicState.recording)
                        LevelBars(level: voice.level, color: AppColors.coral)
                      else
                        Text(hint, textAlign: TextAlign.center, style: t.titleMedium?.copyWith(color: AppColors.inkSoft)),
                    ]),
                  ),
                  if (voice.turn != null) ...[
                    const SizedBox(height: 18),
                    _ReplyCard(
                      transcript: voice.turn!.transcript,
                      reply: voice.turn!.replyText,
                      errors: voice.turn!.errors,
                      onReplay: voice.turn!.audioUrl == null
                          ? null
                          : () => ref.read(voiceControllerProvider.notifier).playUrl(voice.turn!.audioUrl!),
                    ),
                  ],
                  const SizedBox(height: 22),
                  _TileGrid(width: box.maxWidth - 40),
                ]),
              ),
            ]);
          }),
        ),
      ),
    );
  }
}

class _ReplyCard extends StatelessWidget {
  const _ReplyCard({required this.transcript, required this.reply, this.errors = const [], this.onReplay});
  final String transcript, reply;
  final List<String> errors;
  final VoidCallback? onReplay;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return GlassCard(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        if (transcript.isNotEmpty) ...[
          Text('${context.tr('you_said')}: «$transcript»', style: t.bodyMedium),
          const SizedBox(height: 8),
        ],
        Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
          const ClayIcon(icon: Icons.chat_bubble_rounded, colors: ClayPalette.purple, size: 44),
          const SizedBox(width: 12),
          Expanded(child: Text(reply, style: t.titleLarge?.copyWith(fontSize: 22, height: 1.5))),
        ]),
        if (errors.isNotEmpty) ...[
          const SizedBox(height: 8),
          Text('${context.isArabic ? 'ملاحظة معالجة الصوت' : 'Voice processing detail'}: ${errors.join(' • ')}',
              style: t.bodyMedium?.copyWith(color: AppColors.coral)),
        ],
        if (onReplay != null)
          Align(
            alignment: AlignmentDirectional.centerEnd,
            child: TextButton.icon(onPressed: onReplay, icon: const Icon(Icons.replay_rounded), label: Text(context.tr('play_again'))),
          ),
      ]),
    );
  }
}

class _TileGrid extends ConsumerWidget {
  const _TileGrid({required this.width});
  final double width;

  Future<void> _help(BuildContext context, WidgetRef ref) async {
    final ok = await confirmDialog(context,
        title: context.tr('help_confirm_title'), body: context.tr('help_confirm_body'), confirm: context.tr('yes_send'), danger: true);
    if (!ok || !context.mounted) return;
    try {
      final reply = await ref.read(apiClientProvider).requestHelp(message: 'Help button pressed in the patient app.');
      if (context.mounted) showSnack(context, reply.isNotEmpty ? reply : context.tr('help_sent'));
    } catch (e) {
      if (context.mounted) showSnack(context, errorText(context, e));
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final cols = width > 560 ? 4 : 2;
    final tiles = [
      _BigTile(icon: Icons.face_retouching_natural_rounded, colors: ClayPalette.blue, label: context.tr('who_is_this'),
          onTap: () => context.push('/patient/recognize')),
      _BigTile(icon: Icons.event_note_rounded, colors: ClayPalette.orange, label: context.tr('today_reminders'),
          onTap: () => context.push('/patient/reminders')),
      _BigTile(icon: Icons.auto_stories_rounded, colors: ClayPalette.purple, label: context.tr('my_memories'),
          onTap: () => context.push('/patient/memories')),
      _BigTile(icon: Icons.sos_rounded, colors: ClayPalette.red, label: context.tr('help'), onTap: () => _help(context, ref)),
    ];
    return GridView.count(
      crossAxisCount: cols,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      mainAxisSpacing: 16,
      crossAxisSpacing: 16,
      childAspectRatio: 1.05,
      children: tiles,
    );
  }
}

class _BigTile extends StatelessWidget {
  const _BigTile({required this.icon, required this.colors, required this.label, required this.onTap});
  final IconData icon;
  final List<Color> colors;
  final String label;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      button: true,
      label: label,
      excludeSemantics: true,
      child: GlassCard(
        onTap: onTap,
        radius: AppRadius.tile,
        padding: const EdgeInsets.all(14),
        child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
          ClayIcon(icon: icon, colors: colors, size: 66),
          const SizedBox(height: 12),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(label, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontSize: 21)),
          ),
        ]),
      ),
    );
  }
}
