import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/data/providers.dart';
import '../../core/localization/strings.dart';
import '../../core/models/models.dart';
import '../../core/networking/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/person_avatar.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';

String relLabel(BuildContext c, Person p) => c.isArabic
    ? (p.relationshipAr.isNotEmpty ? p.relationshipAr : (relationshipsAr[p.relationship] ?? p.relationship))
    : p.relationship;

class PeopleScreen extends ConsumerWidget {
  const PeopleScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final people = ref.watch(peopleProvider);
    final t = Theme.of(context).textTheme;
    return Scaffold(
      backgroundColor: Colors.transparent,
      appBar: AppBar(title: Text(context.tr('people'))),
      floatingActionButton: FloatingActionButton.extended(
        heroTag: 'add_person',
        onPressed: () => context.push('/caregiver/person/new'),
        icon: const Icon(Icons.person_add_alt_1_rounded),
        label: Text(context.tr('add_person')),
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(peopleProvider.future),
        child: AsyncSection<List<Person>>(
          value: people,
          onRetry: () => ref.invalidate(peopleProvider),
          isEmpty: (l) => l.isEmpty,
          empty: ListView(children: [const SizedBox(height: 60), EmptyView(message: context.tr('no_people'), icon: Icons.groups_rounded)]),
          data: (items) => ListView.separated(
            padding: const EdgeInsets.fromLTRB(16, 4, 16, 110),
            itemCount: items.length + 1,
            separatorBuilder: (_, _) => const SizedBox(height: 12),
            itemBuilder: (context, i) {
              if (i == 0) {
                return GlassCard(
                  child: Row(children: [
                    const ClayIcon(icon: Icons.family_restroom_rounded, colors: ClayPalette.purple, size: 60),
                    const SizedBox(width: 14),
                    Expanded(child: Text(context.tr('photos_hint'), style: t.bodyMedium)),
                  ]),
                );
              }
              final p = items[i - 1];
              return GlassCard(
                padding: const EdgeInsets.all(14),
                onTap: () => context.push('/caregiver/person/${p.id}'),
                child: Row(children: [
                  PersonAvatar(person: p, size: 62),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(p.name, style: t.titleLarge),
                      Text(relLabel(context, p), style: t.bodyMedium?.copyWith(color: AppColors.purple, fontWeight: FontWeight.w700)),
                    ]),
                  ),
                  StatusPill(
                    label: '${p.faceCount}',
                    color: p.faceCount == 0 ? AppColors.coral : AppColors.mint,
                    icon: Icons.face_rounded,
                  ),
                  const SizedBox(width: 4),
                  const Icon(Icons.chevron_right_rounded, color: AppColors.inkSoft),
                ]),
              );
            },
          ),
        ),
      ),
    );
  }
}

/// Add or edit a person, and upload face photos (InsightFace enrollment on the laptop).
class PersonFormScreen extends ConsumerStatefulWidget {
  const PersonFormScreen({super.key, this.personId});
  final int? personId;

  @override
  ConsumerState<PersonFormScreen> createState() => _PersonFormScreenState();
}

class _PersonFormScreenState extends ConsumerState<PersonFormScreen> {
  final _name = TextEditingController();
  final _desc = TextEditingController();
  final _ann = TextEditingController();
  String _rel = 'Son';
  Person? _person;
  bool _loading = false, _saving = false, _uploading = false;
  List<Map<String, dynamic>> _uploadResults = [];
  List<(String, Uint8List)> _lastFiles = [];

  bool get _isNew => widget.personId == null && _person == null;

  @override
  void initState() {
    super.initState();
    if (widget.personId != null) _load(widget.personId!);
  }

  Future<void> _load(int id) async {
    setState(() => _loading = true);
    try {
      final list = await ref.read(apiClientProvider).people();
      final p = list.where((e) => e.id == id).firstOrNull;
      if (p != null) _fill(p);
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _fill(Person p) {
    _person = p;
    _name.text = p.name;
    _desc.text = p.description;
    _ann.text = p.announcement;
    _rel = relationshipsEn.contains(p.relationship) ? p.relationship : 'Other';
  }

  @override
  void dispose() {
    _name.dispose();
    _desc.dispose();
    _ann.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_name.text.trim().isEmpty) return;
    setState(() => _saving = true);
    final api = ref.read(apiClientProvider);
    try {
      final p = _person == null
          ? await api.addPerson(name: _name.text.trim(), relationship: _rel, description: _desc.text.trim(), announcement: _ann.text.trim())
          : await api.updatePerson(_person!.id,
              name: _name.text.trim(), relationship: _rel, description: _desc.text.trim(), announcement: _ann.text.trim());
      setState(() => _fill(p));
      invalidateAll(ref);
      if (mounted) showSnack(context, context.tr('save'));
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _pick(ImageSource source) async {
    final picker = ImagePicker();
    final files = source == ImageSource.gallery
        ? await picker.pickMultiImage(maxWidth: 1600, imageQuality: 90)
        : [?await picker.pickImage(source: ImageSource.camera, maxWidth: 1600, imageQuality: 90)];
    if (files.isEmpty) return;
    final payload = <(String, Uint8List)>[for (final f in files) (f.name, await f.readAsBytes())];
    await _upload(payload);
  }

  Future<void> _upload(List<(String, Uint8List)> files, {bool allowSimilar = false}) async {
    if (_person == null) return;
    setState(() {
      _uploading = true;
      _lastFiles = files;
    });
    try {
      final res = await ref.read(apiClientProvider).uploadPhotos(_person!.id, files, allowSimilar: allowSimilar);
      setState(() => _uploadResults = res.results);
      invalidateAll(ref);
      final people = await ref.read(apiClientProvider).people();
      final updated = people.where((e) => e.id == _person!.id).firstOrNull;
      if (updated != null && mounted) setState(() => _person = updated);
      if (mounted) showSnack(context, context.tr('saved_n_photos', args: {'n': '${res.saved}'}));
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  Future<void> _delete() async {
    final ok = await confirmDialog(context,
        title: context.tr('delete'), body: context.tr('delete_person_confirm'), confirm: context.tr('delete'), danger: true);
    if (!ok || !mounted) return;
    try {
      await ref.read(apiClientProvider).deletePerson(_person!.id);
      invalidateAll(ref);
      if (mounted) context.pop();
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    }
  }

  String _resultLabel(BuildContext c, Map<String, dynamic> r) {
    final ar = c.isArabic;
    return switch (r['status']) {
      'saved' => ar ? 'اتحفظت ✓' : 'Saved ✓',
      'no_face' => ar ? 'مفيش وش في الصورة' : 'No face found',
      'multiple_faces' => c.tr('choose_face'),
      'poor_quality' => ar ? 'الصورة مش واضحة (${(r['quality_issues'] as List?)?.join('، ') ?? ''})' : 'Poor quality',
      'duplicate' => ar ? 'نفس صورة متسجلة قبل كده' : 'Duplicate of a saved photo',
      'similar_to_other' => c.tr('similar_warning'),
      'unreadable' => ar ? 'الملف مش صورة' : 'Not an image',
      _ => '${r['message'] ?? r['status']}',
    };
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    final hasSimilar = _uploadResults.any((r) => r['status'] == 'similar_to_other');
    return Scaffold(
      extendBodyBehindAppBar: true,
      appBar: AppBar(
        title: Text(context.tr(_isNew ? 'add_person' : 'edit_person')),
        actions: [
          if (_person != null)
            IconButton(tooltip: context.tr('delete'), onPressed: _delete, icon: const Icon(Icons.delete_outline_rounded, color: AppColors.coral)),
        ],
      ),
      body: SoftBackground(
        child: SafeArea(
          child: _loading
              ? const LoadingView()
              : ListView(padding: const EdgeInsets.fromLTRB(18, 8, 18, 30), children: [
                  if (_person != null) Center(child: PersonAvatar(person: _person!, size: 110)),
                  const SizedBox(height: 14),
                  GlassCard(
                    child: Column(children: [
                      TextField(controller: _name, decoration: InputDecoration(labelText: context.tr('name'), hintText: 'سارة')),
                      const SizedBox(height: 12),
                      DropdownButtonFormField<String>(
                        initialValue: _rel,
                        decoration: InputDecoration(labelText: context.tr('relationship')),
                        items: [
                          for (final r in relationshipsEn)
                            DropdownMenuItem(value: r, child: Text(context.isArabic ? relationshipsAr[r]! : r)),
                        ],
                        onChanged: (v) => setState(() => _rel = v ?? _rel),
                      ),
                      const SizedBox(height: 12),
                      TextField(controller: _desc, maxLines: 2, decoration: InputDecoration(labelText: context.tr('description'))),
                      const SizedBox(height: 12),
                      TextField(controller: _ann, decoration: InputDecoration(labelText: context.tr('announcement'), hintText: 'دي سارة بنتك')),
                      const SizedBox(height: 16),
                      SizedBox(
                        width: double.infinity,
                        child: GradientButton(label: context.tr('save'), icon: Icons.check_rounded, busy: _saving, onPressed: _save),
                      ),
                    ]),
                  ),
                  SectionTitle(context.tr('photos'),
                      trailing: _person == null ? null : StatusPill(label: '${_person!.faceCount}', color: AppColors.purple, icon: Icons.face_rounded)),
                  GlassCard(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                      Text(_person == null ? (context.isArabic ? 'احفظ الشخص الأول، وبعدين ضيف صوره.' : 'Save the person first, then add photos.')
                          : context.tr('photos_hint'), style: t.bodyMedium),
                      const SizedBox(height: 12),
                      if (_uploading)
                        const LoadingView()
                      else
                        Row(children: [
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: _person == null ? null : () => _pick(ImageSource.gallery),
                              icon: const Icon(Icons.add_photo_alternate_rounded),
                              label: FittedBox(child: Text(context.tr('from_gallery'))),
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: OutlinedButton.icon(
                              onPressed: _person == null ? null : () => _pick(ImageSource.camera),
                              icon: const Icon(Icons.photo_camera_rounded),
                              label: FittedBox(child: Text(context.tr('use_phone_cam'))),
                            ),
                          ),
                        ]),
                      for (final r in _uploadResults) ...[
                        const SizedBox(height: 8),
                        Row(children: [
                          Icon(r['status'] == 'saved' ? Icons.check_circle_rounded : Icons.info_rounded,
                              color: r['status'] == 'saved' ? AppColors.mint : AppColors.amber),
                          const SizedBox(width: 8),
                          Expanded(child: Text('${r['file']}: ${_resultLabel(context, r)}', style: t.bodyMedium)),
                        ]),
                      ],
                      if (hasSimilar && !_uploading) ...[
                        const SizedBox(height: 10),
                        FilledButton.tonal(
                          onPressed: () => _upload(_lastFiles, allowSimilar: true),
                          child: Text(context.tr('save_anyway')),
                        ),
                      ],
                    ]),
                  ),
                ]),
        ),
      ),
    );
  }
}
