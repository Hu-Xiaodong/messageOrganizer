import 'package:intl/intl.dart';

/// 日期分组键：按设备本地时区的自然日分组，而不是按 UTC。
String localDayKey(DateTime time) {
  final local = time.toLocal();
  return '${local.year}-${local.month.toString().padLeft(2, '0')}-'
      '${local.day.toString().padLeft(2, '0')}';
}

/// 原型里的分组标题：12 月 3 日。
String formatDayLabel(DateTime time) {
  final local = time.toLocal();
  return '${local.month} 月 ${local.day} 日';
}

String formatClock(DateTime time) {
  return DateFormat('HH:mm').format(time.toLocal());
}

/// 详情页用的完整时间：2026 年 12 月 7 日 10:32。
///
/// 列表里只显示时分是因为同一天的消息已经按日期分组了；
/// 详情页单独打开，没有分组标题，必须写全年月日。
String formatFullDateTime(DateTime time) {
  final local = time.toLocal();
  return '${local.year} 年 ${local.month} 月 ${local.day} 日 '
      '${DateFormat('HH:mm').format(local)}';
}

String formatSyncTime(DateTime time) {
  return DateFormat('HH:mm').format(time.toLocal());
}

String formatFileSize(int bytes) {
  if (bytes < 1024) return '$bytes B';
  if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KB';
  return '${(bytes / 1024 / 1024).toStringAsFixed(1)} MB';
}

/// 把消息按天分组。传入顺序决定组内顺序：
/// - 消息页先按时间倒序传入，组内就是倒序；
/// - 分类详情先按时间正序传入，组内就是正序。
List<({String key, String label, List<T> items})> groupByDay<T>(
  List<T> items,
  DateTime Function(T item) timeOf,
) {
  final groups = <({String key, String label, List<T> items})>[];
  for (final item in items) {
    final time = timeOf(item);
    final key = localDayKey(time);
    if (groups.isEmpty || groups.last.key != key) {
      groups.add((key: key, label: formatDayLabel(time), items: <T>[item]));
    } else {
      groups.last.items.add(item);
    }
  }
  return groups;
}
