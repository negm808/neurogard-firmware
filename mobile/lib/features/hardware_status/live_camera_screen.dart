import 'dart:async';
import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/data/providers.dart';
import '../../core/localization/strings.dart';
import '../../core/models/models.dart';
import '../../core/networking/api_client.dart';
import '../../core/theme/app_theme.dart';

class LiveCameraScreen extends ConsumerStatefulWidget {
  const LiveCameraScreen({super.key});
  @override
  ConsumerState<LiveCameraScreen> createState() => _LiveCameraScreenState();
}

class _LiveCameraScreenState extends ConsumerState<LiveCameraScreen> {
  HttpClient? _client;
  StreamSubscription<List<int>>? _sub;
  Uint8List? _frame;
  Recognition? _recognition;
  bool _running = false, _recognize = false, _recognizing = false;
  String? _error;
  Timer? _retry;
  DateTime _lastAnalysis = DateTime.fromMillisecondsSinceEpoch(0);

  @override
  void dispose() { _retry?.cancel(); _stop(); super.dispose(); }

  Future<void> _start() async {
    if (_running) return;
    setState(() { _running = true; _error = null; });
    await _connect();
  }

  Future<void> _connect() async {
    if (!_running || !mounted) return;
    try {
      final hw = await ref.read(apiClientProvider).hardware();
      final url = hw.cameraStreamUrl;
      if (url == null || url.isEmpty) throw StateError('Camera stream URL is not configured on backend');
      final uri = Uri.parse(url);
      final client = HttpClient()..connectionTimeout = const Duration(seconds: 6);
      _client = client;
      final req = await client.getUrl(uri);
      req.headers.set(HttpHeaders.acceptHeader, 'multipart/x-mixed-replace');
      final res = await req.close();
      if (res.statusCode != 200) throw HttpException('Camera returned HTTP ${res.statusCode}');
      if (!res.headers.contentType.toString().contains('multipart/x-mixed-replace')) throw const FormatException('Camera response is not MJPEG');
      if (mounted) setState(() => _error = null);
      final builder = BytesBuilder(copy: false);
      _sub = res.listen((chunk) {
        builder.add(chunk);
        _extractFrames(builder);
      }, onError: (Object e) => _failed(e), onDone: () => _failed(StateError('Camera stream ended')));
    } catch (e) { _failed(e); }
  }

  void _extractFrames(BytesBuilder builder) {
    var bytes = builder.takeBytes();
    while (true) {
      final text = latin1.decode(bytes, allowInvalid: true);
      final hdrEnd = text.indexOf('\r\n\r\n');
      if (hdrEnd < 0) break;
      final head = text.substring(0, hdrEnd);
      final lenLine = RegExp(r'content-length:\s*(\d+)', caseSensitive: false).firstMatch(head);
      final len = int.tryParse(lenLine?.group(1) ?? '');
      if (len == null) { final next = text.indexOf('\r\n', hdrEnd + 4); if (next < 0) break; bytes = bytes.sublist(next + 2); continue; }
      final start = hdrEnd + 4;
      if (bytes.length < start + len) break;
      final image = Uint8List.fromList(bytes.sublist(start, start + len));
      bytes = bytes.sublist(start + len);
      _onFrame(image);
    }
    builder.add(bytes);
  }

  void _onFrame(Uint8List image) {
    if (!mounted) return;
    setState(() => _frame = image);
    if (_recognize && !_recognizing && DateTime.now().difference(_lastAnalysis) >= const Duration(seconds: 1)) {
      _recognizing = true; _lastAnalysis = DateTime.now();
      ref.read(apiClientProvider).recognizePhoto(image, speak: false).then((r) { if (mounted) setState(() => _recognition = r); }).catchError((Object e) { if (mounted) setState(() => _error = 'Recognition: $e'); }).whenComplete(() => _recognizing = false);
    }
  }

  void _failed(Object e) {
    _sub?.cancel(); _sub = null; _client?.close(force: true); _client = null;
    if (!mounted || !_running) return;
    setState(() { _error = '$e'; _frame = null; _recognition = null; });
    _retry?.cancel(); _retry = Timer(const Duration(seconds: 3), _connect);
  }

  Future<void> _stop() async {
    _running = false; _retry?.cancel(); _retry = null;
    await _sub?.cancel(); _sub = null; _client?.close(force: true); _client = null;
  }

  String _recognitionLabel() {
    if (!_running || _error != null) return 'CAMERA_OFFLINE';
    final r = _recognition;
    if (r == null) return _recognizing ? 'PROCESSING' : '—';
    if (r.faces.isEmpty) return 'NO_FACE';
    if (r.best?.person != null) return 'KNOWN_PERSON: ${r.best!.person!.name}';
    if (r.faces.any((f) => f.status == 'ambiguous')) return 'AMBIGUOUS_MATCH';
    if (r.faces.any((f) => f.status == 'unknown')) return 'UNKNOWN_FACE';
    return 'PROCESSING';
  }

  @override
  Widget build(BuildContext context) => Scaffold(appBar: AppBar(title: Text(context.isArabic ? 'كاميرا مباشرة' : 'Live camera')),
    body: Column(children: [
      Expanded(child: Container(color: Colors.black, alignment: Alignment.center, child: _frame == null ? Text(_running ? (_error ?? (context.isArabic ? 'جار الاتصال…' : 'Connecting…')) : (context.isArabic ? 'البث متوقف' : 'Stream stopped'), style: const TextStyle(color: Colors.white)) : Stack(fit: StackFit.expand, children: [Image.memory(_frame!, gaplessPlayback: true, fit: BoxFit.contain), if (_recognize && _recognition != null) CustomPaint(painter: _FaceBoxPainter(_recognition!)), if (_recognize) Positioned(left: 8, right: 8, bottom: 8, child: Container(color: Colors.black54, padding: const EdgeInsets.all(8), child: Text(_recognitionLabel(), style: const TextStyle(color: Colors.white))))]))),
      if (_error != null) Padding(padding: const EdgeInsets.all(8), child: Text(_error!, maxLines: 2, overflow: TextOverflow.ellipsis, style: const TextStyle(color: AppColors.coral))),
      SwitchListTile(title: Text(context.isArabic ? 'تحليل الوجوه (عينة 1 إطار/ث)' : 'Face analysis (sample 1 frame/s)'), subtitle: Text(context.isArabic ? 'يعالج الإطار في الذاكرة ولا يحفظ الفيديو.' : 'Processes frames in memory; video is not saved.'), value: _recognize, onChanged: (v) => setState(() { _recognize = v; if (!v) _recognition = null; })),
      Padding(padding: const EdgeInsets.all(12), child: SizedBox(width: double.infinity, child: FilledButton.icon(onPressed: () async { if (_running) { await _stop(); setState(() { _running = false; _error = null; }); } else { await _start(); } }, icon: Icon(_running ? Icons.stop : Icons.play_arrow), label: Text(_running ? (context.isArabic ? 'إيقاف البث' : 'Stop stream') : (context.isArabic ? 'بدء البث' : 'Start stream'))))),
    ]));
}

class _FaceBoxPainter extends CustomPainter {
  _FaceBoxPainter(this.result);
  final Recognition result;
  @override
  void paint(Canvas canvas, Size size) {
    if (result.imageSize.length < 2 || result.imageSize[0] <= 0 || result.imageSize[1] <= 0) return;
    final iw = result.imageSize[0], ih = result.imageSize[1];
    final scale = (size.width / iw < size.height / ih) ? size.width / iw : size.height / ih;
    final dx = (size.width - iw * scale) / 2, dy = (size.height - ih * scale) / 2;
    for (final face in result.faces) {
      final raw = face.bbox;
      if (raw is! List || raw.length < 4) continue;
      final rect = Rect.fromLTRB(dx + (raw[0] as num) * scale, dy + (raw[1] as num) * scale, dx + (raw[2] as num) * scale, dy + (raw[3] as num) * scale);
      final paint = Paint()..color = face.status == 'known' ? Colors.greenAccent : Colors.orangeAccent;
      paint.style = PaintingStyle.stroke;
      paint.strokeWidth = 3;
      canvas.drawRect(rect, paint);
    }
  }
  @override
  bool shouldRepaint(covariant _FaceBoxPainter oldDelegate) => oldDelegate.result != result;
}
