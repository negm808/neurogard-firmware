import 'dart:math' as math;

import 'package:material_ui/material_ui.dart';

import '../theme/app_theme.dart';

enum MicState { idle, recording, processing, speaking }

/// The big central microphone: a glossy 3D orb with a breathing glow. While recording the
/// glow follows the live microphone level; while processing a ring spins; while speaking it
/// pulses gently. One AnimationController, painted with gradients only (cheap on low-end phones).
class MicOrb extends StatefulWidget {
  const MicOrb({super.key, required this.state, required this.onTap, this.level = 0, this.size = 220, this.semanticLabel});

  final MicState state;
  final VoidCallback? onTap;
  final double level; // 0..1 live microphone amplitude
  final double size;
  final String? semanticLabel;

  @override
  State<MicOrb> createState() => _MicOrbState();
}

class _MicOrbState extends State<MicOrb> with SingleTickerProviderStateMixin {
  late final AnimationController _c = AnimationController(vsync: this, duration: const Duration(milliseconds: 2400))..repeat();

  @override
  void dispose() {
    _c.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final s = widget.size;
    final recording = widget.state == MicState.recording;
    final colors = recording
        ? const [Color(0xFFFF9EB1), Color(0xFFF04F72), Color(0xFFC72C56)]
        : const [Color(0xFF8FC1FF), Color(0xFF5A7CFF), Color(0xFF5B3FD6)];
    final icon = switch (widget.state) {
      MicState.recording => Icons.stop_rounded,
      MicState.processing => Icons.hourglass_top_rounded,
      MicState.speaking => Icons.volume_up_rounded,
      MicState.idle => Icons.mic_rounded,
    };
    return Semantics(
      button: true,
      label: widget.semanticLabel,
      child: GestureDetector(
        onTap: widget.onTap,
        child: AnimatedBuilder(
          animation: _c,
          builder: (context, _) {
            final t = _c.value;
            final breathe = 0.5 + 0.5 * math.sin(t * 2 * math.pi);
            final live = recording ? widget.level.clamp(0.0, 1.0) : 0.0;
            final glow = recording ? 0.35 + 0.65 * live : (widget.state == MicState.speaking ? 0.4 + 0.4 * breathe : 0.25 + 0.25 * breathe);
            return SizedBox(
              width: s * 1.35,
              height: s * 1.35,
              child: Stack(alignment: Alignment.center, children: [
                // outer halo rings
                for (final k in [1.32, 1.17])
                  Container(
                    width: s * (k + 0.04 * glow),
                    height: s * (k + 0.04 * glow),
                    decoration: BoxDecoration(
                      shape: BoxShape.circle,
                      color: colors[1].withValues(alpha: (k > 1.2 ? 0.08 : 0.14) * (0.6 + glow)),
                    ),
                  ),
                if (widget.state == MicState.processing)
                  Transform.rotate(
                    angle: t * 2 * math.pi,
                    child: SizedBox(
                      width: s * 1.1,
                      height: s * 1.1,
                      child: CircularProgressIndicator(strokeWidth: 5, color: AppColors.purple.withValues(alpha: 0.8), value: 0.28),
                    ),
                  ),
                // the orb
                Container(
                  width: s,
                  height: s,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    gradient: RadialGradient(center: const Alignment(-0.35, -0.45), radius: 1.0, colors: colors),
                    boxShadow: [
                      BoxShadow(color: colors[1].withValues(alpha: 0.35 + 0.3 * glow), blurRadius: 40 + 30 * glow, offset: const Offset(0, 18)),
                      const BoxShadow(color: Colors.white, blurRadius: 18, spreadRadius: -6, offset: Offset(-6, -8)),
                    ],
                  ),
                  child: Stack(alignment: Alignment.center, children: [
                    // glossy highlight
                    Positioned(
                      top: s * 0.1,
                      left: s * 0.2,
                      child: Container(
                        width: s * 0.42,
                        height: s * 0.22,
                        decoration: BoxDecoration(
                          borderRadius: BorderRadius.circular(s),
                          gradient: LinearGradient(
                            begin: Alignment.topCenter,
                            end: Alignment.bottomCenter,
                            colors: [Colors.white.withValues(alpha: 0.6), Colors.white.withValues(alpha: 0)],
                          ),
                        ),
                      ),
                    ),
                    Icon(icon, size: s * 0.38, color: Colors.white, shadows: [
                      Shadow(color: colors.last.withValues(alpha: 0.7), blurRadius: 12, offset: const Offset(0, 4)),
                    ]),
                  ]),
                ),
              ]),
            );
          },
        ),
      ),
    );
  }
}

/// Live level bars shown while recording (driven by the recorder amplitude stream).
class LevelBars extends StatelessWidget {
  const LevelBars({super.key, required this.level, this.color = AppColors.purple});
  final double level;
  final Color color;

  @override
  Widget build(BuildContext context) {
    const weights = [0.35, 0.6, 0.85, 1.0, 0.75, 0.5, 0.9, 0.65, 0.4];
    return SizedBox(
      height: 44,
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          for (final w in weights)
            AnimatedContainer(
              duration: const Duration(milliseconds: 120),
              margin: const EdgeInsets.symmetric(horizontal: 3),
              width: 6,
              height: 8 + 36 * (level.clamp(0.0, 1.0) * w),
              decoration: BoxDecoration(color: color.withValues(alpha: 0.75), borderRadius: BorderRadius.circular(6)),
            ),
        ],
      ),
    );
  }
}
