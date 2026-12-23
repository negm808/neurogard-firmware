import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../models/models.dart';
import '../networking/api_client.dart';
import '../theme/app_theme.dart';

/// Shows the person's enrolled face crop (served by the backend with the auth header),
/// or a soft gradient circle with their initial when no photo exists yet.
class PersonAvatar extends ConsumerWidget {
  const PersonAvatar({super.key, required this.person, this.size = 56, this.ring = true});
  final Person person;
  final double size;
  final bool ring;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final api = ref.watch(apiClientProvider);
    final initial = person.name.isNotEmpty ? person.name.characters.first : '?';
    final fallback = Container(
      alignment: Alignment.center,
      decoration: const BoxDecoration(shape: BoxShape.circle, gradient: LinearGradient(colors: [Color(0xFFCBB8FF), Color(0xFF8E6CF5)])),
      child: Text(initial, style: TextStyle(color: Colors.white, fontSize: size * 0.42, fontWeight: FontWeight.w800)),
    );
    return Container(
      width: size,
      height: size,
      padding: EdgeInsets.all(ring ? 3 : 0),
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        gradient: ring ? const LinearGradient(colors: [Color(0xFFE8DEFF), Color(0xFFB8E0FF)]) : null,
        boxShadow: [BoxShadow(color: AppColors.purple.withValues(alpha: 0.18), blurRadius: 14, offset: const Offset(0, 6))],
      ),
      child: ClipOval(
        child: person.photoUrl == null
            ? fallback
            : Image.network(
                api.absolute(person.photoUrl!),
                headers: api.authHeaders,
                fit: BoxFit.cover,
                cacheWidth: (size * 3).round(),
                gaplessPlayback: true,
                errorBuilder: (_, _, _) => fallback,
                semanticLabel: person.name,
              ),
      ),
    );
  }
}
