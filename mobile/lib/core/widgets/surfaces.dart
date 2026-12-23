import 'dart:ui';

import 'package:material_ui/material_ui.dart';

import '../theme/app_theme.dart';

/// Soft pastel backdrop with two blurred colour "lights" for depth (cheap: static gradients).
class SoftBackground extends StatelessWidget {
  const SoftBackground({super.key, required this.child});
  final Widget child;

  @override
  Widget build(BuildContext context) {
    return DecoratedBox(
      decoration: const BoxDecoration(gradient: AppColors.backgroundGradient),
      child: Stack(children: [
        const Positioned(top: -120, right: -90, child: _Glow(size: 300, color: Color(0x33A98BFF))),
        const Positioned(bottom: -140, left: -110, child: _Glow(size: 340, color: Color(0x2E7DB4FF))),
        Positioned.fill(child: child),
      ]),
    );
  }
}

class _Glow extends StatelessWidget {
  const _Glow({required this.size, required this.color});
  final double size;
  final Color color;

  @override
  Widget build(BuildContext context) => IgnorePointer(
        child: Container(
          width: size,
          height: size,
          decoration: BoxDecoration(shape: BoxShape.circle, gradient: RadialGradient(colors: [color, color.withValues(alpha: 0)])),
        ),
      );
}

/// Frosted glass card (subtle glassmorphism + soft neumorphic shadow).
class GlassCard extends StatelessWidget {
  const GlassCard({super.key, required this.child, this.padding = const EdgeInsets.all(18), this.onTap, this.radius = AppRadius.card, this.tint});

  final Widget child;
  final EdgeInsetsGeometry padding;
  final VoidCallback? onTap;
  final double radius;
  final Color? tint;

  @override
  Widget build(BuildContext context) {
    final r = BorderRadius.circular(radius);
    return Container(
      decoration: BoxDecoration(borderRadius: r, boxShadow: AppColors.softShadow(tint ?? AppColors.purple, 0.8)),
      child: ClipRRect(
        borderRadius: r,
        child: BackdropFilter(
          filter: ImageFilter.blur(sigmaX: 14, sigmaY: 14),
          child: Material(
            color: Colors.white.withValues(alpha: 0.72),
            shape: RoundedRectangleBorder(
              borderRadius: r,
              side: BorderSide(color: Colors.white.withValues(alpha: 0.9), width: 1.2),
            ),
            child: InkWell(onTap: onTap, borderRadius: r, child: Padding(padding: padding, child: child)),
          ),
        ),
      ),
    );
  }
}

/// 3D "clay" icon: a rounded tile with a two-tone gradient, top highlight and drop shadow.
class ClayIcon extends StatelessWidget {
  const ClayIcon({super.key, required this.icon, required this.colors, this.size = 56, this.iconSize});

  final IconData icon;
  final List<Color> colors; // light → deep
  final double size;
  final double? iconSize;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        borderRadius: BorderRadius.circular(size * 0.34),
        gradient: LinearGradient(begin: Alignment.topLeft, end: Alignment.bottomRight, colors: colors),
        boxShadow: [
          BoxShadow(color: colors.last.withValues(alpha: 0.38), blurRadius: size * 0.35, offset: Offset(0, size * 0.16)),
        ],
      ),
      child: Stack(alignment: Alignment.center, children: [
        Positioned(
          top: size * 0.08,
          left: size * 0.14,
          right: size * 0.14,
          child: Container(
            height: size * 0.3,
            decoration: BoxDecoration(
              borderRadius: BorderRadius.circular(size),
              gradient: LinearGradient(
                begin: Alignment.topCenter,
                end: Alignment.bottomCenter,
                colors: [Colors.white.withValues(alpha: 0.55), Colors.white.withValues(alpha: 0)],
              ),
            ),
          ),
        ),
        Icon(icon, color: Colors.white, size: iconSize ?? size * 0.5, shadows: [
          Shadow(color: colors.last.withValues(alpha: 0.6), blurRadius: 6, offset: const Offset(0, 2)),
        ]),
      ]),
    );
  }
}

abstract final class ClayPalette {
  static const purple = [Color(0xFFB59BFF), Color(0xFF6C4BD8)];
  static const blue = [Color(0xFF9CC8FF), Color(0xFF4E86F5)];
  static const orange = [Color(0xFFFFD18A), Color(0xFFFF9838)];
  static const green = [Color(0xFF8EE8C3), Color(0xFF26A983)];
  static const pink = [Color(0xFFFFB0C6), Color(0xFFF0577E)];
  static const red = [Color(0xFFFF9EA6), Color(0xFFE5394B)];
  static const teal = [Color(0xFF8FE3EE), Color(0xFF1FA3B8)];
}

class StatusPill extends StatelessWidget {
  const StatusPill({super.key, required this.label, required this.color, this.icon});
  final String label;
  final Color color;
  final IconData? icon;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 6),
      decoration: BoxDecoration(color: color.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(40)),
      child: Row(mainAxisSize: MainAxisSize.min, children: [
        if (icon != null) Icon(icon, size: 16, color: color) else Container(width: 9, height: 9, decoration: BoxDecoration(color: color, shape: BoxShape.circle)),
        const SizedBox(width: 6),
        Flexible(
          child: Text(label,
              overflow: TextOverflow.ellipsis,
              style: TextStyle(color: color, fontWeight: FontWeight.w800, fontSize: 13)),
        ),
      ]),
    );
  }
}

class SectionTitle extends StatelessWidget {
  const SectionTitle(this.text, {super.key, this.trailing});
  final String text;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.fromLTRB(4, 18, 4, 10),
        child: Row(children: [
          Expanded(child: Text(text, style: Theme.of(context).textTheme.titleLarge)),
          ?trailing,
        ]),
      );
}

/// Primary gradient button (big, rounded, high contrast).
class GradientButton extends StatelessWidget {
  const GradientButton({super.key, required this.label, required this.onPressed, this.icon, this.busy = false});
  final String label;
  final VoidCallback? onPressed;
  final IconData? icon;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    final enabled = onPressed != null && !busy;
    return Semantics(
      button: true,
      enabled: enabled,
      label: label,
      child: AnimatedOpacity(
        duration: const Duration(milliseconds: 200),
        opacity: enabled ? 1 : 0.6,
        child: Container(
          decoration: BoxDecoration(
            gradient: AppColors.primaryGradient,
            borderRadius: BorderRadius.circular(AppRadius.button),
            boxShadow: [BoxShadow(color: AppColors.purple.withValues(alpha: 0.35), blurRadius: 18, offset: const Offset(0, 8))],
          ),
          child: Material(
            color: Colors.transparent,
            child: InkWell(
              borderRadius: BorderRadius.circular(AppRadius.button),
              onTap: enabled ? onPressed : null,
              child: ConstrainedBox(
                constraints: const BoxConstraints(minHeight: 58),
                child: Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 22, vertical: 12),
                  child: Row(mainAxisAlignment: MainAxisAlignment.center, mainAxisSize: MainAxisSize.min, children: [
                    if (busy)
                      const SizedBox(width: 22, height: 22, child: CircularProgressIndicator(strokeWidth: 2.6, color: Colors.white))
                    else if (icon != null)
                      Icon(icon, color: Colors.white),
                    if (busy || icon != null) const SizedBox(width: 10),
                    Flexible(
                      child: Text(label,
                          textAlign: TextAlign.center,
                          style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w800)),
                    ),
                  ]),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
