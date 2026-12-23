import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../../core/config/app_config.dart';
import '../../core/localization/strings.dart';
import '../../core/networking/api_client.dart';
import '../../core/networking/api_exception.dart';
import '../../core/theme/app_theme.dart';
import '../../core/widgets/state_views.dart';
import '../../core/widgets/surfaces.dart';

/// App mark: a heart-shaped brain in the palette colours (drawn, no image asset needed).
class BrainHeartLogo extends StatelessWidget {
  const BrainHeartLogo({super.key, this.size = 120});
  final double size;

  @override
  Widget build(BuildContext context) {
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        gradient: const RadialGradient(center: Alignment(-0.3, -0.4), colors: [Colors.white, Color(0xFFEDE5FF)]),
        boxShadow: AppColors.softShadow(AppColors.purple, 1.2),
      ),
      child: Stack(alignment: Alignment.center, children: [
        Icon(Icons.favorite_rounded, size: size * 0.7, color: const Color(0xFFE9DFFF)),
        ShaderMask(
          shaderCallback: (r) => const LinearGradient(colors: [Color(0xFF8F6CF0), Color(0xFFF0789A)]).createShader(r),
          child: Icon(Icons.psychology_rounded, size: size * 0.5, color: Colors.white),
        ),
      ]),
    );
  }
}

class SplashScreen extends StatelessWidget {
  const SplashScreen({super.key});

  @override
  Widget build(BuildContext context) => Scaffold(
        body: SoftBackground(
          child: Center(
            child: TweenAnimationBuilder<double>(
              tween: Tween(begin: 0.85, end: 1),
              duration: const Duration(milliseconds: 900),
              curve: Curves.easeOutBack,
              builder: (_, v, child) => Transform.scale(scale: v, child: child),
              child: Column(mainAxisSize: MainAxisSize.min, children: [
                const BrainHeartLogo(size: 130),
                const SizedBox(height: 22),
                Text(context.tr('app_name'), style: Theme.of(context).textTheme.headlineMedium?.copyWith(color: AppColors.purpleDeep)),
              ]),
            ),
          ),
        ),
      );
}

class WelcomeScreen extends StatelessWidget {
  const WelcomeScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Scaffold(
      body: SoftBackground(
        child: SafeArea(
          child: LayoutBuilder(
            builder: (context, box) => SingleChildScrollView(
              padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 20),
              child: ConstrainedBox(
                constraints: BoxConstraints(minHeight: box.maxHeight - 40),
                child: Column(mainAxisAlignment: MainAxisAlignment.spaceBetween, children: [
                  const SizedBox(height: 12),
                  Column(children: [
                    const BrainHeartLogo(size: 140),
                    const SizedBox(height: 26),
                    Text(context.tr('app_name'), textAlign: TextAlign.center, style: t.displaySmall?.copyWith(color: AppColors.purpleDeep)),
                    const SizedBox(height: 8),
                    Text(context.tr('tagline'), textAlign: TextAlign.center, style: t.titleMedium?.copyWith(color: AppColors.inkSoft)),
                    const SizedBox(height: 28),
                    GlassCard(
                      child: Column(children: [
                        Row(mainAxisAlignment: MainAxisAlignment.spaceEvenly, children: const [
                          ClayIcon(icon: Icons.mic_rounded, colors: ClayPalette.blue),
                          ClayIcon(icon: Icons.groups_rounded, colors: ClayPalette.purple),
                          ClayIcon(icon: Icons.event_available_rounded, colors: ClayPalette.orange),
                          ClayIcon(icon: Icons.photo_camera_rounded, colors: ClayPalette.green),
                        ]),
                        const SizedBox(height: 16),
                        Text(context.tr('welcome_body'), textAlign: TextAlign.center, style: t.bodyLarge),
                      ]),
                    ),
                  ]),
                  const SizedBox(height: 28),
                  SizedBox(
                    width: double.infinity,
                    child: GradientButton(
                      label: context.tr('connect'),
                      icon: Icons.wifi_rounded,
                      onPressed: () => context.push('/connect'),
                    ),
                  ),
                ]),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class ConnectScreen extends ConsumerStatefulWidget {
  const ConnectScreen({super.key, this.fromSettings = false});
  final bool fromSettings;

  @override
  ConsumerState<ConnectScreen> createState() => _ConnectScreenState();
}

class _ConnectScreenState extends ConsumerState<ConnectScreen> {
  final _url = TextEditingController();
  final _token = TextEditingController();
  bool _busy = false, _hide = true;
  Object? _error;

  @override
  void initState() {
    super.initState();
    final c = ref.read(configProvider).value;
    _url.text = (c?.baseUrl ?? '').replaceFirst('http://', '');
    _token.text = c?.token ?? '';
  }

  @override
  void dispose() {
    _url.dispose();
    _token.dispose();
    super.dispose();
  }

  Future<void> _scan() async {
    final raw = await Navigator.of(context).push<String>(MaterialPageRoute(builder: (_) => const QrScanScreen()));
    if (raw == null || !mounted) return;
    final parsed = parseConnectQr(raw);
    if (parsed == null) {
      showSnack(context, context.tr('qr_invalid'));
      return;
    }
    setState(() {
      _url.text = parsed.$1.replaceFirst('http://', '');
      _token.text = parsed.$2;
    });
    await _connect();
  }

  Future<void> _connect() async {
    final url = AppConfig.normalizeBaseUrl(_url.text);
    final token = _token.text.trim();
    if (url.isEmpty || token.isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final probe = ApiClient(AppConfig(baseUrl: url, token: token));
      await probe.backendHealth();
      await probe.assistantHealth(); // admin-protected: proves the token is right
      final current = ref.read(configProvider).value ?? const AppConfig(baseUrl: '', token: '');
      await ref.read(configProvider.notifier).change((_) => current.copyWith(baseUrl: url, token: token));
      if (!mounted) return;
      showSnack(context, context.tr('connected_ok'));
      if (widget.fromSettings) {
        context.pop();
      } else {
        context.go('/mode');
      }
    } on ApiException catch (e) {
      setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final t = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: Text(context.tr('connection'))),
      extendBodyBehindAppBar: true,
      body: SoftBackground(
        child: SafeArea(
          child: SingleChildScrollView(
            padding: const EdgeInsets.fromLTRB(22, 12, 22, 28),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              const Center(child: ClayIcon(icon: Icons.laptop_chromebook_rounded, colors: ClayPalette.purple, size: 84)),
              const SizedBox(height: 18),
              Text(context.tr('connect_title'), textAlign: TextAlign.center, style: t.headlineSmall),
              const SizedBox(height: 8),
              Text(context.tr('connect_body'), textAlign: TextAlign.center, style: t.bodyMedium),
              const SizedBox(height: 22),
              GradientButton(label: context.tr('scan_qr'), icon: Icons.qr_code_scanner_rounded, busy: _busy, onPressed: _scan),
              const SizedBox(height: 10),
              Text(context.tr('scan_qr_hint'), textAlign: TextAlign.center, style: t.bodyMedium),
              const SizedBox(height: 18),
              Row(children: [
                const Expanded(child: Divider()),
                Padding(padding: const EdgeInsets.symmetric(horizontal: 12), child: Text(context.tr('or_manual'), style: t.bodyMedium)),
                const Expanded(child: Divider()),
              ]),
              const SizedBox(height: 14),
              GlassCard(
                child: Column(children: [
                  TextField(
                    controller: _url,
                    keyboardType: TextInputType.url,
                    textDirection: TextDirection.ltr,
                    autocorrect: false,
                    decoration: InputDecoration(labelText: context.tr('server_url'), prefixIcon: const Icon(Icons.dns_rounded)),
                  ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: _token,
                    obscureText: _hide,
                    textDirection: TextDirection.ltr,
                    autocorrect: false,
                    enableSuggestions: false,
                    decoration: InputDecoration(
                      labelText: context.tr('token'),
                      prefixIcon: const Icon(Icons.key_rounded),
                      suffixIcon: IconButton(
                        tooltip: 'show/hide',
                        onPressed: () => setState(() => _hide = !_hide),
                        icon: Icon(_hide ? Icons.visibility_rounded : Icons.visibility_off_rounded),
                      ),
                    ),
                  ),
                ]),
              ),
              if (_error != null) ...[
                const SizedBox(height: 14),
                Text(errorText(context, _error!), textAlign: TextAlign.center, style: t.bodyLarge?.copyWith(color: AppColors.coral)),
              ],
              const SizedBox(height: 22),
              GradientButton(label: context.tr('connect'), icon: Icons.link_rounded, busy: _busy, onPressed: _connect),
            ]),
          ),
        ),
      ),
    );
  }
}

/// Reads the QR made by scripts/connect_phone.py:
/// memoryassistant://connect?url=http://192.168.1.3:8100&token=...  → (normalized url, token)
(String, String)? parseConnectQr(String raw) {
  final uri = Uri.tryParse(raw.trim());
  if (uri == null || uri.scheme != 'memoryassistant' || uri.host != 'connect') return null;
  final url = AppConfig.normalizeBaseUrl(uri.queryParameters['url'] ?? '');
  final token = (uri.queryParameters['token'] ?? '').trim();
  final parsed = Uri.tryParse(url);
  if (token.isEmpty || parsed == null || parsed.host.isEmpty) return null;
  return (url, token);
}

/// Full-screen camera that returns the first QR text it sees.
class QrScanScreen extends StatefulWidget {
  const QrScanScreen({super.key});

  @override
  State<QrScanScreen> createState() => _QrScanScreenState();
}

class _QrScanScreenState extends State<QrScanScreen> {
  final _controller = MobileScannerController(formats: const [BarcodeFormat.qrCode]);
  bool _done = false;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: Colors.black,
      appBar: AppBar(
        title: Text(context.tr('scan_qr')),
        backgroundColor: Colors.black,
        foregroundColor: Colors.white,
      ),
      body: Stack(alignment: Alignment.center, children: [
        MobileScanner(
          controller: _controller,
          onDetect: (capture) {
            final value = capture.barcodes.map((b) => b.rawValue).whereType<String>().firstOrNull;
            if (_done || value == null) return;
            _done = true;
            Navigator.of(context).pop(value);
          },
          errorBuilder: (context, error) => Center(
            child: Padding(
              padding: const EdgeInsets.all(24),
              child: Text(context.tr('camera_denied'), textAlign: TextAlign.center,
                  style: const TextStyle(color: Colors.white, fontSize: 18)),
            ),
          ),
        ),
        IgnorePointer(
          child: Container(
            width: 250,
            height: 250,
            decoration: BoxDecoration(border: Border.all(color: Colors.white, width: 4), borderRadius: BorderRadius.circular(28)),
          ),
        ),
        Positioned(
          bottom: 48,
          left: 24,
          right: 24,
          child: Text(context.tr('scan_qr_hint'), textAlign: TextAlign.center,
              style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w600)),
        ),
      ]),
    );
  }
}

class ModeScreen extends ConsumerWidget {
  const ModeScreen({super.key});

  Future<void> _choose(BuildContext context, WidgetRef ref, AppMode mode) async {
    await ref.read(configProvider.notifier).change((c) => c.copyWith(mode: mode));
    if (context.mounted) context.go(mode == AppMode.caregiver ? '/caregiver' : '/patient');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final t = Theme.of(context).textTheme;
    Widget option(AppMode mode, IconData icon, List<Color> colors, String title, String desc) => Padding(
          padding: const EdgeInsets.only(bottom: 16),
          child: GlassCard(
            onTap: () => _choose(context, ref, mode),
            padding: const EdgeInsets.all(20),
            child: Row(children: [
              ClayIcon(icon: icon, colors: colors, size: 72),
              const SizedBox(width: 18),
              Expanded(
                child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                  Text(title, style: t.headlineSmall),
                  const SizedBox(height: 4),
                  Text(desc, style: t.bodyMedium),
                ]),
              ),
              const Icon(Icons.chevron_right_rounded, color: AppColors.inkSoft), // mirrors automatically in RTL
            ]),
          ),
        );
    return Scaffold(
      body: SoftBackground(
        child: SafeArea(
          child: ListView(padding: const EdgeInsets.all(22), children: [
            const SizedBox(height: 24),
            const Center(child: BrainHeartLogo(size: 96)),
            const SizedBox(height: 18),
            Text(context.tr('choose_mode'), textAlign: TextAlign.center, style: t.headlineSmall),
            const SizedBox(height: 26),
            option(AppMode.patient, Icons.elderly_rounded, ClayPalette.blue, context.tr('patient_mode'), context.tr('patient_mode_desc')),
            option(AppMode.caregiver, Icons.volunteer_activism_rounded, ClayPalette.purple, context.tr('caregiver_mode'),
                context.tr('caregiver_mode_desc')),
          ]),
        ),
      ),
    );
  }
}
