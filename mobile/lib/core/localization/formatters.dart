import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';

String _lang(BuildContext c) => Localizations.localeOf(c).languageCode;

String fmtTime(BuildContext c, DateTime t) => DateFormat.jm(_lang(c)).format(t);

String fmtDayTime(BuildContext c, DateTime t) {
  final now = DateTime.now();
  final d = DateTime(t.year, t.month, t.day);
  final today = DateTime(now.year, now.month, now.day);
  final diff = d.difference(today).inDays;
  final ar = _lang(c) == 'ar';
  final day = switch (diff) {
    0 => ar ? 'النهارده' : 'Today',
    1 => ar ? 'بكرة' : 'Tomorrow',
    -1 => ar ? 'امبارح' : 'Yesterday',
    _ => DateFormat.MMMEd(_lang(c)).format(t),
  };
  return '$day • ${fmtTime(c, t)}';
}

String fmtDate(BuildContext c, DateTime t) => DateFormat.yMMMEd(_lang(c)).format(t);

String fmtAgo(BuildContext c, double? seconds) {
  if (seconds == null) return '—';
  final ar = _lang(c) == 'ar';
  final s = seconds.round();
  if (s < 60) return ar ? 'من $s ثانية' : '${s}s ago';
  final m = (s / 60).round();
  if (m < 60) return ar ? 'من $m دقيقة' : '${m}m ago';
  final h = (m / 60).round();
  if (h < 48) return ar ? 'من $h ساعة' : '${h}h ago';
  return ar ? 'من ${(h / 24).round()} يوم' : '${(h / 24).round()}d ago';
}

String fmtAgoFrom(BuildContext c, DateTime? t) =>
    t == null ? '—' : fmtAgo(c, DateTime.now().difference(t).inSeconds.toDouble());
