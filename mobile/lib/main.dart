import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/date_symbol_data_local.dart';
import 'package:material_ui/material_ui.dart';

import 'app.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await initializeDateFormatting('ar');
  await initializeDateFormatting('en');
  runApp(const ProviderScope(retry: noAutoRetry, child: MemoryAssistantApp()));
}

/// No silent automatic retries: show the error and a big "try again" button instead,
/// so an elderly user never stares at an endless spinner.
Duration? noAutoRetry(int retryCount, Object error) => null;
