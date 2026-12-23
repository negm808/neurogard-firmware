import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config/app_config.dart';
import '../../core/data/providers.dart';
import '../../core/localization/formatters.dart';
import '../../core/localization/strings.dart';
import '../../core/models/models.dart';
import '../../core/networking/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';
import '../voice_assistant/voice_controller.dart';

class MoreScreen extends ConsumerWidget {
  const MoreScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    Widget item(IconData icon, List<Color> colors, String label, VoidCallback onTap) => Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: GlassCard(
            onTap: onTap,
            padding: const EdgeInsets.all(14),
            child: Row(children: [
              ClayIcon(icon: icon, colors: colors, size: 50),
              const SizedBox(width: 14),
              Expanded(child: Text(label, style: Theme.of(context).textTheme.titleMedium)),
              const Icon(Icons.chevron_right_rounded, color: AppColors.inkSoft),
            ]),
          ),
        );
    return ListView(padding: const EdgeInsets.fromLTRB(16, 16, 16, 28), children: [
      Text(context.tr('more'), style: Theme.of(context).textTheme.headlineSmall),
      const SizedBox(height: 16),
      item(Icons.developer_board_rounded, ClayPalette.teal, context.tr('hardware'), () => context.push('/caregiver/hardware')),
      item(Icons.monitor_heart_rounded, ClayPalette.red, context.isArabic ? 'مراقبة مباشرة' : 'Live monitoring', () => context.push('/caregiver/monitoring')),
      item(Icons.map_rounded, ClayPalette.green, context.isArabic ? 'موقع المريض' : 'Patient location', () => context.push('/caregiver/map')),
      item(Icons.videocam_rounded, ClayPalette.blue, context.isArabic ? 'كاميرا مباشرة' : 'Live camera', () => context.push('/caregiver/camera')),
      item(Icons.notifications_active_rounded, ClayPalette.red, context.tr('alerts'), () => context.push('/caregiver/alerts')),
      item(Icons.record_voice_over_rounded, ClayPalette.blue, context.tr('ask_typed'), () => _askTyped(context, ref)),
      item(Icons.spellcheck_rounded, ClayPalette.orange, context.tr('pronunciation'), () => context.push('/caregiver/pronunciation')),
      item(Icons.settings_rounded, ClayPalette.purple, context.tr('settings'), () => context.push('/caregiver/settings')),
      item(Icons.elderly_rounded, ClayPalette.green, context.tr('switch_to_patient'), () async {
        await ref.read(configProvider.notifier).change((c) => c.copyWith(mode: AppMode.patient));
        if (context.mounted) context.go('/patient');
      }),
    ]);
  }

  /// Caregiver testing of the voice assistant with typed text (same backend pipeline).
  Future<void> _askTyped(BuildContext context, WidgetRef ref) async {
    final ctl = TextEditingController();
    await showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: AppColors.bgTop,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(30))),
      builder: (ctx) => Consumer(builder: (ctx, ref, _) {
        final v = ref.watch(voiceControllerProvider);
        return Padding(
          padding: EdgeInsets.fromLTRB(20, 20, 20, 20 + MediaQuery.of(ctx).viewInsets.bottom),
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            TextField(controller: ctl, autofocus: true, decoration: InputDecoration(hintText: 'مين سارة؟', labelText: ctx.tr('ask_typed'))),
            const SizedBox(height: 12),
            GradientButton(
              label: ctx.tr('send'),
              icon: Icons.send_rounded,
              busy: v.mic.name == 'processing',
              onPressed: () => ref.read(voiceControllerProvider.notifier).ask(ctl.text),
            ),
            if (v.turn != null) ...[
              const SizedBox(height: 14),
              Text('intent: ${v.turn!.intent}', style: Theme.of(ctx).textTheme.bodyMedium, textDirection: TextDirection.ltr),
              Text(v.turn!.replyText, style: Theme.of(ctx).textTheme.titleLarge),
            ],
            if (v.error != null) Text(errorText(ctx, v.error!), style: const TextStyle(color: AppColors.coral)),
          ]),
        );
      }),
    );
    ctl.dispose();
  }
}

class AlertsScreen extends ConsumerWidget {
  const AlertsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final alerts = ref.watch(alertsProvider);
    final t = Theme.of(context).textTheme;
    return Scaffold(
      extendBodyBehindAppBar: true,
      appBar: AppBar(title: Text(context.tr('alerts'))),
      body: SoftBackground(
        child: SafeArea(
          child: RefreshIndicator(
            onRefresh: () => ref.refresh(alertsProvider.future),
            child: AsyncSection<List<Alert>>(
              value: alerts,
              onRetry: () => ref.invalidate(alertsProvider),
              isEmpty: (l) => l.isEmpty,
              empty: ListView(children: [const SizedBox(height: 60), EmptyView(message: context.tr('empty'), icon: Icons.notifications_none_rounded)]),
              data: (items) => ListView.separated(
                padding: const EdgeInsets.fromLTRB(16, 8, 16, 28),
                itemCount: items.length,
                separatorBuilder: (_, _) => const SizedBox(height: 10),
                itemBuilder: (context, i) {
                  final a = items[i];
                  final (icon, colors) = switch (a.category) {
                    'help_request' => (Icons.sos_rounded, ClayPalette.red),
                    'reminder' => (Icons.alarm_on_rounded, ClayPalette.orange),
                    'possible_fall' => (Icons.personal_injury_rounded, ClayPalette.red),
                    'geofence' || 'geofence_exit' => (Icons.wrong_location_rounded, ClayPalette.orange),
                    _ => (Icons.notifications_rounded, ClayPalette.purple),
                  };
                  return GlassCard(
                    padding: const EdgeInsets.all(14),
                    child: Row(children: [
                      ClayIcon(icon: icon, colors: colors, size: 46),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(a.category, style: t.titleMedium, textDirection: TextDirection.ltr),
                          Text(a.message, style: t.bodyMedium),
                          Text(fmtAgoFrom(context, a.at), style: t.bodyMedium?.copyWith(fontSize: 13)),
                        ]),
                      ),
                      if (a.acknowledged)
                        const Icon(Icons.done_all_rounded, color: AppColors.mint)
                      else
                        TextButton(
                          onPressed: () async {
                            try {
                              await ref.read(apiClientProvider).acknowledgeAlert(a.id, 'caregiver app');
                              invalidateAll(ref);
                            } catch (e) {
                              if (context.mounted) showSnack(context, errorText(context, e));
                            }
                          },
                          child: Text(context.tr('acknowledge')),
                        ),
                    ]),
                  );
                },
              ),
            ),
          ),
        ),
      ),
    );
  }
}
