import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/data/providers.dart';
import '../../core/localization/formatters.dart';
import '../../core/localization/strings.dart';
import '../../core/models/models.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';
import '../memories/memories_screens.dart';
import '../reminders/reminders_screens.dart';

class DashboardScreen extends ConsumerWidget {
  const DashboardScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final summary = ref.watch(summaryProvider);
    final t = Theme.of(context).textTheme;
    return RefreshIndicator(
      onRefresh: () async {
        ref.invalidate(hardwareProvider);
        ref.invalidate(summaryProvider);
        await ref.read(summaryProvider.future);
      },
      child: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 28), children: [
        // header
        Row(children: [
          const ClayIcon(icon: Icons.volunteer_activism_rounded, colors: ClayPalette.purple, size: 54),
          const SizedBox(width: 12),
          Expanded(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text(context.tr('hello_caregiver'), style: t.bodyMedium),
              Text(context.tr('caregiver'), style: t.headlineSmall),
            ]),
          ),
          _AlertBell(count: summary.value?.openAlerts ?? 0),
        ]),
        const SizedBox(height: 16),
        const _SystemStatusCard(),
        AsyncSection<Summary>(
          value: summary,
          onRetry: () => ref.invalidate(summaryProvider),
          data: (s) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            const SizedBox(height: 16),
            _StatsGrid(summary: s),
            SectionTitle(context.tr('quick_actions')),
            _QuickActions(),
            SectionTitle(context.tr('upcoming'),
                trailing: TextButton(onPressed: () => context.go('/caregiver/reminders'), child: Text(context.tr('reminders')))),
            if (s.upcoming.isEmpty)
              GlassCard(child: Text(context.tr('no_reminders'), style: t.bodyMedium))
            else
              GlassCard(
                padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 8),
                child: Column(children: [
                  for (final r in s.upcoming)
                    ListTile(
                      contentPadding: const EdgeInsets.symmetric(horizontal: 8),
                      leading: ClayIcon(icon: kindIcon(r.kind), colors: kindColors(r.kind), size: 42),
                      title: Text(r.title, style: t.titleMedium, maxLines: 1, overflow: TextOverflow.ellipsis),
                      subtitle: Text(fmtDayTime(context, r.when ?? r.nextOccurrence ?? r.scheduledTime), style: t.bodyMedium),
                    ),
                ]),
              ),
            SectionTitle(context.tr('recent_activity')),
            if (s.recentActivity.isEmpty)
              GlassCard(child: Text(context.tr('empty'), style: t.bodyMedium))
            else
              GlassCard(
                padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 8),
                child: Column(children: [for (final a in s.recentActivity.take(8)) _ActivityTile(activity: a)]),
              ),
          ]),
        ),
      ]),
    );
  }
}

class _AlertBell extends StatelessWidget {
  const _AlertBell({required this.count});
  final int count;

  @override
  Widget build(BuildContext context) => Badge(
        isLabelVisible: count > 0,
        label: Text('$count'),
        backgroundColor: AppColors.coral,
        child: IconButton.filledTonal(
          tooltip: context.tr('alerts'),
          iconSize: 28,
          onPressed: () => context.push('/caregiver/alerts'),
          icon: const Icon(Icons.notifications_rounded),
        ),
      );
}

/// Real status only: backend reachability, camera reachability, Pico W telemetry age.
class _SystemStatusCard extends ConsumerWidget {
  const _SystemStatusCard();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final hw = ref.watch(hardwareProvider);
    final t = Theme.of(context).textTheme;
    final h = hw.value;
    final ok = hw.hasValue && (h?.backendOk ?? false);
    final pico = h?.devices.where((d) => (d.ageSeconds ?? 1e9) < 120).toList() ?? [];
    return Container(
      decoration: BoxDecoration(
        gradient: AppColors.primaryGradient,
        borderRadius: BorderRadius.circular(AppRadius.card),
        boxShadow: [BoxShadow(color: AppColors.purple.withValues(alpha: 0.35), blurRadius: 22, offset: const Offset(0, 10))],
      ),
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          borderRadius: BorderRadius.circular(AppRadius.card),
          onTap: () => context.push('/caregiver/hardware'),
          child: Padding(
            padding: const EdgeInsets.all(18),
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Row(children: [
                Icon(ok ? Icons.check_circle_rounded : (hw.isLoading ? Icons.sync_rounded : Icons.error_rounded),
                    color: ok ? const Color(0xFF9BF5CF) : Colors.white, size: 30),
                const SizedBox(width: 10),
                Expanded(child: Text(context.tr('system_status'), style: t.titleLarge?.copyWith(color: Colors.white))),
                _LightPill(
                  label: hw.isLoading ? '…' : (ok ? context.tr('connected') : context.tr('disconnected')),
                  on: ok,
                ),
              ]),
              const SizedBox(height: 14),
              Wrap(spacing: 8, runSpacing: 8, children: [
                _LightPill(
                  icon: Icons.videocam_rounded,
                  label: '${context.tr('camera')}: ${h == null ? '…' : !h.cameraConfigured ? context.tr('not_configured') : (h.cameraReachable == true ? context.tr('connected') : context.tr('disconnected'))}',
                  on: h?.cameraReachable == true,
                ),
                _LightPill(
                  icon: Icons.watch_rounded,
                  label: '${context.tr('pico_device')}: ${h == null ? '…' : (pico.isNotEmpty ? context.tr('connected') : context.tr('no_data'))}',
                  on: pico.isNotEmpty,
                ),
                _LightPill(
                  icon: Icons.location_on_rounded,
                  label: '${context.tr('gps')}: ${h == null ? '…' : h.gps == null ? context.tr('no_data') : ((h.gps!['fix_valid'] == 1 || h.gps!['fix_valid'] == true) ? context.tr('gps_fix') : context.tr('gps_nofix'))}',
                  on: h?.gps != null && (h!.gps!['fix_valid'] == 1 || h.gps!['fix_valid'] == true),
                ),
              ]),
            ]),
          ),
        ),
      ),
    );
  }
}

class _LightPill extends StatelessWidget {
  const _LightPill({required this.label, required this.on, this.icon});
  final String label;
  final bool on;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 7),
        decoration: BoxDecoration(color: Colors.white.withValues(alpha: on ? 0.26 : 0.14), borderRadius: BorderRadius.circular(40)),
        child: Row(mainAxisSize: MainAxisSize.min, children: [
          if (icon != null) ...[Icon(icon, size: 16, color: Colors.white), const SizedBox(width: 6)],
          Container(width: 8, height: 8, decoration: BoxDecoration(shape: BoxShape.circle, color: on ? const Color(0xFF9BF5CF) : const Color(0xFFFFC4CC))),
          const SizedBox(width: 6),
          Flexible(child: Text(label, style: const TextStyle(color: Colors.white, fontWeight: FontWeight.w700, fontSize: 13))),
        ]),
      );
}

class _StatsGrid extends StatelessWidget {
  const _StatsGrid({required this.summary});
  final Summary summary;

  @override
  Widget build(BuildContext context) {
    final tiles = [
      (Icons.groups_rounded, ClayPalette.blue, summary.people, context.tr('people'), '/caregiver/people'),
      (Icons.event_rounded, ClayPalette.orange, summary.reminders, context.tr('reminders'), '/caregiver/reminders'),
      (Icons.auto_stories_rounded, ClayPalette.purple, summary.memories, context.tr('memories'), '/caregiver/memories'),
      (Icons.notifications_active_rounded, ClayPalette.red, summary.openAlerts, context.tr('open_alerts'), '/caregiver/alerts'),
    ];
    return LayoutBuilder(builder: (context, box) {
      final cols = box.maxWidth > 600 ? 4 : 2;
      return GridView.count(
        crossAxisCount: cols,
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        mainAxisSpacing: 12,
        crossAxisSpacing: 12,
        childAspectRatio: 1.45,
        children: [
          for (final (icon, colors, n, label, route) in tiles)
            GlassCard(
              padding: const EdgeInsets.all(14),
              onTap: () => route.startsWith('/caregiver/alerts') ? context.push(route) : context.go(route),
              child: Row(children: [
                ClayIcon(icon: icon, colors: colors, size: 48),
                const SizedBox(width: 10),
                Expanded(
                  child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.start, children: [
                    FittedBox(child: Text('$n', style: Theme.of(context).textTheme.headlineMedium?.copyWith(height: 1.1))),
                    Text(label, maxLines: 1, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodyMedium),
                  ]),
                ),
              ]),
            ),
        ],
      );
    });
  }
}

class _QuickActions extends ConsumerWidget {
  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final actions = [
      (Icons.person_add_alt_1_rounded, ClayPalette.blue, context.tr('add_person'), () => context.push('/caregiver/person/new')),
      (Icons.alarm_add_rounded, ClayPalette.orange, context.tr('add_reminder'),
          () => showReminderForm(context, ref, kinds: reminderKindsAr.keys.toList())),
      (Icons.post_add_rounded, ClayPalette.purple, context.tr('add_memory'), () => showMemoryForm(context, ref)),
      (Icons.face_retouching_natural_rounded, ClayPalette.green, context.tr('who_is_this'), () => context.push('/caregiver/recognize')),
    ];
    return SizedBox(
      height: 118,
      child: ListView.separated(
        scrollDirection: Axis.horizontal,
        itemCount: actions.length,
        separatorBuilder: (_, _) => const SizedBox(width: 12),
        itemBuilder: (context, i) {
          final (icon, colors, label, onTap) = actions[i];
          return SizedBox(
            width: 108,
            child: GlassCard(
              padding: const EdgeInsets.all(10),
              onTap: onTap,
              child: Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                ClayIcon(icon: icon, colors: colors, size: 46),
                const SizedBox(height: 8),
                Text(label, textAlign: TextAlign.center, maxLines: 2, overflow: TextOverflow.ellipsis,
                    style: Theme.of(context).textTheme.labelLarge?.copyWith(fontSize: 13, height: 1.2)),
              ]),
            ),
          );
        },
      ),
    );
  }
}

class _ActivityTile extends StatelessWidget {
  const _ActivityTile({required this.activity});
  final Activity activity;

  @override
  Widget build(BuildContext context) {
    final ar = context.isArabic;
    final (icon, colors, label) = switch (activity.kind) {
      'recognition' => (Icons.face_rounded, ClayPalette.green, ar ? 'تم التعرف على: ${activity.title}' : 'Recognized: ${activity.title}'),
      'voice' => (Icons.mic_rounded, ClayPalette.blue, ar ? 'سؤال: «${activity.title}»' : 'Asked: “${activity.title}”'),
      'help' => (Icons.sos_rounded, ClayPalette.red, ar ? 'طلب مساعدة' : 'Help requested'),
      'photos_enrolled' => (Icons.add_a_photo_rounded, ClayPalette.purple, ar ? 'صور جديدة لـ ${activity.title}' : 'New photos for ${activity.title}'),
      'person_added' => (Icons.person_add_rounded, ClayPalette.blue, ar ? 'شخص جديد: ${activity.title}' : 'New person: ${activity.title}'),
      'reminder_added' => (Icons.alarm_add_rounded, ClayPalette.orange, ar ? 'موعد جديد: ${activity.title}' : 'New reminder: ${activity.title}'),
      'reminder_fired' => (Icons.alarm_on_rounded, ClayPalette.orange, ar ? 'تذكير اتقال: ${activity.title}' : 'Reminder spoken: ${activity.title}'),
      'pronunciation' => (Icons.spellcheck_rounded, ClayPalette.blue, ar ? 'نطق جديد: ${activity.title}' : 'Pronunciation: ${activity.title}'),
      'person_deleted' => (Icons.person_remove_rounded, ClayPalette.red, ar ? 'تم حذف: ${activity.title}' : 'Deleted: ${activity.title}'),
      'memory_added' => (Icons.post_add_rounded, ClayPalette.pink, ar ? 'ذكرى جديدة: ${activity.title}' : 'New memory: ${activity.title}'),
      _ => (Icons.history_rounded, ClayPalette.purple, activity.title),
    };
    return ListTile(
      contentPadding: const EdgeInsets.symmetric(horizontal: 8),
      leading: ClayIcon(icon: icon, colors: colors, size: 40),
      title: Text(label, maxLines: 2, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.titleMedium?.copyWith(fontSize: 15)),
      subtitle: Text(fmtAgoFrom(context, activity.at), style: Theme.of(context).textTheme.bodyMedium?.copyWith(fontSize: 13)),
    );
  }
}
