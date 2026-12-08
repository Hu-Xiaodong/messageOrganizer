import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/database/app_database.dart';
import '../../core/theme/app_tokens.dart';
import '../../shared/utils/formatters.dart';
import '../library/library_providers.dart';

/// 消息详情页。
///
/// 为什么需要这一页：
/// 消息列表里每条内容最多显示两行，否则一条几千字的记录会把整个列表撑开，
/// 用户滚动时很难扫到其它消息。但“能扫”和“能读”是两种需求，
/// 所以点“全文”进入这里，完整展示正文、附件与归类信息。
///
/// 设计上只做“看”，不放审核按钮：
/// 列表里已经有确认、改选、不归类，详情页再放一遍会让用户犹豫该在哪操作。
/// 需要处理消息时返回列表即可。
class MessageDetailPage extends ConsumerWidget {
  const MessageDetailPage({super.key, required this.view});

  final MessageView view;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final download = ref.watch(attachmentDownloadControllerProvider);

    return Scaffold(
      backgroundColor: AppTokens.paper,
      appBar: AppBar(
        title: const Text('消息详情'),
        centerTitle: false,
        leading: IconButton(
          tooltip: '返回',
          onPressed: () => Navigator.of(context).pop(),
          icon: const Icon(Icons.arrow_back_rounded),
        ),
        actions: [
          IconButton(
            tooltip: '复制正文',
            onPressed: view.previewText.isEmpty
                ? null
                : () async {
                    await Clipboard.setData(
                      ClipboardData(text: view.previewText),
                    );
                    if (!context.mounted) return;
                    ScaffoldMessenger.of(context)
                      ..hideCurrentSnackBar()
                      ..showSnackBar(
                        const SnackBar(content: Text('正文已复制')),
                      );
                  },
            icon: const Icon(Icons.copy_all_outlined),
          ),
        ],
      ),
      body: ListView(
        padding: EdgeInsets.fromLTRB(
          AppTokens.gutter(MediaQuery.sizeOf(context).width),
          12,
          AppTokens.gutter(MediaQuery.sizeOf(context).width),
          32,
        ),
        children: [
          // 正文卡片：正文占主体，下方是来源与时间的元信息。
          Container(
            padding: const EdgeInsets.fromLTRB(14, 14, 14, 12),
            decoration: BoxDecoration(
              color: AppTokens.surface,
              borderRadius: BorderRadius.circular(AppTokens.radiusCard),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SelectableText(
                  // 正文为空时退回转写文本或附件名，与列表保持一致的取数规则。
                  view.previewText.isEmpty ? '（无正文）' : view.previewText,
                  style: const TextStyle(
                    color: AppTokens.ink,
                    fontSize: 15,
                    height: 1.65,
                  ),
                ),
                const SizedBox(height: 12),
                const Divider(height: 1, color: AppTokens.separator),
                const SizedBox(height: 10),
                _InfoRow(label: '来源', value: view.isLocal ? 'App 新增' : '微信'),
                _InfoRow(label: '类型', value: view.typeLabel),
                _InfoRow(
                  label: '时间',
                  value: formatFullDateTime(view.occurredLocal),
                ),
                _InfoRow(label: '归类', value: view.statusLabel),
                if (view.hasSuggestion)
                  _InfoRow(label: 'AI 建议', value: view.suggestedTopic!.name),
                if ((view.message.suggestionReason ?? '').isNotEmpty)
                  _InfoRow(
                    label: '建议理由',
                    value: view.message.suggestionReason!,
                  ),
              ],
            ),
          ),
          if (view.attachments.isNotEmpty) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
              decoration: BoxDecoration(
                color: AppTokens.surface,
                borderRadius: BorderRadius.circular(AppTokens.radiusCard),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    '附件',
                    style: TextStyle(
                      fontSize: 13,
                      fontWeight: FontWeight.w700,
                      color: AppTokens.ink,
                    ),
                  ),
                  const SizedBox(height: 8),
                  for (final attachment in view.attachments)
                    _AttachmentDetailRow(
                      attachment: attachment,
                      downloading: download.isDownloading,
                      onDownload: () => _downloadOne(context, ref, attachment),
                    ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  /// 下载单个附件。
  ///
  /// 结果通过提示条反馈：这个方法在详情页里调用，
  /// 附件行自己不再显示“保存中…”，所以必须由这里告诉用户成败。
  Future<void> _downloadOne(
    BuildContext context,
    WidgetRef ref,
    AttachmentRow attachment,
  ) async {
    final controller = ref.read(attachmentDownloadControllerProvider.notifier);
    final saved = await controller.downloadOne(attachment);
    if (!context.mounted) return;
    final error = ref.read(attachmentDownloadControllerProvider).error;
    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(
        SnackBar(
          content: Text(saved ? '附件已保存到本机' : (error ?? '附件保存失败，请稍后重试')),
        ),
      );
  }
}

/// 详情页的一行“字段名 + 内容”。内容过长时允许换行，不做截断。
class _InfoRow extends StatelessWidget {
  const _InfoRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.only(top: 7),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 64,
            child: Text(
              label,
              style: const TextStyle(
                fontSize: 13,
                color: AppTokens.secondary,
              ),
            ),
          ),
          Expanded(
            child: Text(
              value,
              style: const TextStyle(
                fontSize: 13,
                height: 1.5,
                color: AppTokens.ink,
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// 详情页的附件行：文件名、大小、保存状态与保存按钮。
class _AttachmentDetailRow extends StatelessWidget {
  const _AttachmentDetailRow({
    required this.attachment,
    required this.downloading,
    required this.onDownload,
  });

  final AttachmentRow attachment;
  final bool downloading;
  final VoidCallback onDownload;

  @override
  Widget build(BuildContext context) {
    final saved = attachment.localPath.isNotEmpty;
    final expired = attachment.purgeState == 'purged' && !saved;

    return Container(
      margin: const EdgeInsets.only(top: 6),
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 9),
      decoration: BoxDecoration(
        color: AppTokens.nested,
        borderRadius: BorderRadius.circular(AppTokens.radiusIcon),
      ),
      child: Row(
        children: [
          Icon(
            Icons.attach_file_rounded,
            size: 16,
            color: expired ? AppTokens.danger : AppTokens.secondary,
          ),
          const SizedBox(width: 6),
          Expanded(
            child: Text(
              attachment.fileName,
              style: TextStyle(
                fontSize: 13,
                color: expired ? AppTokens.danger : AppTokens.ink,
              ),
            ),
          ),
          if (attachment.fileSize > 0 && !saved)
            Padding(
              padding: const EdgeInsets.only(right: 8),
              child: Text(
                formatFileSize(attachment.fileSize),
                style: AppTokens.caption,
              ),
            ),
          if (saved)
            Text(
              '已保存',
              style: AppTokens.caption.copyWith(color: AppTokens.green),
            )
          else if (expired)
            Text(
              '已过期',
              style: AppTokens.caption.copyWith(color: AppTokens.danger),
            )
          else
            TextButton(
              onPressed: downloading ? null : onDownload,
              style: TextButton.styleFrom(
                minimumSize: const Size(0, 30),
                padding: const EdgeInsets.symmetric(horizontal: 8),
                tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                textStyle: const TextStyle(fontSize: 12),
              ),
              child: Text(downloading ? '保存中…' : '保存'),
            ),
        ],
      ),
    );
  }
}
