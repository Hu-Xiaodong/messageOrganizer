import 'dart:async';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/app_database.dart';
import '../../../core/theme/app_tokens.dart';
import '../../shared/utils/formatters.dart';
import '../../shared/widgets/empty_state.dart';
import '../library/library_providers.dart';
import 'message_detail_page.dart';
import 'message_tile.dart';

enum InboxFilter { all, pending }

/// 消息页。
///
/// 视觉对照交互原型：
/// - 顶部是一块浅蓝渐变标题区，标题「消息」26px、左对齐；
/// - 下面紧跟「全部 / 未归类」分段开关，轨道浅灰蓝、选中项白底加投影；
/// - 列表按自然日分组，日期左侧、右侧用一条细线填满剩余宽度；
/// - 同一天的消息装在白色圆角卡片里，条目之间用内缩的细线分隔。
///
/// 注意：原型没有 AppBar，标题直接画在页面里，所以这里自己画标题区。
class InboxPage extends ConsumerStatefulWidget {
  const InboxPage({super.key, this.onOpenSettings});

  /// 打开设置页。原型里设置由消息页进入（设置页左上角是「‹ 消息」）。
  final VoidCallback? onOpenSettings;

  @override
  ConsumerState<InboxPage> createState() => _InboxPageState();
}

class _InboxPageState extends ConsumerState<InboxPage> {
  InboxFilter _filter = InboxFilter.all;
  String? _pickerMessageId;

  @override
  Widget build(BuildContext context) {
    final viewsAsync = ref.watch(messageViewsProvider);
    final sync = ref.watch(syncControllerProvider);
    final topics = ref.watch(localTopicsProvider).valueOrNull ?? const <TopicRow>[];
    final width = MediaQuery.sizeOf(context).width;
    final gutter = AppTokens.gutter(width);

    return RefreshIndicator(
      onRefresh: () => ref.read(syncControllerProvider.notifier).sync(),
      child: ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        padding: EdgeInsets.zero,
        children: [
          // 标题已移除，顶部不再保留装饰带，内容直接从首屏顶部开始。
          Padding(
            padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 13),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (sync.pendingCount > 0) ...[
                  Row(
                    children: [
                      const Spacer(),
                      Text(
                        '${sync.pendingCount} 条待上报',
                        style: AppTokens.caption.copyWith(color: AppTokens.amber),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                ],
                _FilterSwitch(
                  filter: _filter,
                  pendingCount: ref.watch(pendingReviewCountProvider),
                  onChanged: (value) {
                    setState(() {
                      _filter = value;
                      _pickerMessageId = null;
                    });
                  },
                ),
                const SizedBox(height: 16),
                if (sync.error != null) ...[
                  _SyncBanner(
                    message: sync.error!,
                    actionLabel: '重试',
                    onAction: () => ref.read(syncControllerProvider.notifier).sync(),
                  ),
                  const SizedBox(height: 10),
                ] else if (sync.pendingCount > 0) ...[
                  _SyncBanner(
                    message: '${sync.pendingCount} 条整理结果待上报，联网后会自动同步',
                    actionLabel: '立即同步',
                    onAction: () => ref.read(syncControllerProvider.notifier).sync(),
                  ),
                  const SizedBox(height: 10),
                ],
                ..._buildContent(viewsAsync, topics),
                // 为底部悬浮工具条留出空间，避免最后一条被遮住。
                const SizedBox(height: 24),
              ],
            ),
          ),
        ],
      ),
    );
  }

  List<Widget> _buildContent(
    AsyncValue<List<MessageView>> viewsAsync,
    List<TopicRow> topics,
  ) {
    final autoDownload = ref.watch(autoDownloadProvider).valueOrNull ?? true;
    final download = ref.watch(attachmentDownloadControllerProvider);

    if (viewsAsync.hasError && !viewsAsync.hasValue) {
      return [
        _ErrorState(
          message: '本地资料库读取失败',
          onRetry: () => ref.invalidate(messagesProvider),
        ),
      ];
    }
    if (!viewsAsync.hasValue) {
      return const [
        Padding(
          padding: EdgeInsets.only(top: 80),
          child: Center(child: CircularProgressIndicator()),
        ),
      ];
    }

    final allViews = viewsAsync.requireValue;
    final visible = _filter == InboxFilter.pending
        ? allViews.where((view) => view.isReview).toList()
        : allViews;
    if (visible.isEmpty) {
      return [
        Padding(
          padding: const EdgeInsets.only(top: 46),
          child: EmptyState(
            icon: _filter == InboxFilter.pending
                ? Icons.task_alt_rounded
                : Icons.inbox_outlined,
            title: _filter == InboxFilter.pending ? '没有待审核的消息' : '还没有消息',
            description: _filter == InboxFilter.pending
                ? 'AI 拿不准的微信消息会出现在这里，\n确认、改选或新建归类都可以。'
                : '点底部工具条的「＋」新增内容，\n或先在设置里绑定微信收件。',
          ),
        ),
      ];
    }

    final groups = groupByDay(visible, (view) => view.occurredLocal);
    return [
      for (final group in groups) ...[
        _DayHeader(label: group.label),
        // 一天的消息装在一个白色卡片里，条目间用细线分隔（原型 .messages）。
        Container(
          decoration: BoxDecoration(
            color: AppTokens.surface,
            borderRadius: BorderRadius.circular(AppTokens.radiusCard),
          ),
          clipBehavior: Clip.antiAlias,
          child: Column(
            children: [
              for (var index = 0; index < group.items.length; index++) ...[
                if (index > 0)
                  const Divider(
                    height: 1,
                    thickness: 1,
                    indent: 12,
                    endIndent: 12,
                    color: AppTokens.separator,
                  ),
                KeyedSubtree(
                  key: ValueKey(group.items[index].message.messageId),
                  child: MessageTile(
                    view: group.items[index],
                    topics: topics,
                    showReviewActions: _filter == InboxFilter.pending,
                    showRestoreAction: _filter == InboxFilter.all,
                    pickerOpen:
                        _pickerMessageId == group.items[index].message.messageId,
                    onTogglePicker: () => _togglePicker(
                      group.items[index].message.messageId,
                    ),
                    onAccept: () => _accept(group.items[index]),
                    onIgnore: () => _ignore(group.items[index]),
                    onRestore: () => _restore(group.items[index]),
                    onReselect: (topic) => _reselect(group.items[index], topic),
                    onNewTopic: (name) => _newTopic(group.items[index], name),
                    autoDownload: autoDownload,
                    downloading: download.isDownloading,
                    onDownloadAttachment: (attachment) => _downloadOne(attachment),
                    onDownloadAll: () => _downloadAll(group.items[index]),
                    onOpenDetail: () => _openDetail(group.items[index]),
                  ),
                ),
              ],
            ],
          ),
        ),
        const SizedBox(height: 12),
      ],
    ];
  }

  void _togglePicker(String messageId) {
    setState(() {
      _pickerMessageId = _pickerMessageId == messageId ? null : messageId;
    });
  }

  /// 打开消息详情页。
  ///
  /// 传入当前视图快照而不是消息 ID：
  /// 详情页不需要再去数据库查一遍，而且用户打开详情时看到的内容
  /// 与列表上点的那一条完全一致，不会因为后台同步刷新而突然变化。
  void _openDetail(MessageView view) {
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => MessageDetailPage(view: view),
      ),
    );
  }

  Future<void> _downloadOne(AttachmentRow attachment) async {
    final controller = ref.read(attachmentDownloadControllerProvider.notifier);
    final saved = await controller.downloadOne(attachment);
    if (!mounted) return;
    if (saved) {
      _showMessage('附件已保存到本机');
    } else {
      final error = ref.read(attachmentDownloadControllerProvider).error;
      _showMessage(error ?? '附件保存失败，请稍后重试');
    }
  }

  Future<void> _downloadAll(MessageView view) async {
    final controller = ref.read(attachmentDownloadControllerProvider.notifier);
    final pending = view.attachments
        .where((item) => item.localPath.isEmpty && item.purgeState != 'purged')
        .toList();
    if (pending.isEmpty) {
      _showMessage('这条消息的附件都已保存');
      return;
    }

    var saved = 0;
    for (final attachment in pending) {
      if (await controller.downloadOne(attachment)) {
        saved++;
      }
    }
    if (!mounted) return;
    final failed = pending.length - saved;
    if (failed == 0) {
      _showMessage('已保存 $saved 个附件');
    } else {
      _showMessage('已保存 $saved 个，$failed 个失败，可稍后重试');
    }
  }

  Future<void> _accept(MessageView view) async {
    final topicName = view.suggestedTopic?.name ?? '建议分类';
    try {
      await ref.read(messageRepositoryProvider).decideAccept(view.message);
      _afterLocalDecision();
      _showMessage('已归入「$topicName」');
    } catch (error) {
      _showError(error);
    }
  }

  Future<void> _reselect(MessageView view, TopicRow topic) async {
    try {
      await ref
          .read(messageRepositoryProvider)
          .decideReselect(view.message, topic);
      setState(() => _pickerMessageId = null);
      _afterLocalDecision();
      _showMessage('已归入「${topic.name}」');
    } catch (error) {
      _showError(error);
    }
  }

  Future<void> _newTopic(MessageView view, String name) async {
    try {
      final topic =
          await ref.read(messageRepositoryProvider).decideNewTopic(view.message, name);
      setState(() => _pickerMessageId = null);
      _afterLocalDecision();
      _showMessage('已新建并归入「${topic.name}」');
    } catch (error) {
      _showError(error);
    }
  }

  Future<void> _ignore(MessageView view) async {
    try {
      await ref.read(messageRepositoryProvider).decideIgnore(view.message);
      setState(() => _pickerMessageId = null);
      _afterLocalDecision();
      _showMessage('已设为不归类，可在「全部」里恢复');
    } catch (error) {
      _showError(error);
    }
  }

  Future<void> _restore(MessageView view) async {
    try {
      await ref.read(messageRepositoryProvider).restore(view.message);
      _afterLocalDecision();
      _showMessage('已恢复待审核');
    } catch (error) {
      _showError(error);
    }
  }

  /// 本机先改完，再后台把离线队列上报给服务端。
  /// 用户不用等网络，界面也不会因为接口慢而卡住。
  void _afterLocalDecision() {
    unawaited(ref.read(syncControllerProvider.notifier).sync());
  }

  void _showMessage(String message) {
    if (!mounted) return;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(SnackBar(content: Text(message)));
  }

  void _showError(Object error) {
    final message = error is ArgumentError || error is StateError
        ? error.toString().replaceFirst(RegExp(r'^\w+: '), '')
        : '操作失败，请稍后重试';
    _showMessage(message);
  }
}

/// 「全部 / 未归类」分段开关。
/// 原型：外层浅灰蓝轨道（#EEF3FA）圆角 13、内边距 4；选中项白底、圆角 9、浅投影。
class _FilterSwitch extends StatelessWidget {
  const _FilterSwitch({
    required this.filter,
    required this.pendingCount,
    required this.onChanged,
  });

  final InboxFilter filter;
  final int pendingCount;
  final ValueChanged<InboxFilter> onChanged;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: AppTokens.nested,
        borderRadius: BorderRadius.circular(AppTokens.radiusSegment),
      ),
      child: Row(
        children: [
          _FilterItem(
            label: '全部',
            selected: filter == InboxFilter.all,
            onTap: () => onChanged(InboxFilter.all),
          ),
          _FilterItem(
            label: '未归类',
            count: pendingCount,
            selected: filter == InboxFilter.pending,
            onTap: () => onChanged(InboxFilter.pending),
          ),
        ],
      ),
    );
  }
}

class _FilterItem extends StatelessWidget {
  const _FilterItem({
    required this.label,
    required this.selected,
    required this.onTap,
    this.count,
  });

  final String label;
  final int? count;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Expanded(
      child: Material(
        color: selected ? AppTokens.surface : Colors.transparent,
        borderRadius: BorderRadius.circular(AppTokens.radiusControl),
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(AppTokens.radiusControl),
          child: Container(
            height: 36,
            alignment: Alignment.center,
            decoration: selected
                ? BoxDecoration(
                    borderRadius: BorderRadius.circular(AppTokens.radiusControl),
                    boxShadow: const [
                      BoxShadow(
                        color: Color(0x121A305C),
                        blurRadius: 5,
                        offset: Offset(0, 2),
                      ),
                    ],
                  )
                : null,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Text(
                  label,
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: selected ? FontWeight.w600 : FontWeight.w500,
                    color: selected ? AppTokens.accent : AppTokens.secondary,
                  ),
                ),
                if (count != null && count! > 0) ...[
                  const SizedBox(width: 6),
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                    constraints: const BoxConstraints(minWidth: 20),
                    decoration: BoxDecoration(
                      color: AppTokens.amberSoft,
                      borderRadius: BorderRadius.circular(999),
                    ),
                    child: Text(
                      '$count',
                      textAlign: TextAlign.center,
                      style: const TextStyle(
                        fontSize: 12,
                        fontWeight: FontWeight.w600,
                        color: AppTokens.amber,
                        fontFeatures: [FontFeature.tabularFigures()],
                      ),
                    ),
                  ),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// 日期分组标题：日期文字 + 一条填满剩余宽度的细线。
class _DayHeader extends StatelessWidget {
  const _DayHeader({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(0, 3, 0, 7),
      child: Row(
        children: [
          Text(
            label,
            style: const TextStyle(
              color: AppTokens.secondary,
              fontSize: 12,
              fontWeight: FontWeight.w600,
              fontFeatures: [FontFeature.tabularFigures()],
            ),
          ),
          const SizedBox(width: 10),
          const Expanded(child: Divider(color: AppTokens.separator, height: 1)),
        ],
      ),
    );
  }
}

class _SyncBanner extends StatelessWidget {
  const _SyncBanner({
    required this.message,
    required this.actionLabel,
    required this.onAction,
  });

  final String message;
  final String actionLabel;
  final VoidCallback onAction;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.fromLTRB(11, 8, 8, 8),
      decoration: BoxDecoration(
        color: AppTokens.amberSoft,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        children: [
          const Icon(Icons.info_outline_rounded, size: 17, color: AppTokens.amber),
          const SizedBox(width: 7),
          Expanded(
            child: Text(
              message,
              style: AppTokens.caption.copyWith(color: AppTokens.amber),
            ),
          ),
          TextButton(
            onPressed: onAction,
            style: TextButton.styleFrom(
              minimumSize: const Size(0, 30),
              padding: const EdgeInsets.symmetric(horizontal: 8),
              foregroundColor: AppTokens.amber,
              textStyle: AppTokens.button,
            ),
            child: Text(actionLabel),
          ),
        ],
      ),
    );
  }
}

class _ErrorState extends StatelessWidget {
  const _ErrorState({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 60),
      child: Column(
        children: [
          Text(message),
          const SizedBox(height: 12),
          FilledButton.tonal(onPressed: onRetry, child: const Text('重试')),
        ],
      ),
    );
  }
}
