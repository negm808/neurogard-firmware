import 'dart:async';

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

/// Patient: only caregiver-VERIFIED memories are shown (same rule the voice assistant uses).
class PatientMemoriesScreen extends ConsumerWidget {
  const PatientMemoriesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final data = ref.watch(memoriesProvider(('', true)));
    final t = Theme.of(context).textTheme;
    return Scaffold(
      extendBodyBehindAppBar: true,
      appBar: AppBar(title: Text(context.tr('my_memories'))),
      body: SoftBackground(
        child: SafeArea(
          child: AsyncSection<List<Memory>>(
            value: data,
            onRetry: () => ref.invalidate(memoriesProvider),
            isEmpty: (l) => l.isEmpty,
            empty: EmptyView(message: context.tr('no_memories'), icon: Icons.auto_stories_rounded),
            data: (items) => ListView.separated(
              padding: const EdgeInsets.fromLTRB(20, 8, 20, 28),
              itemCount: items.length,
              separatorBuilder: (_, _) => const SizedBox(height: 14),
              itemBuilder: (context, i) {
                final m = items[i];
                return GlassCard(
                  padding: const EdgeInsets.all(20),
                  child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                    Row(children: [
                      const ClayIcon(icon: Icons.favorite_rounded, colors: ClayPalette.pink, size: 46),
                      const SizedBox(width: 12),
                      Expanded(
                        child: Text(m.title.isNotEmpty ? m.title : (m.personName ?? context.tr('my_memories')),
                            style: t.titleLarge?.copyWith(fontSize: 22)),
                      ),
                    ]),
                    const SizedBox(height: 12),
                    Text(m.content, style: t.bodyLarge?.copyWith(fontSize: 21, height: 1.6, color: AppColors.ink)),
                  ]),
                );
              },
            ),
          ),
        ),
      ),
    );
  }
}

enum _Filter { all, verified, unverified }

/// Caregiver: search, filter, add, edit, verify, delete (with confirmation).
class MemoriesManageScreen extends ConsumerStatefulWidget {
  const MemoriesManageScreen({super.key});

  @override
  ConsumerState<MemoriesManageScreen> createState() => _MemoriesManageScreenState();
}

class _MemoriesManageScreenState extends ConsumerState<MemoriesManageScreen> {
  final _search = TextEditingController();
  Timer? _debounce;
  String _query = '';
  _Filter _filter = _Filter.all;

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final data = ref.watch(memoriesProvider((_query, _filter == _Filter.verified)));
    final t = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: Colors.transparent,
      appBar: AppBar(title: Text(context.tr('memories'))),
      floatingActionButton: FloatingActionButton.extended(
        heroTag: 'add_memory',
        onPressed: () => showMemoryForm(context, ref),
        icon: const Icon(Icons.add_rounded),
        label: Text(context.tr('add_memory')),
      ),
      body: Column(children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
          child: TextField(
            controller: _search,
            decoration: InputDecoration(hintText: context.tr('search_memories'), prefixIcon: const Icon(Icons.search_rounded)),
            onChanged: (v) {
              _debounce?.cancel();
              _debounce = Timer(const Duration(milliseconds: 350), () => setState(() => _query = v));
            },
          ),
        ),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: 16),
          child: Row(children: [
            for (final f in _Filter.values)
              Padding(
                padding: const EdgeInsetsDirectional.only(end: 8),
                child: ChoiceChip(
                  label: Text(switch (f) {
                    _Filter.all => context.tr('all'),
                    _Filter.verified => context.tr('verified'),
                    _Filter.unverified => context.tr('unverified'),
                  }),
                  selected: _filter == f,
                  onSelected: (_) => setState(() => _filter = f),
                ),
              ),
          ]),
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: () => ref.refresh(memoriesProvider((_query, _filter == _Filter.verified)).future),
            child: AsyncSection<List<Memory>>(
              value: data,
              onRetry: () => ref.invalidate(memoriesProvider),
              isEmpty: (l) => l.isEmpty,
              empty: ListView(children: [const SizedBox(height: 40), EmptyView(message: context.tr('no_memories'), icon: Icons.auto_stories_rounded)]),
              data: (all) {
                final items = _filter == _Filter.unverified ? all.where((m) => !m.verified).toList() : all;
                if (items.isEmpty) return EmptyView(message: context.tr('empty'));
                return ListView.separated(
                  padding: const EdgeInsets.fromLTRB(16, 10, 16, 110),
                  itemCount: items.length,
                  separatorBuilder: (_, _) => const SizedBox(height: 12),
                  itemBuilder: (context, i) {
                    final m = items[i];
                    return GlassCard(
                      onTap: () => showMemoryForm(context, ref, memory: m),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Row(children: [
                          Expanded(
                            child: Text(m.title.isNotEmpty ? m.title : (m.personName ?? context.tr('general')),
                                maxLines: 1, overflow: TextOverflow.ellipsis, style: t.titleMedium),
                          ),
                          StatusPill(
                            label: m.verified ? context.tr('verified') : context.tr('unverified'),
                            color: m.verified ? AppColors.mint : AppColors.amber,
                            icon: m.verified ? Icons.verified_rounded : Icons.hourglass_empty_rounded,
                          ),
                        ]),
                        const SizedBox(height: 6),
                        Text(m.content, maxLines: 3, overflow: TextOverflow.ellipsis, style: t.bodyMedium),
                        const SizedBox(height: 8),
                        Row(children: [
                          Icon(Icons.person_rounded, size: 18, color: AppColors.inkSoft.withValues(alpha: 0.8)),
                          const SizedBox(width: 4),
                          Text(m.personName ?? context.tr('general'), style: t.bodyMedium),
                          const Spacer(),
                          Text(fmtAgoFrom(context, m.updatedAt), style: t.bodyMedium?.copyWith(fontSize: 13)),
                        ]),
                      ]),
                    );
                  },
                );
              },
            ),
          ),
        ),
      ]),
    );
  }
}

Future<void> showMemoryForm(BuildContext context, WidgetRef ref, {Memory? memory}) => showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: AppColors.bgTop,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadius.vertical(top: Radius.circular(30))),
      builder: (_) => _MemoryForm(memory: memory),
    );

class _MemoryForm extends ConsumerStatefulWidget {
  const _MemoryForm({this.memory});
  final Memory? memory;

  @override
  ConsumerState<_MemoryForm> createState() => _MemoryFormState();
}

class _MemoryFormState extends ConsumerState<_MemoryForm> {
  late final _title = TextEditingController(text: widget.memory?.title ?? '');
  late final _content = TextEditingController(text: widget.memory?.content ?? '');
  late int? _personId = widget.memory?.personId;
  late bool _verified = widget.memory?.verified ?? false;
  bool _busy = false;

  @override
  void dispose() {
    _title.dispose();
    _content.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_content.text.trim().isEmpty) return;
    setState(() => _busy = true);
    final api = ref.read(apiClientProvider);
    try {
      if (widget.memory == null) {
        await api.addMemory(title: _title.text.trim(), content: _content.text.trim(), personId: _personId, verified: _verified);
      } else {
        await api.updateMemory(widget.memory!.id,
            title: _title.text.trim(), content: _content.text.trim(), personId: _personId, clearPerson: _personId == null, verified: _verified);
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
      await ref.read(apiClientProvider).deleteMemory(widget.memory!.id);
      invalidateAll(ref);
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    final people = ref.watch(peopleProvider).value ?? const <Person>[];
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.of(context).viewInsets.bottom),
      child: SingleChildScrollView(
        padding: const EdgeInsets.fromLTRB(20, 14, 20, 24),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Center(child: Container(width: 46, height: 5, decoration: BoxDecoration(color: AppColors.lavenderDeep, borderRadius: BorderRadius.circular(5)))),
          const SizedBox(height: 14),
          Text(context.tr(widget.memory == null ? 'add_memory' : 'edit_memory'), style: t.headlineSmall, textAlign: TextAlign.center),
          const SizedBox(height: 16),
          DropdownButtonFormField<int?>(
            initialValue: people.any((p) => p.id == _personId) ? _personId : null,
            decoration: InputDecoration(labelText: context.tr('person_optional')),
            items: [
              DropdownMenuItem<int?>(value: null, child: Text(context.tr('general'))),
              for (final p in people) DropdownMenuItem<int?>(value: p.id, child: Text(p.name)),
            ],
            onChanged: (v) => setState(() => _personId = v),
          ),
          const SizedBox(height: 12),
          TextField(controller: _title, decoration: InputDecoration(labelText: context.tr('title'))),
          const SizedBox(height: 12),
          TextField(controller: _content, maxLines: 4, minLines: 3, decoration: InputDecoration(labelText: context.tr('content'), hintText: 'سارة بتزورك كل جمعة')),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: _verified,
            title: Text(context.tr('verified_switch'), style: t.titleMedium),
            onChanged: (v) => setState(() => _verified = v),
          ),
          const SizedBox(height: 8),
          GradientButton(label: context.tr('save'), icon: Icons.check_rounded, busy: _busy, onPressed: _save),
          if (widget.memory != null) ...[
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
