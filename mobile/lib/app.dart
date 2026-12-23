import 'package:cupertino_ui/cupertino_ui.dart' show GlobalCupertinoLocalizations;
import 'package:flutter_localizations/flutter_localizations.dart' show GlobalWidgetsLocalizations;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'core/config/app_config.dart';
import 'core/theme/app_theme.dart';
import 'features/caregiver/caregiver_shell.dart';
import 'features/caregiver/dashboard_screen.dart';
import 'features/caregiver/more_screen.dart';
import 'features/caregiver/pronunciation_screen.dart';
import 'features/caregiver/settings_screen.dart';
import 'features/face_recognition/recognition_screen.dart';
import 'features/hardware_status/hardware_screen.dart';
import 'features/hardware_status/live_monitoring_screen.dart';
import 'features/hardware_status/patient_map_screen.dart';
import 'features/hardware_status/live_camera_screen.dart';
import 'features/memories/memories_screens.dart';
import 'features/onboarding/onboarding_screens.dart';
import 'features/patient/patient_home_screen.dart';
import 'features/people/people_screens.dart';
import 'features/reminders/reminders_screens.dart';

final routerProvider = Provider<GoRouter>((ref) {
  final refresh = ValueNotifier<int>(0);
  ref.listen(configProvider, (_, _) => refresh.value++);
  ref.onDispose(refresh.dispose);

  return GoRouter(
    initialLocation: '/splash',
    refreshListenable: refresh,
    redirect: (context, state) {
      final config = ref.read(configProvider);
      final loc = state.matchedLocation;
      if (config.isLoading) return loc == '/splash' ? null : '/splash';
      final c = config.value;
      final onboarding = loc == '/splash' || loc == '/welcome' || loc == '/connect' || loc == '/mode';
      if (c == null || !c.isConfigured) return onboarding && loc != '/splash' ? null : '/welcome';
      if (loc == '/splash' || loc == '/welcome') return c.mode == AppMode.caregiver ? '/caregiver' : '/patient';
      return null;
    },
    routes: [
      GoRoute(path: '/splash', builder: (_, _) => const SplashScreen()),
      GoRoute(path: '/welcome', builder: (_, _) => const WelcomeScreen()),
      GoRoute(path: '/connect', builder: (_, _) => const ConnectScreen()),
      GoRoute(path: '/mode', builder: (_, _) => const ModeScreen()),
      GoRoute(
        path: '/patient',
        builder: (_, _) => const PatientHomeScreen(),
        routes: [
          GoRoute(path: 'recognize', builder: (_, _) => const RecognitionScreen()),
          GoRoute(path: 'reminders', builder: (_, _) => const PatientRemindersScreen()),
          GoRoute(path: 'memories', builder: (_, _) => const PatientMemoriesScreen()),
        ],
      ),
      StatefulShellRoute.indexedStack(
        builder: (_, _, shell) => CaregiverShell(shell: shell),
        branches: [
          StatefulShellBranch(routes: [GoRoute(path: '/caregiver', builder: (_, _) => const DashboardScreen())]),
          StatefulShellBranch(routes: [GoRoute(path: '/caregiver/people', builder: (_, _) => const PeopleScreen())]),
          StatefulShellBranch(routes: [GoRoute(path: '/caregiver/memories', builder: (_, _) => const MemoriesManageScreen())]),
          StatefulShellBranch(routes: [GoRoute(path: '/caregiver/reminders', builder: (_, _) => const RemindersManageScreen())]),
          StatefulShellBranch(routes: [GoRoute(path: '/caregiver/more', builder: (_, _) => const MoreScreen())]),
        ],
      ),
      GoRoute(path: '/caregiver/person/new', builder: (_, _) => const PersonFormScreen()),
      GoRoute(
        path: '/caregiver/person/:id',
        builder: (_, s) => PersonFormScreen(personId: int.tryParse(s.pathParameters['id'] ?? '')),
      ),
      GoRoute(path: '/caregiver/hardware', builder: (_, _) => const HardwareScreen()),
      GoRoute(path: '/caregiver/monitoring', builder: (_, _) => const LiveMonitoringScreen()),
      GoRoute(path: '/caregiver/map', builder: (_, _) => const PatientMapScreen()),
      GoRoute(path: '/caregiver/camera', builder: (_, _) => const LiveCameraScreen()),
      GoRoute(path: '/caregiver/alerts', builder: (_, _) => const AlertsScreen()),
      GoRoute(path: '/caregiver/settings', builder: (_, _) => const SettingsScreen()),
      GoRoute(path: '/caregiver/pronunciation', builder: (_, _) => const PronunciationScreen()),
      GoRoute(path: '/caregiver/recognize', builder: (_, _) => const RecognitionScreen()),
    ],
  );
});

class MemoryAssistantApp extends ConsumerWidget {
  const MemoryAssistantApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final lang = ref.watch(configProvider.select((c) => c.value?.languageCode ?? 'ar'));
    return MaterialApp.router(
      title: 'مساعد الذاكرة',
      debugShowCheckedModeBanner: false,
      theme: buildTheme(arabic: lang == 'ar'),
      locale: Locale(lang),
      supportedLocales: const [Locale('ar'), Locale('en')],
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate, // from material_ui (Flutter 3.50)
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate, // from cupertino_ui (needed for Arabic)
      ],
      routerConfig: ref.watch(routerProvider),
      builder: (context, child) {
        // Respect the user's system font size but keep layouts sane on very large settings.
        final mq = MediaQuery.of(context);
        return MediaQuery(
          data: mq.copyWith(textScaler: mq.textScaler.clamp(minScaleFactor: 1.0, maxScaleFactor: 1.4)),
          child: child!,
        );
      },
    );
  }
}
