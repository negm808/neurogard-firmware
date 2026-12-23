import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/localization/strings.dart';
import '../../core/widgets/surfaces.dart';

class CaregiverShell extends StatelessWidget {
  const CaregiverShell({super.key, required this.shell});
  final StatefulNavigationShell shell;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      body: SoftBackground(child: SafeArea(bottom: false, child: shell)),
      bottomNavigationBar: NavigationBar(
        selectedIndex: shell.currentIndex,
        onDestinationSelected: (i) => shell.goBranch(i, initialLocation: i == shell.currentIndex),
        destinations: [
          NavigationDestination(icon: const Icon(Icons.home_outlined), selectedIcon: const Icon(Icons.home_rounded), label: context.tr('dashboard')),
          NavigationDestination(icon: const Icon(Icons.groups_outlined), selectedIcon: const Icon(Icons.groups_rounded), label: context.tr('people')),
          NavigationDestination(
              icon: const Icon(Icons.auto_stories_outlined), selectedIcon: const Icon(Icons.auto_stories_rounded), label: context.tr('memories')),
          NavigationDestination(icon: const Icon(Icons.event_outlined), selectedIcon: const Icon(Icons.event_rounded), label: context.tr('reminders')),
          NavigationDestination(icon: const Icon(Icons.more_horiz_rounded), label: context.tr('more')),
        ],
      ),
    );
  }
}
