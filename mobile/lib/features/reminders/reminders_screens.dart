import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/data/providers.dart';
import '../../core/localization/formatters.dart';
import '../../core/localization/strings.dart';
import '../../core/models/models.dart';
import '../../core/networking/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';

IconData kindIcon(String kind) => switch (kind) {
      'Medication' => Icons.medication_rounded,
      'Appointment' => Icons.medical_services_rounded,
      'Meal' => Icons.restaurant_rounded,
      'Water' => Icons.water_drop_rounded,
      'Daily activity' => Icons.directions_walk_rounded,
      'Family visit' => Icons.family_restroom_rounded,
      _ => Icons.notifications_active_rounded,
    };

List<Color> kindColors(String kind) => switch (kind) {
      'Medication' => ClayPalette.pink,
      'Appointment' => ClayPalette.blue,
      'Meal' => ClayPalette.orange,
      'Water' => ClayPalette.teal,
      'Daily activity' => ClayPalette.green,
      'Family visit' => ClayPalette.purple,
      _ => ClayPalette.purple,
    };

String kindLabel(BuildContext c, String kind) => c.isArabic ? (reminderKindsAr[kind] ?? kind) : kind;
String recurrenceLabel(BuildContext c, String r) => c.tr(r);

/// Patient: today's reminders, big and simple.
class PatientRemindersScreen extends ConsumerWidget {
  const PatientRemindersScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final today = ref.watch(todayRemindersProvider);
    final t = Theme.of(context).textTheme;
    return Scaffold(
      extendBodyBehindAppBar: true,
      appBar: AppBar(title: Text(context.tr('today_reminders'))),
      body: SoftBackground(
        child: SafeArea(
          child: RefreshIndicator(
            onRefresh: () => ref.refresh(todayRemindersProvider.future),
            child: AsyncSection<List<Reminder>>(
              value: today,
              onRetry: () => ref.invalidate(todayRemindersProvider),
              isEmpty: (l) => l.isEmpty,
              empty: ListView(children: [
                const SizedBox(height: 80),
                EmptyView(message: context.tr('nothing_today'), icon: Icons.event_available_rounded),
              ]),
              data: (items) => ListView.separated(
                padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
                itemCount: items.length,
                separatorBuilder: (_, _) => const SizedBox(height: 14),
                itemBuilder: (context, i) {
                  final r = items[i];
                  final when = r.when ?? r.nextOccurrence ?? r.scheduledTime;
                  return GlassCard(
                    padding: const EdgeInsets.all(16),
                    child: Row(children: [
                      ClayIcon(icon: kindIcon(r.kind), colors: kindColors(r.kind), size: 64),
                      const SizedBox(width: 16),
                      Expanded(
                        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                          Text(fmtTime(context, when), style: t.headlineSmall?.copyWith(color: AppColors.purpleDeep, fontSize: 26)),
                          Text(r.voiceMessage.isNotEmpty ? r.voiceMessage : r.title, style: t.titleLarge?.copyWith(fontSize: 21)),
                        ]),
                      ),
                      Icon(r.done ? Icons.check_circle_rounded : Icons.schedule_rounded,
                          size: 34, color: r.done ? AppColors.mint : AppColors.inkSoft,
                          semanticLabel: r.done ? context.tr('done') : context.tr('coming')),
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

/// Caregiver: all reminders, create / edit / enable / delete (existing reminder logic).
class RemindersManageScreen extends ConsumerWidget {
  const RemindersManageScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final data = ref.watch(remindersProvider);
    final t = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: Colors.transparent,
      appBar: AppBar(title: Text(context.tr('reminders'))),
      floatingActionButton: FloatingActionButton.extended(
        heroTag: 'add_reminder',
        onPressed: () => showReminderForm(context, ref, kinds: data.value?.$2 ?? reminderKindsAr.keys.toList()),
        icon: const Icon(Icons.add_rounded),
        label: Text(context.tr('add_reminder')),
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(remindersProvider.future),
        child: AsyncSection<(List<Reminder>, List<String>)>(
          value: data,
          onRetry: () => ref.invalidate(remindersProvider),
          isEmpty: (d) => d.$1.isEmpty,
          empty: ListView(children: [const SizedBox(height: 60), EmptyView(message: context.tr('no_reminders'), icon: Icons.alarm_add_rounded)]),
          data: (d) {
            final items = [...d.$1]..sort((a, b) => (a.nextOccurrence ?? DateTime(9999)).compareTo(b.nextOccurrence ?? DateTime(9999)));
            return ListView.separated(
              padding: const EdgeInsets.fromLTRB(16, 4, 16, 110),
              itemCount: items.length,
              separatorBuilder: (_, _) => const SizedBox(height: 12),
              itemBuilder: (context, i) {
                final r = items[i];
                return GlassCard(
                  padding: const EdgeInsets.fromLTRB(14, 12, 8, 12),
                  onTap: () => showReminderForm(context, ref, reminder: r, kinds: d.$2),
                  child: Row(children: [
                    ClayIcon(icon: kindIcon(r.kind), colors: kindColors(r.kind), size: 50),
                    const SizedBox(width: 14),
                    Expanded(
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(r.title, style: t.titleMedium, maxLines: 1, overflow: TextOverflow.ellipsis),
                        Text(
                          r.nextOccurrence != null
                              ? '${context.tr('next')}: ${fmtDayTime(context, r.nextOccurrence!)}'
                              : fmtDayTime(context, r.scheduledTime),
                          style: t.bodyMedium,
                        ),
                        const SizedBox(height: 4),
                        Wrap(spacing: 6, runSpacing: 4, children: [
                          if (r.kind.isNotEmpty) StatusPill(label: kindLabel(context, r.kind), color: kindColors(r.kind).last),
                          StatusPill(label: recurrenceLabel(context, r.recurrence), color: AppColors.sky, icon: Icons.repeat_rounded),
                        ]),
                      ]),
                    ),
                    Switch(
                      value: r.enabled,
                      onChanged: (v) async {
                        try {
                          await ref.read(apiClientProvider).updateReminder(r.id, enabled: v);
                          invalidateAll(ref);
                        } catch (e) {
                          if (context.mounted) showSnack(context, errorText(context, e));
                        }
                      },
                    ),
                  ]),
                );
              },
            );
          },
        ),
      ),
    );
  }
}

Future<void> showReminderForm(BuildContext context, WidgetRef ref, {Reminder? reminder, required List<String> kinds}) {
  return showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    useSafeArea: true,
    backgroundColor: AppColors.bgTop,
    shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(30))),
    builder: (_) => _ReminderForm(reminder: reminder, kinds: kinds.isEmpty ? reminderKindsAr.keys.toList() : kinds),
  );
}

class _ReminderForm extends ConsumerStatefulWidget {
  const _ReminderForm({this.reminder, required this.kinds});
  final Reminder? reminder;
  final List<String> kinds;

  @override
  ConsumerState<_ReminderForm> createState() => _ReminderFormState();
}

class _ReminderFormState extends ConsumerState<_ReminderForm> {
  late final _title = TextEditingController(text: widget.reminder?.title ?? '');
  late final _desc = TextEditingController(text: widget.reminder?.description ?? '');
  late final _voice = TextEditingController(text: widget.reminder?.voiceMessage ?? '');
  late String _kind = widget.reminder?.kind.isNotEmpty == true ? widget.reminder!.kind : widget.kinds.first;
  late String _repeat = widget.reminder?.recurrence ?? 'once';
  late bool _enabled = widget.reminder?.enabled ?? true;
  late DateTime _when = widget.reminder?.scheduledTime ?? DateTime.now().add(const Duration(hours: 1)).copyWith(minute: 0, second: 0);
  bool _busy = false;

  @override
  void dispose() {
    _title.dispose();
    _desc.dispose();
    _voice.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_title.text.trim().isEmpty) return;
    setState(() => _busy = true);
    final api = ref.read(apiClientProvider);
    try {
      if (widget.reminder == null) {
        await api.addReminder(
            title: _title.text.trim(), scheduledTime: _when, recurrence: _repeat, kind: _kind,
            description: _desc.text.trim(), voiceMessage: _voice.text.trim(), enabled: _enabled);
      } else {
        await api.updateReminder(widget.reminder!.id,
            title: _title.text.trim(), scheduledTime: _when, recurrence: _repeat, kind: _kind,
            description: _desc.text.trim(), voiceMessage: _voice.text.trim(), enabled: _enabled);
      }
      invalidateAll(ref);
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _delete() async {
    final ok = await confirmDialog(context, title: context.tr('delete'), body: context.tr('delete_confirm'), confirm: context.tr('delete'), danger: true);
    if (!ok || !mounted) return;
    try {
      await ref.read(apiClientProvider).deleteReminder(widget.reminder!.id);
      invalidateAll(ref);
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 14, 20, 24),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Center(child: Container(width: 46, height: 5, decoration: BoxDecoration(color: AppColors.lavenderDeep, borderRadius: BorderRadius.circular(5)))),
          const SizedBox(height: 14),
          Text(context.tr(widget.reminder == null ? 'add_reminder' : 'edit_reminder'), style: t.headlineSmall, textAlign: TextAlign.center),
          const SizedBox(height: 16),
          TextField(controller: _title, decoration: InputDecoration(labelText: context.tr('reminder_title'))),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            initialValue: widget.kinds.contains(_kind) ? _kind : widget.kinds.first,
            decoration: InputDecoration(labelText: context.tr('kind')),
            items: [for (final k in widget.kinds) DropdownMenuItem(value: k, child: Text(kindLabel(context, k)))],
            onChanged: (v) => setState(() => _kind = v ?? _kind),
          ),
          const SizedBox(height: 12),
          Row(children: [
            Expanded(
              child: OutlinedButton.icon(
                icon: const Icon(Icons.calendar_month_rounded),
                label: FittedBox(child: Text(fmtDate(context, _when))),
                onPressed: () async {
                  final d = await showDatePicker(
                      context: context, initialDate: _when, firstDate: DateTime.now().subtract(const Duration(days: 365)), lastDate: DateTime(2100));
                  if (d != null) setState(() => _when = DateTime(d.year, d.month, d.day, _when.hour, _when.minute));
                },
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: OutlinedButton.icon(
                icon: const Icon(Icons.schedule_rounded),
                label: FittedBox(child: Text(fmtTime(context, _when))),
                onPressed: () async {
                  final tm = await showTimePicker(context: context, initialTime: TimeOfDay.fromDateTime(_when));
                  if (tm != null) setState(() => _when = DateTime(_when.year, _when.month, _when.day, tm.hour, tm.minute));
                },
              ),
            ),
          ]),
          const SizedBox(height: 12),
          SegmentedButton<String>(
            segments: [for (final r in ['once', 'daily', 'weekly']) ButtonSegment(value: r, label: Text(context.tr(r)))],
            selected: {_repeat},
            onSelectionChanged: (s) => setState(() => _repeat = s.first),
          ),
          const SizedBox(height: 12),
          TextField(controller: _voice, decoration: InputDecoration(labelText: context.tr('voice_message'), hintText: 'يا حاج، معاد الدوا')),
          const SizedBox(height: 12),
          TextField(controller: _desc, maxLines: 2, decoration: InputDecoration(labelText: context.tr('description'))),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: _enabled,
            title: Text(context.tr('enabled'), style: t.titleMedium),
            onChanged: (v) => setState(() => _enabled = v),
          ),
          const SizedBox(height: 8),
          GradientButton(label: context.tr('save'), icon: Icons.check_rounded, busy: _busy, onPressed: _save),
          if (widget.reminder != null) ...[
            const SizedBox(height: 10),
            TextButton.icon(
              onPressed: _delete,
              style: TextButton.styleFrom(foregroundColor: AppColors.coral),
              icon: const Icon(Icons.delete_outline_rounded),
              label: Text(context.tr('delete')),
            ),
          ],
        ]),
      ),
    );
  }
}
