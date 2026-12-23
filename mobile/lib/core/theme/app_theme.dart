import 'package:material_ui/material_ui.dart';

/// Pastel lavender / light-blue palette with purple accents (calm, high-contrast text).
abstract final class AppColors {
  static const purple = Color(0xFF6C4BD8); // primary accent
  static const purpleDeep = Color(0xFF4B2FB8);
  static const violet = Color(0xFF8F6CF0);
  static const lavender = Color(0xFFEDE7FF);
  static const lavenderDeep = Color(0xFFD9CCFF);
  static const sky = Color(0xFF7DB4FF);
  static const skyLight = Color(0xFFE6F1FF);
  static const mint = Color(0xFF3CC59A);
  static const amber = Color(0xFFFFB547);
  static const coral = Color(0xFFFF6B7A);
  static const ink = Color(0xFF231B4D); // body text: contrast > 12:1 on white
  static const inkSoft = Color(0xFF5E5885); // secondary text: > 6:1 on white
  static const surface = Color(0xFFFFFFFF);
  static const bgTop = Color(0xFFF3EEFF);
  static const bgBottom = Color(0xFFE7F1FF);

  static const primaryGradient = LinearGradient(
    begin: Alignment.topLeft,
    end: Alignment.bottomRight,
    colors: [violet, purple, purpleDeep],
  );
  static const skyGradient = LinearGradient(colors: [Color(0xFF9CC8FF), Color(0xFF5E9BFF)]);
  static const backgroundGradient = LinearGradient(
    begin: Alignment.topCenter,
    end: Alignment.bottomCenter,
    colors: [bgTop, Color(0xFFF6F3FF), bgBottom],
  );

  static List<BoxShadow> softShadow([Color tint = purple, double strength = 1]) => [
        BoxShadow(color: tint.withValues(alpha: 0.14 * strength), blurRadius: 28, offset: const Offset(0, 14)),
        BoxShadow(color: Colors.white.withValues(alpha: 0.9), blurRadius: 10, offset: const Offset(-4, -4)),
      ];
}

abstract final class AppRadius {
  static const card = 28.0;
  static const tile = 26.0;
  static const button = 22.0;
}

ThemeData buildTheme({required bool arabic}) {
  const family = 'Cairo';
  final base = ThemeData(
    useMaterial3: true,
    fontFamily: family,
    colorScheme: ColorScheme.fromSeed(
      seedColor: AppColors.purple,
      primary: AppColors.purple,
      secondary: AppColors.sky,
      surface: AppColors.surface,
      error: AppColors.coral,
    ),
    scaffoldBackgroundColor: AppColors.bgTop,
  );
  final t = base.textTheme.apply(bodyColor: AppColors.ink, displayColor: AppColors.ink, fontFamily: family);
  return base.copyWith(
    textTheme: t.copyWith(
      displaySmall: t.displaySmall?.copyWith(fontWeight: FontWeight.w800, height: 1.25),
      headlineMedium: t.headlineMedium?.copyWith(fontWeight: FontWeight.w800, height: 1.3),
      headlineSmall: t.headlineSmall?.copyWith(fontWeight: FontWeight.w700, height: 1.35),
      titleLarge: t.titleLarge?.copyWith(fontWeight: FontWeight.w700, height: 1.4),
      titleMedium: t.titleMedium?.copyWith(fontWeight: FontWeight.w700, height: 1.4),
      bodyLarge: t.bodyLarge?.copyWith(fontSize: 17, height: 1.6),
      bodyMedium: t.bodyMedium?.copyWith(fontSize: 15, height: 1.55, color: AppColors.inkSoft),
      labelLarge: t.labelLarge?.copyWith(fontWeight: FontWeight.w700, fontSize: 16),
    ),
    appBarTheme: const AppBarTheme(
      backgroundColor: Colors.transparent,
      elevation: 0,
      scrolledUnderElevation: 0,
      centerTitle: true,
      foregroundColor: AppColors.ink,
      titleTextStyle: TextStyle(fontFamily: family, fontSize: 20, fontWeight: FontWeight.w800, color: AppColors.ink),
    ),
    inputDecorationTheme: InputDecorationTheme(
      filled: true,
      fillColor: Colors.white.withValues(alpha: 0.85),
      contentPadding: const EdgeInsets.symmetric(horizontal: 18, vertical: 16),
      border: OutlineInputBorder(borderRadius: BorderRadius.circular(18), borderSide: BorderSide.none),
      enabledBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(18), borderSide: BorderSide(color: AppColors.lavenderDeep.withValues(alpha: 0.7))),
      focusedBorder: OutlineInputBorder(
          borderRadius: BorderRadius.circular(18), borderSide: const BorderSide(color: AppColors.purple, width: 1.6)),
      labelStyle: const TextStyle(color: AppColors.inkSoft),
    ),
    filledButtonTheme: FilledButtonThemeData(
      style: FilledButton.styleFrom(
        backgroundColor: AppColors.purple,
        foregroundColor: Colors.white,
        minimumSize: const Size(64, 56),
        textStyle: const TextStyle(fontFamily: family, fontSize: 17, fontWeight: FontWeight.w700),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.button)),
      ),
    ),
    outlinedButtonTheme: OutlinedButtonThemeData(
      style: OutlinedButton.styleFrom(
        foregroundColor: AppColors.purple,
        minimumSize: const Size(64, 52),
        side: const BorderSide(color: AppColors.lavenderDeep, width: 1.4),
        textStyle: const TextStyle(fontFamily: family, fontSize: 16, fontWeight: FontWeight.w700),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(AppRadius.button)),
      ),
    ),
    navigationBarTheme: NavigationBarThemeData(
      backgroundColor: Colors.white.withValues(alpha: 0.92),
      indicatorColor: AppColors.lavender,
      height: 72,
      labelTextStyle: WidgetStateProperty.resolveWith((s) => TextStyle(
            fontFamily: family,
            fontSize: 12.5,
            fontWeight: s.contains(WidgetState.selected) ? FontWeight.w800 : FontWeight.w600,
            color: s.contains(WidgetState.selected) ? AppColors.purple : AppColors.inkSoft,
          )),
      iconTheme: WidgetStateProperty.resolveWith((s) =>
          IconThemeData(color: s.contains(WidgetState.selected) ? AppColors.purple : AppColors.inkSoft, size: 26)),
    ),
    snackBarTheme: SnackBarThemeData(
      behavior: SnackBarBehavior.floating,
      backgroundColor: AppColors.ink,
      contentTextStyle: const TextStyle(fontFamily: family, fontSize: 15, color: Colors.white),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
    ),
    pageTransitionsTheme: const PageTransitionsTheme(builders: {
      TargetPlatform.android: FadeForwardsPageTransitionsBuilder(),
    }),
  );
}
