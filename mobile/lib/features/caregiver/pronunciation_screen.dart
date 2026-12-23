import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/localization/strings.dart';
import '../../core/networking/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';
import '../voice_assistant/voice_controller.dart';

final _pronunciationProvider =
    FutureProvider.autoDispose<(List<(String, String)>, List<String>)>((ref) => ref.watch(apiClientProvider).pronunciation());

/// Caregiver tool to fix how KemeTone pronounces names/words (Egyptian tashkeel lexicon on the
/// laptop: audio/lexicon + data/pronunciation.tsv). Same rules as before: the diacritized form
/// must spell the same word.
class PronunciationScreen extends ConsumerStatefulWidget {
  const PronunciationScreen({super.key});

  @override
  ConsumerState<PronunciationScreen> createState() => _PronunciationScreenState();
}

class _PronunciationScreenState extends ConsumerState<PronunciationScreen> {
  final _sentence = TextEditingController(text: 'صباح الخير يا حاج');
  final _word = TextEditingController();
  final _voc = TextEditingController();
  String? _preview;
  List<String> _missing = [];
  bool _busyPreview = false, _busySave = false;

  @override
  void dispose() {
    _sentence.dispose();
    _word.dispose();
    _voc.dispose();
    super.dispose();
  }

  Future<void> _listen() async {
    if (_sentence.text.trim().isEmpty) return;
    setState(() => _busyPreview = true);
    try {
      final (tashkeel, missing, audio) = await ref.read(apiClientProvider).previewPronunciation(_sentence.text.trim());
      setState(() {
        _preview = tashkeel;
        _missing = missing;
      });
      if (audio != null) await ref.read(voiceControllerProvider.notifier).playUrl(audio);
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    } finally {
      if (mounted) setState(() => _busyPreview = false);
    }
  }

  Future<void> _save() async {
    if (_word.text.trim().isEmpty || _voc.text.trim().isEmpty) return;
    setState(() => _busySave = true);
    try {
      await ref.read(apiClientProvider).addPronunciation(_word.text.trim(), _voc.text.trim());
      _word.clear();
      _voc.clear();
      ref.invalidate(_pronunciationProvider);
      if (mounted) showSnack(context, context.tr('save'));
    } catch (e) {
      if (mounted) showSnack(context, errorText(context, e));
    } finally {
      if (mounted) setState(() => _busySave = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    final data = ref.watch(_pronunciationProvider);
    return Scaffold(
      extendBodyBehindAppBar: true,
      appBar: AppBar(title: Text(context.tr('pronunciation'))),
      body: SoftBackground(
        child: SafeArea(
          child: ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 28), children: [
            GlassCard(
              child: Row(children: [
                const ClayIcon(icon: Icons.record_voice_over_rounded, colors: ClayPalette.blue, size: 52),
                const SizedBox(width: 12),
                Expanded(child: Text(context.tr('pron_hint'), style: t.bodyMedium)),
              ]),
            ),
            SectionTitle(context.tr('try_sentence')),
            GlassCard(
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                TextField(controller: _sentence, decoration: InputDecoration(labelText: context.tr('try_sentence'))),
                const SizedBox(height: 12),
                GradientButton(label: context.tr('listen'), icon: Icons.volume_up_rounded, busy: _busyPreview, onPressed: _listen),
                if (_preview != null) ...[
                  const SizedBox(height: 12),
                  Text(_preview!, style: t.titleLarge?.copyWith(height: 1.8)),
                  if (_missing.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Text('${context.tr('missing_tashkeel')} ${_missing.join('، ')}',
                          style: t.bodyMedium?.copyWith(color: AppColors.amber, fontWeight: FontWeight.w700)),
                    ),
                ],
              ]),
            ),
            SectionTitle(context.tr('add_pronunciation')),
            GlassCard(
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                TextField(controller: _word, decoration: InputDecoration(labelText: context.tr('word'), hintText: 'سارة')),
                const SizedBox(height: 12),
                TextField(controller: _voc, decoration: InputDecoration(labelText: context.tr('with_tashkeel'), hintText: 'سَارَة')),
                const SizedBox(height: 12),
                GradientButton(label: context.tr('save'), icon: Icons.check_rounded, busy: _busySave, onPressed: _save),
              ]),
            ),
            AsyncSection<(List<(String, String)>, List<String>)>(
              value: data,
              onRetry: () => ref.invalidate(_pronunciationProvider),
              data: (d) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                if (d.$2.isNotEmpty) ...[
                  const SizedBox(height: 14),
                  StatusPill(label: '${context.tr('names_missing')} ${d.$2.join('، ')}', color: AppColors.amber, icon: Icons.info_rounded),
                ],
                SectionTitle(context.tr('your_entries')),
                if (d.$1.isEmpty)
                  GlassCard(child: Text(context.tr('empty'), style: t.bodyMedium))
                else
                  GlassCard(
                    padding: const EdgeInsets.symmetric(vertical: 4, horizontal: 8),
                    child: Column(children: [
                      for (final (word, voc) in d.$1)
                        ListTile(
                          title: Text(voc, style: t.titleLarge),
                          subtitle: Text(word, style: t.bodyMedium),
                          trailing: IconButton(
                            tooltip: context.tr('delete'),
                            icon: const Icon(Icons.delete_outline_rounded, color: AppColors.coral),
                            onPressed: () async {
                              try {
                                await ref.read(apiClientProvider).deletePronunciation(word);
                                ref.invalidate(_pronunciationProvider);
                              } catch (e) {
                                if (context.mounted) showSnack(context, errorText(context, e));
                              }
                            },
                          ),
                        ),
                    ]),
                  ),
              ]),
            ),
          ]),
        ),
      ),
    );
  }
}
