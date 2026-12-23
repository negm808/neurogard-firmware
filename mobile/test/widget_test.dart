import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:memory_assistant/core/config/app_config.dart';
import 'package:memory_assistant/core/networking/api_exception.dart';
import 'package:memory_assistant/core/widgets/mic_orb.dart';
import 'package:memory_assistant/features/onboarding/onboarding_screens.dart' show parseConnectQr;

import 'support/fakes.dart';

void main() {
  group('Patient mode', () {
    testWidgets('home: RTL Arabic, big mic, four large tiles, greeting with patient name', (tester) async {
      await pumpApp(tester, api: FakeApi());
      expect(find.byType(MicOrb), findsOneWidget);
      for (final label in ['مين ده؟', 'مواعيد النهارده', 'ذكرياتي', 'مساعدة']) {
        expect(find.text(label), findsOneWidget);
      }
      expect(find.textContaining('حاج محمد'), findsOneWidget);
      final dir = Directionality.of(tester.element(find.byType(MicOrb)));
      expect(dir, TextDirection.rtl);
      // large touch targets (accessibility): tiles are at least 120 dp tall
      final tile = tester.getSize(find.ancestor(of: find.text('ذكرياتي'), matching: find.byType(InkWell)).first);
      expect(tile.height, greaterThanOrEqualTo(120));
      expect(tester.takeException(), isNull);
    });

    testWidgets('navigation: today reminders tile opens the list with real-shaped data', (tester) async {
      final api = FakeApi();
      await pumpApp(tester, api: api);
      await tester.tap(find.text('مواعيد النهارده'));
      await settle(tester);
      expect(find.text('معاد دوا الضغط'), findsOneWidget);
      expect(api.calls, contains('today'));
    });

    testWidgets('memories tile shows only verified memories', (tester) async {
      await pumpApp(tester, api: FakeApi());
      await tester.tap(find.text('ذكرياتي'));
      await settle(tester);
      expect(find.text('سارة بتزورك كل جمعة'), findsOneWidget);
      expect(find.text('رحلة إسكندرية'), findsNothing);
    });

    testWidgets('help asks for confirmation, then sends the alert', (tester) async {
      final api = FakeApi();
      await pumpApp(tester, api: api);
      await tester.tap(find.text('مساعدة'));
      await settle(tester, 4);
      expect(find.text('أكلم اللي بيراعيك؟'), findsOneWidget);
      expect(api.calls, isNot(contains('help')));
      await tester.tap(find.text('أيوه، ابعت'));
      await settle(tester);
      expect(api.calls, contains('help'));
      expect(find.textContaining('بعت تنبيه'), findsOneWidget);
    });

    testWidgets('recognition: unknown person is shown as unknown (never guessed)', (tester) async {
      await pumpApp(tester, api: FakeApi());
      await tester.tap(find.text('مين ده؟'));
      await settle(tester);
      await tester.tap(find.text('الكاميرا الخارجية'));
      await settle(tester);
      expect(find.text('مش عارف الشخص ده'), findsOneWidget);
    });
  });

  group('Caregiver mode', () {
    testWidgets('dashboard shows backend stats, status, upcoming and activity', (tester) async {
      await pumpApp(tester, api: FakeApi(), mode: AppMode.caregiver);
      await settle(tester);
      expect(find.text('حالة النظام'), findsOneWidget);
      expect(find.text('3'), findsOneWidget); // people
      expect(find.text('الأشخاص'), findsWidgets);
      expect(find.textContaining('الكاميرا: غير متصل'), findsOneWidget); // real camera state, not faked
      await tester.scrollUntilVisible(find.textContaining('تم التعرف على: سارة'), 300,
          scrollable: find.byType(Scrollable).first);
      expect(find.textContaining('تم التعرف على: سارة'), findsOneWidget);
    });

    testWidgets('bottom navigation switches between all five sections', (tester) async {
      await pumpApp(tester, api: FakeApi(), mode: AppMode.caregiver);
      await tester.tap(find.byIcon(Icons.groups_outlined));
      await settle(tester);
      expect(find.text('سارة'), findsWidgets);
      expect(find.text('بنتك'), findsOneWidget);
      await tester.tap(find.byIcon(Icons.auto_stories_outlined));
      await settle(tester);
      expect(find.text('رحلة إسكندرية'), findsOneWidget); // caregiver sees unverified too
      await tester.tap(find.byIcon(Icons.event_outlined));
      await settle(tester);
      expect(find.text('دوا الضغط'), findsOneWidget);
      await tester.tap(find.byIcon(Icons.more_horiz_rounded));
      await settle(tester);
      expect(find.text('الأجهزة'), findsOneWidget);
    });

    testWidgets('pronunciation editor: lists missing names and saves an entry', (tester) async {
      final api = FakeApi();
      await pumpApp(tester, api: api, mode: AppMode.caregiver);
      await tester.tap(find.byIcon(Icons.more_horiz_rounded));
      await settle(tester);
      await tester.tap(find.text('النطق (تشكيل)'));
      await settle(tester);
      expect(find.textContaining('أسامي لسه من غير تشكيل'), findsOneWidget);
      await tester.enterText(find.widgetWithText(TextField, 'الكلمة زي ما بتتكتب'), 'سارة');
      await tester.enterText(find.widgetWithText(TextField, 'نفس الكلمة بالتشكيل'), 'سَارَة');
      await tester.ensureVisible(find.text('حفظ'));
      await tester.tap(find.text('حفظ'));
      await settle(tester);
      expect(api.calls, contains('addPronunciation'));
      expect(find.text('سَارَة'), findsWidgets);
    });

    testWidgets('English locale renders LTR', (tester) async {
      await pumpApp(tester, api: FakeApi(), mode: AppMode.caregiver, lang: 'en');
      await settle(tester);
      expect(find.text('System status'), findsOneWidget);
      expect(Directionality.of(tester.element(find.text('System status'))), TextDirection.ltr);
    });
  });

  group('Connect by QR', () {
    test('parses the laptop QR into url + token', () {
      expect(parseConnectQr('memoryassistant://connect?url=http%3A%2F%2F192.168.1.3%3A8100&token=abc_DEF-123'),
          ('http://192.168.1.3:8100', 'abc_DEF-123'));
      expect(parseConnectQr('memoryassistant://connect?url=192.168.1.3&token=t'), ('http://192.168.1.3:8100', 't'));
    });
    test('rejects other QR codes', () {
      expect(parseConnectQr('https://example.com'), isNull);
      expect(parseConnectQr('memoryassistant://connect?url=http://192.168.1.3:8100'), isNull); // no token
      expect(parseConnectQr('memoryassistant://other?url=x&token=t'), isNull);
      expect(parseConnectQr('WIFI:S:home;P:secret;;'), isNull);
    });
    testWidgets('first run: welcome → connect screen offers QR scan and manual entry', (tester) async {
      await pumpApp(tester, api: FakeApi(), configured: false);
      await tester.tap(find.text('اتصال'));
      await settle(tester);
      expect(find.text('امسح الكود من اللاب'), findsOneWidget);
      expect(find.text('أو اكتبهم بنفسك'), findsOneWidget);
      expect(find.textContaining('BRACELET'), findsNothing);
      expect(tester.takeException(), isNull);
    });
  });

  group('Error and offline states', () {
    testWidgets('offline backend shows a clear Arabic message and retry', (tester) async {
      await pumpApp(tester, api: FakeApi(fail: const ApiException(ApiErrorKind.offline, 'connection refused')),
          mode: AppMode.caregiver);
      await settle(tester);
      expect(find.textContaining('مش قادر أوصل للجهاز الرئيسي'), findsWidgets);
      expect(find.text('حاول تاني'), findsWidgets);
    });

    testWidgets('wrong token shows the unauthorized message', (tester) async {
      await pumpApp(tester, api: FakeApi(fail: const ApiException(ApiErrorKind.unauthorized, 'Invalid', statusCode: 401)),
          mode: AppMode.caregiver);
      await settle(tester);
      expect(find.textContaining('رمز الدخول غلط'), findsWidgets);
    });
  });

  group('Responsive layouts (no overflow)', () {
    for (final size in const [Size(320, 568), Size(360, 640), Size(412, 915), Size(800, 1280)]) {
      testWidgets('patient + caregiver at ${size.width.toInt()}x${size.height.toInt()}', (tester) async {
        await pumpApp(tester, api: FakeApi(), size: size);
        expect(tester.takeException(), isNull);
        await pumpApp(tester, api: FakeApi(), mode: AppMode.caregiver, size: size);
        await settle(tester);
        expect(tester.takeException(), isNull);
      });
    }
  });
}
