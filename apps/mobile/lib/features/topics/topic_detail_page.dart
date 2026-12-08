import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/database/app_database.dart';
import '../../shared/utils/formatters.dart';
import '../../shared/widgets/empty_state.dart';
import '../entry/entry_composer_page.dart';
import '../inbox/message_detail_page.dart';
import '../inbox/message_tile.dart';
import '../library/library_providers.dart';

/// 分类详情页。
///
/// 与消息页最大的不同：这里按“原始时间正序”阅读，
/// 因为同一话题下是一条时间线，倒序会打断上下文。
class TopicDetailPage extends ConsumerWidget {
  const TopicDetailPage({super.key, required this.topic});

  final TopicRow topic;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final viewsAsync = ref.watch(messageViewsProvider);
    final allTopics = ref.watch(localTopicsProvider).valueOrNull ?? const <TopicRow>[];
    final autoDownload = ref.watch(autoDownloadProvider).valueOrNull ?? true;
    final download = ref.watch(attachmentDownloadControllerProvider);

    return Scaffold(
      appBar: AppBar(
        title: Text(topic.name),
        centerTitle: false,
        leading: IconButton(
          tooltip: '返回',
          onPressed: () => Navigator.of(context).pop(),
          icon: const Icon(Icons.arrow_back_rounded),
        ),
      ),
      body: viewsAsync.when(
        loading: () => const Center(child: CircularProgressIndicator()),
        error: (error, stack) => Center(
          child: TextButton(
            onPressed: () => ref.invalidate(messagesProvider),
            child: const Text('读取失败，点此重试'),
          ),
        ),
        data: (views) {
          final messages = views
              .where((view) => view.message.topicId == topic.topicId)
              .toList()
            ..sort((a, b) {
              final byTime = a.occurredLocal.compareTo(b.occurredLocal);
              if (byTime != 0) return byTime;
              return a.message.seqNo.compareTo(b.message.seqNo);
            });

          if (messages.isEmpty) {
            return ListView(
              padding: const EdgeInsets.only(top: 40),
              children: [
                EmptyState(
                  icon: Icons.folder_open_rounded,
                  title: '这个分类还没有内容',
                  description: '点右下角「＋」，新增的文字、链接和附件\n会直接归入「${topic.name}」。',
                  action: FilledButton.tonal(
                    onPressed: () => _openComposer(context),
                    child: const Text('新增内容'),
                  ),
                ),
              ],
            );
          }

          final groups = groupByDay(messages, (view) => view.occurredLocal);
          return ListView(
            padding: const EdgeInsets.fromLTRB(14, 12, 14, 96),
            children: [
              _TopicSummary(count: messages.length),
              const SizedBox(height: 12),
              for (final group in groups) ...[
                _DayHeader(label: group.label),
                Container(
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surface,
                    borderRadius: BorderRadius.circular(14),
                    border: Border.all(color: const Color(0xFFE6ECF4)),
                  ),
                  clipBehavior: Clip.antiAlias,
                  child: Column(
                    children: [
                      for (var index = 0; index < group.items.length; index++) ...[
                        if (index > 0)
                          const Divider(
                            height: 1,
                            color: Color(0xFFEDF1F7),
                            indent: 12,
                            endIndent: 12,
                          ),
                        MessageTile(
                          view: group.items[index],
                          topics: allTopics,
                          autoDownload: autoDownload,
                          downloading: download.isDownloading,
                          onDownloadAttachment: (attachment) =>
                              _downloadOne(context, ref, attachment),
                          onDownloadAll: () =>
                              _downloadAll(context, ref, group.items[index]),
                          // 分类详情里同样是“列表摘要 + 点开看全文”，
                          // 否则超长消息在这个页面也会把列表撑开。
                          onOpenDetail: () => Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (_) =>
                                  MessageDetailPage(view: group.items[index]),
                            ),
                          ),
                        ),
                      ],
                    ],
                  ),
                ),
                const SizedBox(height: 14),
              ],
            ],
          );
        },
      ),
      floatingActionButton: FloatingActionButton(
        tooltip: '新增到本分类',
        onPressed: () => _openComposer(context),
        child: const Icon(Icons.add_rounded),
      ),
    );
  }

  Future<void> _downloadOne(
    BuildContext context,
    WidgetRef ref,
    AttachmentRow attachment,
  ) async {
    final saved = await ref
        .read(attachmentDownloadControllerProvider.notifier)
        .downloadOne(attachment);
    if (!context.mounted) return;
    final error = ref.read(attachmentDownloadControllerProvider).error;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text(saved ? '附件已保存到本机' : (error ?? '附件保存失败'))),
    );
  }

  Future<void> _downloadAll(
    BuildContext context,
    WidgetRef ref,
    MessageView view,
  ) async {
    final controller = ref.read(attachmentDownloadControllerProvider.notifier);
    final pending = view.attachments
        .where((item) => item.localPath.isEmpty && item.purgeState != 'purged')
        .toList();
    if (pending.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('这条消息的附件都已保存')),
      );
      return;
    }
    var saved = 0;
    for (final attachment in pending) {
      if (await controller.downloadOne(attachment)) saved++;
    }
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      SnackBar(content: Text('已保存 $saved 个，${pending.length - saved} 个失败')),
    );
  }

  Future<void> _openComposer(BuildContext context) async {
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => EntryComposerPage(topic: topic)),
    );
    if (saved == true && context.mounted) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(
          SnackBar(content: Text('已保存到「${topic.name}」')),
        );
    }
  }
}

class _TopicSummary extends StatelessWidget {
  const _TopicSummary({required this.count});

  final int count;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      children: [
        Container(
          width: 34,
          height: 34,
          decoration: BoxDecoration(
            color: const Color(0xFFE1EAF8),
            borderRadius: BorderRadius.circular(10),
          ),
          child: const Icon(
            Icons.folder_open_rounded,
            size: 19,
            color: Color(0xFF284578),
          ),
        ),
        const SizedBox(width: 9),
        Text(
          '共 $count 条记录',
          style: theme.textTheme.bodySmall?.copyWith(
            color: const Color(0xFF526172),
          ),
        ),
        const Spacer(),
        Text(
          '按时间正序',
          style: theme.textTheme.labelSmall?.copyWith(
            color: const Color(0xFF8B98A8),
          ),
        ),
      ],
    );
  }
}

class _DayHeader extends StatelessWidget {
  const _DayHeader({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(8, 2, 8, 7),
      child: Row(
        children: [
          Text(
            label,
            style: Theme.of(context).textTheme.labelMedium?.copyWith(
                  color: const Color(0xFF526172),
                  fontWeight: FontWeight.w600,
                ),
          ),
          const SizedBox(width: 8),
          const Expanded(child: Divider(color: Color(0xFFE6ECF4), height: 1)),
        ],
      ),
    );
  }
}
