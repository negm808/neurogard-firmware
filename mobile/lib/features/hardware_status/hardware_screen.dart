import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/data/providers.dart';
import '../../core/localization/formatters.dart';
import '../../core/localization/strings.dart';
import '../../core/models/models.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';

/// Hardware status from GET /api/v1/assistant/hardware — only what the backend actually knows:
/// a live ESP32-CAM /status call, and the Pico/GPS/sensor data the Pico W last sent (with age).
class HardwareScreen extends ConsumerWidget {
  const HardwareScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final hw = ref.watch(hardwareProvider);
    return Scaffold(
      extendBodyBehindAppBar: true,
      appBar: AppBar(
        title: Text(context.tr('hardware')),
        actions: [IconButton(tooltip: context.tr('retry'), onPressed: () => ref.invalidate(hardwareProvider), icon: const Icon(Icons.refresh_rounded))],
      ),
      body: SoftBackground(
        child: SafeArea(
          child: RefreshIndicator(
            onRefresh: () => ref.refresh(hardwareProvider.future),
            child: AsyncSection<HardwareStatus>(
              value: hw,
              onRetry: () => ref.invalidate(hardwareProvider),
              data: (h) => ListView(padding: const EdgeInsets.fromLTRB(16, 8, 16, 28), children: [
                _Card(
                  icon: Icons.laptop_chromebook_rounded,
                  colors: ClayPalette.purple,
                  title: context.tr('backend'),
                  ok: h.backendOk,
                  okLabel: context.tr('connected'),
                  rows: [
                    (context.tr('ai_models'), [
                      if (h.assistant['face_models_loaded'] == true) 'InsightFace ✓',
                      if (h.assistant['stt'] != null) '${h.assistant['stt']}',
                      if (h.assistant['tts'] != null) '${h.assistant['tts']}',
                    ].join('\n')),
                  ],
                ),
                _Card(
                  icon: Icons.videocam_rounded,
                  colors: ClayPalette.blue,
                  title: context.tr('camera'),
                  ok: h.cameraReachable == true,
                  okLabel: !h.cameraConfigured
                      ? context.tr('not_configured')
                      : (h.cameraReachable == true ? context.tr('connected') : context.tr('disconnected')),
                  rows: [
                    if (h.cameraStatus != null) ...[
                      ('Sensor', '${h.cameraStatus!['sensor'] ?? '—'}'),
                      ('IP', '${h.cameraStatus!['ip'] ?? '—'}'),
                      ('Wi-Fi RSSI', '${h.cameraStatus!['rssi'] ?? '—'} dBm'),
                      ('Uptime', '${h.cameraStatus!['uptime_s'] ?? '—'} s'),
                    ],
                    if (h.cameraError != null) ('Error', h.cameraError!),
                  ],
                ),
                _Card(
                  icon: Icons.watch_rounded,
                  colors: ClayPalette.green,
                  title: context.tr('pico_device'),
                  ok: h.devices.any((d) => d.connected && (d.ageSeconds ?? 1e9) < 120),
                  okLabel: h.devices.isEmpty
                      ? context.tr('no_data')
                      : (h.devices.any((d) => (d.ageSeconds ?? 1e9) < 120) ? context.tr('connected') : context.tr('disconnected')),
                  rows: [
                    for (final d in h.devices)
                      (d.component, '${d.connected ? '✓' : '✗'}  ${context.tr('last_seen')}: ${fmtAgo(context, d.ageSeconds)}'),
                    if (h.sensors != null) ...[
                      if (h.sensors!['heart_rate_bpm'] != null) ('♥ BPM', '${h.sensors!['heart_rate_bpm']}'),
                      (context.tr('last_seen'), fmtAgo(context, (h.sensors!['age_seconds'] as num?)?.toDouble())),
                    ],
                  ],
                ),
                _Card(
                  icon: Icons.location_on_rounded,
                  colors: ClayPalette.orange,
                  title: context.tr('gps'),
                  ok: h.gps != null && (h.gps!['fix_valid'] == 1 || h.gps!['fix_valid'] == true),
                  okLabel: h.gps == null
                      ? context.tr('no_data')
                      : ((h.gps!['fix_valid'] == 1 || h.gps!['fix_valid'] == true) ? context.tr('gps_fix') : context.tr('gps_nofix')),
                  rows: [
                    if (h.gps != null) ...[
                      if (h.gps!['latitude'] != null) ('Lat / Lon', '${h.gps!['latitude']}, ${h.gps!['longitude']}'),
                      ('Satellites', '${h.gps!['satellites'] ?? '—'}'),
                      (context.tr('last_seen'), fmtAgo(context, (h.gps!['age_seconds'] as num?)?.toDouble())),
                    ],
                  ],
                ),
              ]),
            ),
          ),
        ),
      ),
    );
  }
}

class _Card extends StatelessWidget {
  const _Card({required this.icon, required this.colors, required this.title, required this.ok, required this.okLabel, required this.rows});
  final IconData icon;
  final List<Color> colors;
  final String title, okLabel;
  final bool ok;
  final List<(String, String)> rows;

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: GlassCard(
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Row(children: [
            ClayIcon(icon: icon, colors: colors, size: 50),
            const SizedBox(width: 12),
            Expanded(child: Text(title, style: t.titleMedium)),
            StatusPill(label: okLabel, color: ok ? AppColors.mint : AppColors.amber),
          ]),
          if (rows.isNotEmpty) const Divider(height: 22),
          for (final (k, v) in rows)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 3),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                SizedBox(width: 110, child: Text(k, style: t.bodyMedium)),
                Expanded(child: Text(v, style: t.bodyLarge?.copyWith(fontSize: 15))),
              ]),
            ),
        ]),
      ),
    );
  }
}
