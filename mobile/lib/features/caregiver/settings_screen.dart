import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config/app_config.dart';
import '../../core/localization/strings.dart';
import '../../core/widgets/surfaces.dart';
import '../onboarding/onboarding_screens.dart';

class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = ref.watch(configProvider).value;
    final t = Theme.of(context).textTheme;
    Future<void> set(AppConfig Function(AppConfig) f) => ref.read(configProvider.notifier).change(f);
    return Scaffold(
      extendBodyBehindAppBar: true,
      appBar: AppBar(title: Text(context.tr('settings'))),
      body: SoftBackground(
        child: SafeArea(
          child: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 28), children: [
            GlassCard(
              onTap: () => Navigator.of(context).push(MaterialPageRoute(builder: (_) => const ConnectScreen(fromSettings: true))),
              child: Row(children: [
                const ClayIcon(icon: Icons.wifi_rounded, colors: ClayPalette.blue, size: 50),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Text(context.tr('connection'), style: t.titleMedium),
                    Text(c?.baseUrl ?? '', style: t.bodyMedium, textDirection: TextDirection.ltr),
                  ]),
                ),
                const Icon(Icons.edit_rounded),
              ]),
            ),
            const SizedBox(height: 14),
            GlassCard(
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Text(context.tr('language'), style: t.titleMedium),
                const SizedBox(height: 8),
                SegmentedButton<String>(
                  segments: const [ButtonSegment(value: 'ar', label: Text('العربية')), ButtonSegment(value: 'en', label: Text('English'))],
                  selected: {c?.languageCode ?? 'ar'},
                  onSelectionChanged: (s) => set((x) => x.copyWith(languageCode: s.first)),
                ),
                const SizedBox(height: 16),
                Text(context.tr('voice_output'), style: t.titleMedium),
                const SizedBox(height: 8),
                SegmentedButton<String>(
                  segments: [
                    ButtonSegment(value: 'phone', icon: const Icon(Icons.smartphone_rounded), label: Text(context.tr('phone'))),
                    ButtonSegment(value: 'speaker', icon: const Icon(Icons.speaker_rounded), label: Text(context.tr('device_speaker'))),
                  ],
                  selected: {c?.voiceOutput ?? 'phone'},
                  onSelectionChanged: (s) => set((x) => x.copyWith(voiceOutput: s.first)),
                ),
              ]),
            ),
            const SizedBox(height: 14),
            OutlinedButton.icon(
              onPressed: () async {
                await set((x) => x.copyWith(mode: AppMode.patient));
                if (context.mounted) context.go('/patient');
              },
              icon: const Icon(Icons.elderly_rounded),
              label: Text(context.tr('switch_to_patient')),
            ),
          ]),
        ),
      ),
    );
  }
}
