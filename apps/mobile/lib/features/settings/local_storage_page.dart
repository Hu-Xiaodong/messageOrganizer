import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../../core/database/library_location.dart';
import '../../core/theme/app_tokens.dart';
import '../../shared/utils/formatters.dart';
import '../../shared/widgets/settings_sub_header.dart';
import '../library/data/backup_service.dart';
import '../library/data/library_migration_service.dart';
import '../library/data/restore_service.dart';
import '../library/library_providers.dart';
import 'local_storage_controller.dart';

/// 本地存储页。
///
/// 对照原型“设置 → 本地存储”：
/// - 当前资料库位置与大小；
/// - 更改位置（目录迁移）；
/// - 自动下载附件开关；
/// - 立即下载全部；
/// - 备份到本地文件 / 从备份恢复；
/// - 上次备份时间与“本机新增内容只能靠备份”的提示。
class LocalStoragePage extends ConsumerStatefulWidget {
  const LocalStoragePage({super.key});

  @override
  ConsumerState<LocalStoragePage> createState() => _LocalStoragePageState();
}

class _LocalStoragePageState extends ConsumerState<LocalStoragePage> {
  bool _reminderChecked = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      _maybeShowRetentionReminder();
    });
  }

  @override
  Widget build(BuildContext context) {
    final statsAsync = ref.watch(libraryStatsProvider);
    final autoDownload = ref.watch(autoDownloadProvider).valueOrNull ?? true;
    final lastBackup = ref.watch(lastBackupAtProvider).valueOrNull;
    final action = ref.watch(localStorageControllerProvider);
    final download = ref.watch(attachmentDownloadControllerProvider);
    final width = MediaQuery.sizeOf(context).width;
    final gutter = AppTokens.gutter(width);

    return Scaffold(
      backgroundColor: AppTokens.paper,
      body: SafeArea(
        bottom: false,
        child: ListView(
          padding: EdgeInsets.zero,
          children: [
            const SettingsSubHeader(title: '本地存储', backLabel: '设置'),
            if (action.isBusy)
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 20),
                child: LinearProgressIndicator(minHeight: 2),
              ),
            Padding(
              padding: EdgeInsets.fromLTRB(gutter, 14, gutter, 24),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  // 当前资料库：原型把“位置 + 路径 + 说明”放在一张白卡里。
                  _Card(
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 16, 16, 14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('当前资料库', style: AppTokens.topicTitle),
                            const SizedBox(height: 2),
                            statsAsync.when(
                              data: (stats) => Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text('App 默认目录', style: AppTokens.caption),
                                  const SizedBox(height: 8),
                                  const Text('新增内容默认保存到本机。',
                                      style: TextStyle(
                                        fontSize: 13,
                                        color: AppTokens.ink,
                                        height: 1.5,
                                      )),
                                  const SizedBox(height: 10),
                                  Wrap(
                                    spacing: 8,
                                    runSpacing: 6,
                                    children: [
                                      _StatChip(
                                        label: '消息',
                                        value: '${stats.messageCount}',
                                      ),
                                      _StatChip(
                                        label: '附件',
                                        value: '${stats.attachmentCount}',
                                      ),
                                      _StatChip(
                                        label: '占用',
                                        value: formatFileSize(stats.totalBytes),
                                      ),
                                    ],
                                  ),
                                  const SizedBox(height: 10),
                                  Text(
                                    stats.rootPath,
                                    style: AppTokens.caption,
                                  ),
                                ],
                              ),
                              loading: () => const Text(
                                '正在读取资料库…',
                                style: AppTokens.caption,
                              ),
                              error: (_, _) => const Text(
                                '资料库读取失败',
                                style: TextStyle(
                                  fontSize: 12,
                                  color: AppTokens.danger,
                                ),
                              ),
                            ),
                          ],
                        ),
                      ),
                      const Divider(
                        height: 1,
                        color: AppTokens.separator,
                        indent: 16,
                        endIndent: 16,
                      ),
                      // 更改位置：原型是一行“标签 + 下拉外观”。
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 14),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text('更改位置', style: AppTokens.caption),
                            const SizedBox(height: 6),
                            InkWell(
                              onTap: action.isBusy ? null : _chooseLocation,
                              borderRadius: BorderRadius.circular(
                                AppTokens.radiusControl,
                              ),
                              child: Container(
                                height: 40,
                                padding: const EdgeInsets.symmetric(horizontal: 10),
                                decoration: BoxDecoration(
                                  color: AppTokens.surface,
                                  border: Border.all(color: AppTokens.separator),
                                  borderRadius: BorderRadius.circular(
                                    AppTokens.radiusControl,
                                  ),
                                ),
                                child: Row(
                                  children: [
                                    const Expanded(
                                      child: Text(
                                        'App 默认目录',
                                        style: TextStyle(
                                          fontSize: 13,
                                          color: AppTokens.ink,
                                        ),
                                      ),
                                    ),
                                    const Icon(
                                      Icons.expand_more_rounded,
                                      size: 18,
                                      color: AppTokens.secondary,
                                    ),
                                  ],
                                ),
                              ),
                            ),
                            const SizedBox(height: 8),
                            const Text(
                              '迁移包含原消息、附件和归类状态。',
                              style: AppTokens.caption,
                            ),
                            const SizedBox(height: 10),
                            _PrimaryButton(
                              label: action.isBusy ? '迁移中…' : '迁移资料库',
                              onPressed: action.isBusy ? null : _chooseLocation,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  // 自动下载：原型是一行标题 + 副标题 + 右侧绿色开关。
                  _Card(
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
                        child: Row(
                          children: [
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  const Text(
                                    '自动下载附件',
                                    style: TextStyle(
                                      fontSize: 13,
                                      fontWeight: FontWeight.w600,
                                      color: AppTokens.ink,
                                    ),
                                  ),
                                  const SizedBox(height: 2),
                                  Text(
                                    autoDownload
                                        ? 'App 启动后自动把云端附件保存到当前目录'
                                        : '已关闭：云端附件最多保存 14 天，过期后无法找回',
                                    style: AppTokens.caption,
                                  ),
                                ],
                              ),
                            ),
                            Switch(
                              value: autoDownload,
                              onChanged: action.isBusy
                                  ? null
                                  : (value) => _toggleAutoDownload(value),
                              activeThumbColor: AppTokens.onAccent,
                              activeTrackColor: AppTokens.green,
                            ),
                          ],
                        ),
                      ),
                      const Divider(
                        height: 1,
                        color: AppTokens.separator,
                        indent: 16,
                        endIndent: 16,
                      ),
                      // 立即下载全部。
                      InkWell(
                        onTap: action.isBusy || download.isDownloading
                            ? null
                            : _downloadAll,
                        child: Padding(
                          padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
                          child: Row(
                            children: [
                              Expanded(
                                child: Column(
                                  crossAxisAlignment: CrossAxisAlignment.start,
                                  children: [
                                    const Text(
                                      '立即下载全部',
                                      style: TextStyle(
                                        fontSize: 13,
                                        fontWeight: FontWeight.w600,
                                        color: AppTokens.accent,
                                      ),
                                    ),
                                    const SizedBox(height: 2),
                                    Text(
                                      download.isDownloading
                                          ? '正在保存 ${download.total} 个附件…'
                                          : statsAsync.valueOrNull == null
                                              ? '把云端未保存的附件下载到本机'
                                              : '云端还有 ${statsAsync.value!.pendingAttachmentCount} 个附件未保存',
                                      style: AppTokens.caption,
                                    ),
                                  ],
                                ),
                              ),
                              if (download.isDownloading)
                                const SizedBox(
                                  width: 18,
                                  height: 18,
                                  child: CircularProgressIndicator(strokeWidth: 2),
                                )
                              else
                                const Icon(
                                  Icons.chevron_right_rounded,
                                  size: 18,
                                  color: AppTokens.secondary,
                                ),
                            ],
                          ),
                        ),
                      ),
                      if (download.error != null)
                        Padding(
                          padding: const EdgeInsets.fromLTRB(16, 0, 16, 12),
                          child: Text(
                            download.error!,
                            style: const TextStyle(
                              fontSize: 12,
                              color: AppTokens.danger,
                            ),
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  // 备份与恢复。
                  _Card(
                    children: [
                      Padding(
                        padding: const EdgeInsets.fromLTRB(16, 14, 16, 4),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            const Text(
                              '备份与恢复',
                              style: TextStyle(
                                fontSize: 13,
                                fontWeight: FontWeight.w600,
                                color: AppTokens.ink,
                              ),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              lastBackup == null
                                  ? '尚未备份'
                                  : '上次备份：${DateFormat('yyyy-MM-dd HH:mm').format(lastBackup.toLocal())}',
                              style: AppTokens.caption,
                            ),
                            const SizedBox(height: 10),
                            Wrap(
                              spacing: 8,
                              runSpacing: 8,
                              children: [
                                _PrimaryButton(
                                  label: '备份到本地文件',
                                  onPressed: action.isBusy ? null : _backup,
                                ),
                                _SecondaryButton(
                                  label: '从备份恢复',
                                  onPressed: action.isBusy ? null : _restore,
                                ),
                              ],
                            ),
                            const SizedBox(height: 10),
                            const Text(
                              '微信消息可从云端恢复；本机新增内容只能靠备份，请妥善保管备份文件。',
                              style: AppTokens.caption,
                            ),
                            const SizedBox(height: 12),
                          ],
                        ),
                      ),
                    ],
                  ),
                  const SizedBox(height: 12),
                  // 附件保留期说明。
                  _Card(
                    children: [
                      Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: const [
                            Text(
                              '附件保留期',
                              style: TextStyle(
                                fontSize: 13,
                                fontWeight: FontWeight.w600,
                                color: AppTokens.ink,
                              ),
                            ),
                            SizedBox(height: 4),
                            Text(
                              '云端保留 14 天，之后进入 7 天清理期。第 14–21 天仍可下载；第 21 天后显示“已过期”。已保存到本机的文件不受影响。',
                              style: AppTokens.caption,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _toggleAutoDownload(bool value) async {
    if (!value) {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('关闭自动下载？'),
          content: const Text(
            '关闭后，新附件不会自动保存到本机。\n'
            '云端只保留 14 天，过期后无法再下载；你仍可在消息里手动保存单个附件。',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(context).pop(false),
              child: const Text('保持开启'),
            ),
            FilledButton(
              onPressed: () => Navigator.of(context).pop(true),
              child: const Text('关闭'),
            ),
          ],
        ),
      );
      if (confirmed != true) return;
    }

    await ref.read(messageRepositoryProvider).setAutoDownload(value);
    if (!mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(value ? '已开启自动下载附件' : '已关闭自动下载附件')),
    );
  }

  Future<void> _downloadAll() async {
    final summary = await ref
        .read(attachmentDownloadControllerProvider.notifier)
        .downloadAll();
    if (!mounted || summary == null) return;
    ref.invalidate(libraryStatsProvider);

    final message = summary.total == 0
        ? '云端没有待保存的附件'
        : summary.failed == 0
            ? '已保存 ${summary.saved} 个附件'
            : '已保存 ${summary.saved} 个，${summary.failed} 个失败';
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _chooseLocation() async {
    final service = ref.read(migrationServiceProvider);
    final candidates = await service.candidates();
    if (!mounted) return;

    final selected = await showModalBottomSheet<MigrationCandidate>(
      context: context,
      showDragHandle: true,
      builder: (context) {
        return SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Padding(
                padding: EdgeInsets.only(bottom: 8),
                child: Text(
                  '选择资料库位置',
                  style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600),
                ),
              ),
              for (final candidate in candidates)
                ListTile(
                  leading: Icon(
                    candidate.path == LibraryLocation.rootPath
                        ? Icons.check_circle
                        : Icons.folder_outlined,
                  ),
                  title: Text(candidate.label),
                  subtitle: Text('${candidate.path}\n${candidate.hint ?? ''}'),
                  isThreeLine: true,
                  enabled: candidate.path != LibraryLocation.rootPath,
                  onTap: () => Navigator.of(context).pop(candidate),
                ),
              const SizedBox(height: 8),
            ],
          ),
        );
      },
    );
    if (selected == null || !mounted) return;

    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('迁移资料库？'),
        content: Text(
          '将把数据库与附件复制到：\n${selected.path}\n\n'
          '复制完成并校验通过后才会切换；失败会自动保留原资料库。',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('开始迁移'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    final result = await _runWithProgress(
      () => ref.read(localStorageControllerProvider.notifier).migrateTo(selected.path),
    );
    if (!mounted) return;
    final state = ref.read(localStorageControllerProvider);
    if (result != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text('迁移完成：${result.targetPath}')),
      );
    } else {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(state.error ?? '迁移失败，原资料库未改动')),
      );
    }
    ref.read(localStorageControllerProvider.notifier).clearFeedback();
  }

  Future<void> _backup() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('备份到本地文件'),
        content: const Text(
          '备份会包含数据库和已保存到本机的附件，并生成一个 .mobak 文件。\n'
          '下一步会让你选择保存位置。',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('开始备份'),
          ),
        ],
      ),
    );
    if (confirmed != true || !mounted) return;

    await _runWithProgress(
      () => ref.read(localStorageControllerProvider.notifier).backup(),
    );
    if (!mounted) return;
    final state = ref.read(localStorageControllerProvider);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(state.message ?? state.error ?? '备份未完成')),
    );
    ref.read(localStorageControllerProvider.notifier).clearFeedback();
  }

  Future<void> _restore() async {
    const typeGroup = XTypeGroup(label: '个人文档助手备份', extensions: ['mobak']);
    final file = await openFile(acceptedTypeGroups: const [typeGroup]);
    if (file == null || !mounted) return;

    BackupBundle? bundle;
    try {
      bundle = await _runWithProgress(
        () => ref.read(restoreServiceProvider).inspect(file.path),
      );
    } catch (error) {
      if (!mounted) return;
      final message = error is BackupException ? error.message : '备份文件校验失败';
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(message)));
      return;
    }
    if (bundle == null || !mounted) return;

    final repository = ref.read(messageRepositoryProvider);
    final isEmpty = await repository.countMessages() == 0;
    if (!mounted) return;
    final checkedBundle = bundle;

    String? mode;
    if (isEmpty) {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('恢复备份？'),
          content: Text(
            '当前资料库为空，将直接写入这份备份。\n'
            '备份包含 ${checkedBundle.manifest.messageCount} 条消息、'
            '${checkedBundle.manifest.attachmentCount} 个附件。',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(context).pop(false),
              child: const Text('取消'),
            ),
            FilledButton(
              onPressed: () => Navigator.of(context).pop(true),
              child: const Text('开始恢复'),
            ),
          ],
        ),
      );
      if (confirmed != true) return;
    } else {
      mode = await showDialog<String>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('当前资料库已有内容'),
          content: const Text(
            '请选择恢复方式：\n\n'
            '合并：保留现有数据，按消息 ID 去重，备份内容优先。\n'
            '覆盖：清空当前资料库，恢复成备份中的状态。',
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(context).pop(),
              child: const Text('取消'),
            ),
            TextButton(
              onPressed: () => Navigator.of(context).pop('merge'),
              child: const Text('合并'),
            ),
            FilledButton(
              onPressed: () => Navigator.of(context).pop('overwrite'),
              child: const Text('覆盖'),
            ),
          ],
        ),
      );
      if (mode == null) return;
    }

    await _runWithProgress(
      () => ref
          .read(localStorageControllerProvider.notifier)
          .restore(bundle: checkedBundle, mode: mode, pickedPath: file.path),
    );
    if (!mounted) return;
    final state = ref.read(localStorageControllerProvider);
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(state.message ?? state.error ?? '恢复未完成')),
    );
    ref.read(localStorageControllerProvider.notifier).clearFeedback();
    ref.invalidate(libraryStatsProvider);
  }

  /// 显示不可关闭的进度弹窗，并等待动作完成。
  Future<T?> _runWithProgress<T>(Future<T> Function() action) async {
    if (!mounted) return null;
    showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (context) => const AlertDialog(
        content: Row(
          children: [
            SizedBox(
              width: 22,
              height: 22,
              child: CircularProgressIndicator(strokeWidth: 2),
            ),
            SizedBox(width: 14),
            Expanded(child: Text('处理中，请勿退出…')),
          ],
        ),
      ),
    );

    try {
      return await action();
    } finally {
      if (mounted) {
        Navigator.of(context, rootNavigator: true).pop();
      }
    }
  }

  /// 进入本地存储页时，对“3 天内过期且自动下载关闭”的情况弹窗提醒。
  /// 同一个剩余天数的提醒 24 小时内只弹一次，避免每次进页面都打扰。
  Future<void> _maybeShowRetentionReminder() async {
    if (_reminderChecked) return;
    _reminderChecked = true;

    final repository = ref.read(messageRepositoryProvider);
    if (await repository.isAutoDownloadEnabled()) return;

    final pending = await repository.pendingAttachments();
    final now = DateTime.now().toUtc();
    int? nearest;
    for (final attachment in pending) {
      final raw = attachment.cloudExpiresAt;
      if (raw == null) continue;
      final expiry = DateTime.tryParse(raw);
      if (expiry == null) continue;
      final days = expiry.difference(now).inHours ~/ 24;
      if (days < 1 || days > 3) continue;
      if (nearest == null || days < nearest) {
        nearest = days;
      }
    }
    if (nearest == null) return;

    final key = 'left_$nearest';
    final last = await repository.readReminderAt(key);
    if (last != null && now.difference(last).inHours < 24) return;
    await repository.saveReminderAt(key, now);
    if (!mounted) return;

    final downloadNow = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('附件即将过期'),
        content: Text(
          '有微信附件将在 $nearest 天内被云端清理，'
          '而自动下载已关闭。\n\n现在保存到本机吗？',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('稍后'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('立即下载全部'),
          ),
        ],
      ),
    );
    if (downloadNow == true) {
      await _downloadAll();
    }
  }
}

class _Card extends StatelessWidget {
  const _Card({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Column(children: children),
    );
  }
}

/// 主按钮：原型 .confirm —— 深靛蓝底、白色字、9 圆角、高 36。
class _PrimaryButton extends StatelessWidget {
  const _PrimaryButton({required this.label, required this.onPressed});

  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 36,
      child: FilledButton(
        onPressed: onPressed,
        style: FilledButton.styleFrom(
          backgroundColor: AppTokens.accent,
          foregroundColor: AppTokens.onAccent,
          padding: const EdgeInsets.symmetric(horizontal: 14),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          ),
          textStyle: AppTokens.button,
        ),
        child: Text(label),
      ),
    );
  }
}

/// 次按钮：原型 .choose —— 白底、描边、主色文字。
class _SecondaryButton extends StatelessWidget {
  const _SecondaryButton({required this.label, required this.onPressed});

  final String label;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    return SizedBox(
      height: 36,
      child: OutlinedButton(
        onPressed: onPressed,
        style: OutlinedButton.styleFrom(
          foregroundColor: AppTokens.accent,
          backgroundColor: AppTokens.surface,
          side: const BorderSide(color: AppTokens.separator),
          padding: const EdgeInsets.symmetric(horizontal: 14),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          ),
          textStyle: AppTokens.button,
        ),
        child: Text(label),
      ),
    );
  }
}

class _StatChip extends StatelessWidget {
  const _StatChip({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 5),
      decoration: BoxDecoration(
        color: const Color(0xFFEEF3FA),
        borderRadius: BorderRadius.circular(8),
      ),
      child: Text(
        '$label $value',
        style: const TextStyle(fontSize: 12, color: Color(0xFF284578)),
      ),
    );
  }
}
