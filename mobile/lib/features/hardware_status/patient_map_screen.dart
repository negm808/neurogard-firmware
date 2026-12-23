import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:material_ui/material_ui.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/data/providers.dart';
import '../../core/localization/strings.dart';
import '../../core/networking/api_client.dart';
import '../../core/widgets/state_views.dart';

class PatientMapScreen extends ConsumerWidget {
  const PatientMapScreen({super.key});
  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
    appBar: AppBar(title: Text(context.isArabic ? 'موقع المريض' : 'Patient location'), actions: [IconButton(onPressed: () => ref.invalidate(hardwareProvider), icon: const Icon(Icons.refresh))]),
    body: ref.watch(hardwareProvider).when(
      loading: () => const Center(child: CircularProgressIndicator()),
      error: (e, _) => ErrorView(error: e, onRetry: () => ref.invalidate(hardwareProvider)),
      data: (h) {
        final fix = h.lastValidGps;
        final lat = fix?['latitude'] is num ? (fix!['latitude'] as num).toDouble() : null;
        final lon = fix?['longitude'] is num ? (fix!['longitude'] as num).toDouble() : null;
        if (fix == null || lat == null || lon == null || lat.abs() > 90 || lon.abs() > 180) return Center(child: Padding(padding: const EdgeInsets.all(24), child: Text(context.isArabic ? 'لا يوجد موقع GPS صالح محفوظ حتى الآن.' : 'No valid GPS location has been recorded yet.')));
        final point = LatLng(lat, lon);
        final uri = Uri.https('www.openstreetmap.org', '/directions', {'to': '$lat,$lon'});
        return Column(children: [
          Expanded(child: FlutterMap(options: MapOptions(initialCenter: point, initialZoom: 16), children: [
            TileLayer(urlTemplate: 'https://tile.openstreetmap.org/{z}/{x}/{y}.png', userAgentPackageName: 'com.memoryassistant.memory_assistant'),
            MarkerLayer(markers: [Marker(point: point, width: 48, height: 48, child: const Icon(Icons.location_on, size: 48, color: Colors.red))]),
            RichAttributionWidget(attributions: [TextSourceAttribution('© OpenStreetMap contributors', onTap: () => launchUrl(Uri.https('www.openstreetmap.org', '/copyright')))]),
          ])),
          ListTile(title: Text('$lat, $lon'), subtitle: Text('${context.isArabic ? 'آخر تثبيت GPS صالح محفوظ' : 'Last valid GPS fix'} • ${fix['received_at'] ?? fix['timestamp'] ?? ''}'), trailing: IconButton(tooltip: context.isArabic ? 'افتح تطبيق الخرائط' : 'Open maps app', icon: const Icon(Icons.directions), onPressed: () => launchUrl(uri, mode: LaunchMode.externalApplication))),
        ]);
      },
    ),
  );
}
