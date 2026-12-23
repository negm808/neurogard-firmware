import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../localization/strings.dart';
import '../networking/api_exception.dart';
import '../theme/app_theme.dart';
import 'surfaces.dart';

String errorText(BuildContext context, Object error) {
  if (error is ApiException) {
    return switch (error.kind) {
      ApiErrorKind.offline => context.tr('offline'),
      ApiErrorKind.timeout => context.tr('timeout'),
      ApiErrorKind.unauthorized => context.tr('unauthorized'),
      ApiErrorKind.unavailable => '${context.tr('unavailable')}${error.message.isNotEmpty ? '\n${error.message}' : ''}',
      ApiErrorKind.validation || ApiErrorKind.notFound => error.message.isNotEmpty ? error.message : context.tr('error_generic'),
      _ => context.tr('error_generic'),
    };
  }
  return context.tr('error_generic');
}

class LoadingView extends StatelessWidget {
  const LoadingView({super.key, this.label});
  final String? label;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            const SizedBox(width: 44, height: 44, child: CircularProgressIndicator(strokeWidth: 4, color: AppColors.purple)),
            if (label != null) ...[const SizedBox(height: 16), Text(label!, style: Theme.of(context).textTheme.titleMedium)],
          ]),
        ),
      );
}

class ErrorView extends StatelessWidget {
  const ErrorView({super.key, required this.error, this.onRetry});
  final Object error;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final offline = error is ApiException && (error as ApiException).kind == ApiErrorKind.offline;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: GlassCard(
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            ClayIcon(icon: offline ? Icons.wifi_off_rounded : Icons.error_outline_rounded, colors: offline ? ClayPalette.orange : ClayPalette.red),
            const SizedBox(height: 14),
            Text(errorText(context, error), textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
            if (onRetry != null) ...[
              const SizedBox(height: 16),
              OutlinedButton.icon(onPressed: onRetry, icon: const Icon(Icons.refresh_rounded), label: Text(context.tr('retry'))),
            ],
          ]),
        ),
      ),
    );
  }
}

class EmptyView extends StatelessWidget {
  const EmptyView({super.key, required this.message, this.icon = Icons.inbox_rounded, this.action});
  final String message;
  final IconData icon;
  final Widget? action;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(28),
          child: Column(mainAxisSize: MainAxisSize.min, children: [
            ClayIcon(icon: icon, colors: ClayPalette.purple, size: 72),
            const SizedBox(height: 18),
            Text(message, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
            if (action != null) ...[const SizedBox(height: 18), action!],
          ]),
        ),
      );
}

/// Renders loading / error / empty / data for any AsyncValue (required states on every screen).
class AsyncSection<T> extends StatelessWidget {
  const AsyncSection({super.key, required this.value, required this.data, this.onRetry, this.isEmpty, this.empty, this.loadingLabel});

  final AsyncValue<T> value;
  final Widget Function(T data) data;
  final VoidCallback? onRetry;
  final bool Function(T data)? isEmpty;
  final Widget? empty;
  final String? loadingLabel;

  @override
  Widget build(BuildContext context) {
    return value.when(
      skipLoadingOnRefresh: true,
      data: (d) => (isEmpty?.call(d) ?? false) && empty != null ? empty! : data(d),
      error: (e, _) => ErrorView(error: e, onRetry: onRetry),
      loading: () => LoadingView(label: loadingLabel),
    );
  }
}

void showSnack(BuildContext context, String text) {
  ScaffoldMessenger.of(context)
    ..hideCurrentSnackBar()
    ..showSnackBar(SnackBar(content: Text(text)));
}

Future<bool> confirmDialog(BuildContext context, {required String title, required String body, required String confirm, bool danger = false}) async {
  final ok = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(26)),
      title: Text(title, style: Theme.of(ctx).textTheme.titleLarge),
      content: Text(body, style: Theme.of(ctx).textTheme.bodyLarge),
      actionsPadding: const EdgeInsets.fromLTRB(16, 0, 16, 16),
      actions: [
        TextButton(onPressed: () => Navigator.pop(ctx, false), child: Text(ctx.tr('cancel'))),
        FilledButton(
          style: danger ? FilledButton.styleFrom(backgroundColor: AppColors.coral) : null,
          onPressed: () => Navigator.pop(ctx, true),
          child: Text(confirm),
        ),
      ],
    ),
  );
  return ok ?? false;
}
