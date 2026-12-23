import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/localization/formatters.dart';
import '../../core/localization/strings.dart';
import '../../core/models/models.dart';
import '../../core/networking/api_client.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/surfaces.dart';
import '../../core/data/providers.dart';

class LiveMonitoringScreen extends ConsumerStatefulWidget {
  const LiveMonitoringScreen({super.key});
  @override
  ConsumerState<LiveMonitoringScreen> createState() => _LiveMonitoringScreenState();
}

class _LiveMonitoringScreenState extends ConsumerState<LiveMonitoringScreen> {
  HardwareStatus? _data;
  List<Alert> _alerts = const [];
  Object? _error;
  Timer? _timer;
  bool _busy = false;

  @override
  void initState() { super.initState(); _refresh(); _timer = Timer.periodic(const Duration(seconds: 3), (_) => _refresh()); }
  @override
  void dispose() { _timer?.cancel(); super.dispose(); }

  Future<void> _refresh() async {
    if (_busy) return;
    _busy = true;
    try {
      final api = ref.read(apiClientProvider);
      final results = await Future.wait([api.hardware(), api.alerts(limit: 8)]);
      if (mounted) setState(() { _data = results[0] as HardwareStatus; _alerts = results[1] as List<Alert>; _error = null; });
    } catch (e) { if (mounted) setState(() => _error = e); }
    finally { _busy = false; }
  }

  @override
  Widget build(BuildContext context) {
    final h = _data;
    final reading = h?.sensors;
    final valid = reading?['valid'] is Map ? Map<String, dynamic>.from(reading!['valid'] as Map) : <String, dynamic>{};
    final pulseValid = valid['max30100'] == true;
    final motionValid = valid['mpu6050'] == true;
    final age = (reading?['age_seconds'] as num?)?.toDouble();
    final fresh = age != null && age >= 0 && age < 60;
    final pulse = reading?['heart_rate_bpm'];
    final spo2 = reading?['spo2_percent'];
    final pulseState = pulseValueState(context, reading, fresh, pulseValid, pulse);
    final spo2State = pulseValueState(context, reading, fresh, pulseValid, spo2);
    final receivedAt = DateTime.tryParse('${reading?['received_at'] ?? ''}')?.toLocal();
    final gps = h?.gps;
    final gpsAge = (gps?['age_seconds'] as num?)?.toDouble();
    final gpsFresh = gpsAge != null && gpsAge >= 0 && gpsAge < 120;
    final gpsFix = (gps?['fix_valid'] == true || gps?['fix_valid'] == 1) && gpsFresh;
    final t = Theme.of(context).textTheme;
    return Scaffold(appBar: AppBar(title: Text(context.isArabic ? 'مراقبة مباشرة' : 'Live monitoring'), actions: [IconButton(onPressed: _refresh, icon: const Icon(Icons.refresh))]),
      body: SoftBackground(child: SafeArea(child: RefreshIndicator(onRefresh: _refresh, child: ListView(padding: const EdgeInsets.all(16), children: [
        if (_error != null) _status(context.isArabic ? 'تعذر تحديث البيانات: $_error' : 'Data refresh failed: $_error', false),
        _status(h == null ? (context.isArabic ? 'جاري الاتصال…' : 'Connecting…') : (h.backendOk ? (context.isArabic ? 'الخادم متصل' : 'Backend connected') : (context.isArabic ? 'الخادم غير متاح' : 'Backend unavailable')), h?.backendOk == true),
        const SizedBox(height: 12),
        Row(children: [Expanded(child: _vital(context, context.isArabic ? 'النبض' : 'Heart rate', pulseValid && fresh && pulse is num ? '$pulse BPM' : '—', pulseState, pulseValid && fresh && pulse is num, Icons.favorite)), const SizedBox(width: 10), Expanded(child: _vital(context, 'SpO₂', pulseValid && fresh && spo2 is num ? '$spo2%' : '—', spo2State, pulseValid && fresh && spo2 is num, Icons.bloodtype))]),
        _panel(context, context.isArabic ? 'حالة MAX30100' : 'MAX30100 status', [
          '${context.isArabic ? 'الاتصال' : 'Connection'}: ${_sensorStatus(context, reading, 'max30100')}',
          '${context.isArabic ? 'صلاحية القياس' : 'Measurement validity'}: ${pulseValid && fresh ? (context.isArabic ? 'صالح' : 'Valid') : (context.isArabic ? 'قراءة غير صالحة' : 'Invalid reading')}',
          '${context.isArabic ? 'آخر تحديث' : 'Last update'}: ${receivedAt == null ? '—' : '${fmtDate(context, receivedAt)} ${fmtTime(context, receivedAt)} (${fmtAgo(context, age)})'}',
        ]),
        const SizedBox(height: 10),
        _panel(context, context.isArabic ? 'الحركة — MPU6050' : 'Movement — MPU6050', [
          '${context.isArabic ? 'الاتصال' : 'Connection'}: ${_sensorStatus(context, reading, 'mpu6050')}',
          motionValid && fresh ? 'Accel (m/s²): ${_vec(reading?['acceleration_m_s2'])}' : (fresh ? (context.isArabic ? 'قراءة الحركة غير صالحة' : 'Invalid movement reading') : (context.isArabic ? 'قراءة الحركة قديمة أو غير متاحة' : 'Movement reading stale or unavailable')),
          motionValid && fresh ? 'Gyro (deg/s): ${_vec(reading?['gyroscope_deg_s'])}' : '',
          '${context.isArabic ? 'آخر تحديث' : 'Last update'}: ${receivedAt == null ? '—' : '${fmtDate(context, receivedAt)} ${fmtTime(context, receivedAt)} (${fmtAgo(context, age)})'}',
        ]),
        const SizedBox(height: 10),
        _panel(context, context.isArabic ? 'الموقع' : 'Location', [
          gpsFix ? '${gps?['latitude']}, ${gps?['longitude']}' : (context.isArabic ? 'لا يوجد تثبيت GPS صالح حاليًا' : 'No valid GPS fix right now'),
          if (h?.lastValidGps != null) '${context.isArabic ? 'آخر موقع صالح' : 'Last valid fix'}: ${h!.lastValidGps!['latitude']}, ${h.lastValidGps!['longitude']} (${fmtAgo(context, (h.lastValidGps!['age_seconds'] as num?)?.toDouble())})',
          '${context.isArabic ? 'آخر تحديث GPS' : 'Last GPS update'}: ${fmtAgo(context, gpsAge)}',
          '${context.isArabic ? 'الأقمار / HDOP' : 'Satellites / HDOP'}: ${gps?['satellites'] ?? '—'} / ${gps?['hdop'] ?? '—'}',
        ]),
        if (h?.lastValidGps != null) Align(alignment: AlignmentDirectional.centerStart, child: TextButton.icon(onPressed: () => context.push('/caregiver/map'), icon: const Icon(Icons.map), label: Text(context.isArabic ? 'عرض الخريطة' : 'View map'))),
        _panel(context, context.isArabic ? 'الحساسات' : 'Sensors', [
          for (final d in h?.devices ?? const <DeviceComponent>[]) '${d.component}: ${d.connected && (d.ageSeconds ?? 99999) < 120 ? (context.isArabic ? 'متصل' : 'Connected') : (context.isArabic ? 'غير متصل/قديم' : 'Offline/stale')} (${fmtAgo(context, d.ageSeconds)})',
          if ((h?.devices ?? []).isEmpty) (context.isArabic ? 'لا توجد حالة أجهزة' : 'No device status received'),
        ]),
        _panel(context, context.isArabic ? 'تنبيه: قياسات نموذج أولي غير تشخيصية' : 'Prototype readings are non-diagnostic', [context.isArabic ? 'البيانات الحية تتحدث كل 3 ثوانٍ. القراءات الأقدم من 60 ثانية لا تعرض كقياسات حية.' : 'Live data refreshes every 3 seconds. Values older than 60 seconds are not shown as live.']),
        Text(context.isArabic ? 'أحدث التنبيهات' : 'Recent alerts', style: t.titleLarge),
        for (final a in _alerts) ListTile(leading: const Icon(Icons.notifications_active), title: Text(a.category), subtitle: Text(a.message), trailing: Text(fmtAgoFrom(context, a.at))),
        if (_alerts.isEmpty) Text(context.isArabic ? 'لا توجد تنبيهات' : 'No alerts'),
      ])))));
  }

  String _vec(dynamic v) { if (v is Map) return ['x','y','z'].map((k) => '$k=${v[k] ?? '—'}').join('  '); return '—'; }
  Widget _status(String s, bool ok) => Card(child: ListTile(leading: Icon(ok ? Icons.check_circle : Icons.error, color: ok ? AppColors.mint : AppColors.coral), title: Text(s)));
  String pulseValueState(BuildContext c, Map<String, dynamic>? data, bool fresh, bool valid, dynamic value) {
    if (data == null) return c.isArabic ? 'لا توجد قراءة' : 'No reading';
    if (!fresh) return c.isArabic ? 'القراءة قديمة' : 'Stale reading';
    if (!valid || value is! num) return c.isArabic ? 'قراءة غير صالحة' : 'Invalid reading';
    return c.isArabic ? 'صالح وحديث' : 'Valid and fresh';
  }

  String _sensorStatus(BuildContext c, Map<String, dynamic>? data, String component) {
    final statuses = data?['sensor_status'];
    final status = statuses is Map ? statuses[component]?.toString() : null;
    if (status == 'connected') return c.isArabic ? 'متصل' : 'Connected';
    if (status == 'read_error') return c.isArabic ? 'خطأ في القراءة' : 'Read error';
    if (status == 'not_found') return c.isArabic ? 'غير مكتشف' : 'Not detected';
    return status ?? (c.isArabic ? 'غير معروف' : 'Unknown');
  }

  Widget _vital(BuildContext c, String title, String value, String state, bool ok, IconData icon) => Card(child: Padding(padding: const EdgeInsets.all(14), child: Column(children: [Icon(icon, color: ok ? AppColors.mint : AppColors.amber), Text(title), Text(value, style: Theme.of(c).textTheme.headlineSmall), Text(state)])));
  Widget _panel(BuildContext c, String title, List<String> lines) => Card(child: Padding(padding: const EdgeInsets.all(14), child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [Text(title, style: Theme.of(c).textTheme.titleLarge), for (final s in lines.where((x) => x.isNotEmpty)) Padding(padding: const EdgeInsets.only(top: 6), child: Text(s))])));
}
