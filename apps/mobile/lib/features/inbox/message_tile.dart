import 'package:flutter/material.dart';

import '../../../core/database/app_database.dart';
import '../library/library_providers.dart';
import '../../shared/utils/formatters.dart';

/// 一条消息在列表中的展示。
///
/// 这个组件同时服务三个页面：
/// - 消息页：待审核消息展示 AI 建议与四动作；
/// - 话题详情：按原始时间正序展示，不出现审核操作；
/// - 不归类消息：展示“恢复待审核”。
///
/// 把一条消息的所有交互收在一个组件里，页面只负责传数据和回调，
/// 避免三个页面各写一份导致样式、文案逐渐不一致。
class MessageTile extends StatefulWidget {
  const MessageTile({
    super.key,
    required this.view,
    required this.topics,
    this.showReviewActions = false,
    this.showRestoreAction = false,
    this.pickerOpen = false,
    this.onTogglePicker,
    this.onAccept,
    this.onIgnore,
    this.onRestore,
    this.onReselect,
    this.onNewTopic,
    this.autoDownload = true,
    this.downloading = false,
    this.onDownloadAttachment,
    this.onDownloadAll,
    this.onOpenDetail,
  });

  final MessageView view;
  final List<TopicRow> topics;
  final bool showReviewActions;
  final bool showRestoreAction;
  final bool pickerOpen;
  final VoidCallback? onTogglePicker;
  final VoidCallback? onAccept;
  final VoidCallback? onIgnore;
  final VoidCallback? onRestore;
  final ValueChanged<TopicRow>? onReselect;
  final ValueChanged<String>? onNewTopic;

  /// 自动下载开关。关闭时，快过期的附件要在消息行里提示用户手动保存。
  final bool autoDownload;
  final bool downloading;
  final ValueChanged<AttachmentRow>? onDownloadAttachment;
  final VoidCallback? onDownloadAll;

  /// 点击正文查看详情。
  ///
  /// 列表里正文最多两行，超长内容会省略；用户需要看全文时点这里展开。
  /// 为 null 表示当前场景不需要详情（例如已经在详情页里了）。
  final VoidCallback? onOpenDetail;

  @override
  State<MessageTile> createState() => _MessageTileState();
}

class _MessageTileState extends State<MessageTile> {
  final _topicNameController = TextEditingController();
  String? _selectedTopicId;
  String? _pickerError;

  @override
  void didUpdateWidget(covariant MessageTile oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (widget.pickerOpen && !oldWidget.pickerOpen) {
      _selectedTopicId = null;
      _topicNameController.clear();
      _pickerError = null;
    }
  }

  @override
  void dispose() {
    _topicNameController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final view = widget.view;
    final isFile = _isFile(view);
    final isTest = view.message.type == 'wechat_test';
    final isVoice = view.typeLabel == '语音';
    final status = _statusText(view);

    return Padding(
      // 原型 .row：上下各 12px、左右 0（卡片自己留 12px 内边距），列间距 9px。
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          _EntryIcon(
            icon: isVoice
                ? Icons.mic_none_rounded
                : isFile
                    ? Icons.description_outlined
                    : isTest
                        ? Icons.chat_bubble_outline_rounded
                        : Icons.notes_rounded,
            tone: isFile
                ? _IconTone.file
                : view.isWechat
                    ? _IconTone.wechat
                    : _IconTone.defaultTone,
          ),
          const SizedBox(width: 9),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (view.hasMoreThanTwoLines) ...[
                  _CollapsedBody(
                    text: view.previewText,
                    onTap: widget.onOpenDetail,
                  ),
                  const SizedBox(height: 3),
                ] else if (view.previewText.isNotEmpty) ...[
                  Text(
                    view.previewText,
                    style: theme.textTheme.bodyMedium?.copyWith(
                      color: const Color(0xFF192638),
                      fontSize: 14,
                      fontWeight: FontWeight.w600,
                      height: 1.45,
                    ),
                  ),
                  const SizedBox(height: 3),
                ],
                if (view.attachments.isNotEmpty)
                  Padding(
                    padding: const EdgeInsets.only(top: 2, bottom: 3),
                    child: Column(
                      children: [
                        for (final attachment in view.attachments)
                          _AttachmentRow(
                            attachment: attachment,
                            downloading: widget.downloading,
                            onDownload: widget.onDownloadAttachment == null
                                ? null
                                : () {
                                    if (!widget.downloading) {
                                      widget.onDownloadAttachment!(attachment);
                                    }
                                  },
                          ),
                      ],
                    ),
                  ),
                if (_shouldShowRetentionHint(view))
                  _RetentionHint(
                    daysLeft: _nearestExpiryDays(view)!,
                    onTap: widget.onDownloadAll,
                  ),
                _MetadataLine(
                  parts: [
                    view.isLocal ? 'App 新增' : '微信',
                    view.typeLabel,
                    ?status,
                    if (widget.showReviewActions &&
                        view.isReview &&
                        !view.hasSuggestion)
                      '线索不足',
                  ],
                  attention: view.needsAttention,
                ),
                if (widget.showReviewActions && view.isReview && view.hasSuggestion)
                  _SuggestionBox(view: view),
                if (widget.showReviewActions && view.isReview && widget.pickerOpen)
                  _buildPicker(theme),
                if (widget.showReviewActions && view.isReview)
                  _buildReviewActions(theme),
                if (widget.showRestoreAction && view.canRestore && !view.isReview)
                  Padding(
                    padding: const EdgeInsets.only(top: 6),
                    child: Align(
                      alignment: Alignment.centerLeft,
                      child: TextButton(
                        onPressed: widget.onRestore,
                        style: TextButton.styleFrom(
                          minimumSize: const Size(0, 32),
                          padding: const EdgeInsets.symmetric(horizontal: 4),
                        ),
                        child: const Text('恢复待审核'),
                      ),
                    ),
                  ),
              ],
            ),
          ),
          const SizedBox(width: 8),
          Padding(
            // 原型里时间与标题首行基线对齐，所以只往下推 3px，而不是居中。
            padding: const EdgeInsets.only(top: 3),
            child: Text(
              formatClock(view.occurredLocal),
              style: const TextStyle(
                color: Color(0xFF526172),
                fontSize: 12,
                height: 1.45,
                fontFeatures: [FontFeature.tabularFigures()],
              ),
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildReviewActions(ThemeData theme) {
    final view = widget.view;
    return Padding(
      padding: const EdgeInsets.only(top: 7),
      child: Wrap(
        spacing: 6,
        runSpacing: 4,
        children: [
          if (view.hasSuggestion)
            FilledButton(
              onPressed: widget.onAccept,
              style: FilledButton.styleFrom(
                minimumSize: const Size(0, 34),
                padding: const EdgeInsets.symmetric(horizontal: 12),
                textStyle: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600),
              ),
              child: const Text('确认归入'),
            ),
          OutlinedButton(
            onPressed: widget.onTogglePicker,
            style: OutlinedButton.styleFrom(
              minimumSize: const Size(0, 34),
              padding: const EdgeInsets.symmetric(horizontal: 12),
              foregroundColor: theme.colorScheme.primary,
              side: BorderSide(color: theme.colorScheme.outlineVariant),
              textStyle: const TextStyle(fontSize: 13),
            ),
            child: Text(view.hasSuggestion ? '改选…' : '归入…'),
          ),
          TextButton(
            onPressed: widget.onIgnore,
            style: TextButton.styleFrom(
              minimumSize: const Size(0, 34),
              padding: const EdgeInsets.symmetric(horizontal: 8),
              foregroundColor: theme.colorScheme.onSurfaceVariant,
              textStyle: const TextStyle(fontSize: 13),
            ),
            child: const Text('不归类'),
          ),
        ],
      ),
    );
  }

  Widget _buildPicker(ThemeData theme) {
    final isNew = _selectedTopicId == 'new';
    return Container(
      margin: const EdgeInsets.only(top: 6),
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: theme.colorScheme.surface,
        borderRadius: BorderRadius.circular(10),
        border: Border.all(color: theme.colorScheme.outlineVariant),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          DropdownButtonHideUnderline(
            child: DropdownButtonFormField<String>(
              key: ValueKey(_selectedTopicId),
              initialValue: _selectedTopicId,
              isExpanded: true,
              decoration: const InputDecoration(
                isDense: true,
                hintText: '选择归类',
                border: OutlineInputBorder(),
              ),
              items: [
                for (final topic in widget.topics)
                  DropdownMenuItem(
                    value: topic.topicId,
                    child: Text(topic.name, overflow: TextOverflow.ellipsis),
                  ),
                const DropdownMenuItem(value: 'new', child: Text('＋ 新建归类')),
              ],
              onChanged: (value) {
                setState(() {
                  _selectedTopicId = value;
                  _pickerError = null;
                });
              },
            ),
          ),
          if (isNew) ...[
            const SizedBox(height: 8),
            TextField(
              controller: _topicNameController,
              maxLength: 28,
              decoration: const InputDecoration(
                isDense: true,
                hintText: '输入归类名称',
                border: OutlineInputBorder(),
                counterText: '',
              ),
            ),
          ],
          if (_pickerError != null) ...[
            const SizedBox(height: 4),
            Text(
              _pickerError!,
              style: theme.textTheme.bodySmall?.copyWith(
                color: theme.colorScheme.error,
              ),
            ),
          ],
          const SizedBox(height: 8),
          Row(
            children: [
              FilledButton(
                onPressed: _confirmPicker,
                style: FilledButton.styleFrom(
                  minimumSize: const Size(0, 34),
                  padding: const EdgeInsets.symmetric(horizontal: 14),
                ),
                child: const Text('确认'),
              ),
              const SizedBox(width: 6),
              TextButton(
                onPressed: widget.onTogglePicker,
                style: TextButton.styleFrom(minimumSize: const Size(0, 34)),
                child: const Text('取消'),
              ),
            ],
          ),
        ],
      ),
    );
  }

  void _confirmPicker() {
    final selected = _selectedTopicId;
    if (selected == null) {
      setState(() => _pickerError = '请选择归类');
      return;
    }
    if (selected == 'new') {
      final name = _topicNameController.text.trim();
      if (name.isEmpty) {
        setState(() => _pickerError = '请输入归类名称');
        return;
      }
      widget.onNewTopic?.call(name);
      return;
    }
    final topic = widget.topics.firstWhere((item) => item.topicId == selected);
    widget.onReselect?.call(topic);
  }

  bool _isFile(MessageView view) {
    if (view.message.type == 'file' || view.message.type == 'image') {
      return true;
    }
    if (view.attachments.isNotEmpty && view.typeLabel != '语音') {
      return true;
    }
    return false;
  }

  /// 自动下载关闭时，快过期的微信附件在消息行提示。
  ///
  /// 7–10 天（剩余 4–7 天）显示浅色提示；
  /// 11–13 天（剩余 1–3 天）显示警示色，并配合进入本地存储页的弹窗。
  bool _shouldShowRetentionHint(MessageView view) {
    if (!view.isWechat || widget.autoDownload) return false;
    final days = _nearestExpiryDays(view);
    return days != null && days <= 7;
  }

  int? _nearestExpiryDays(MessageView view) {
    final now = DateTime.now().toUtc();
    int? nearest;
    for (final attachment in view.attachments) {
      if (attachment.localPath.isNotEmpty) continue;
      if (attachment.purgeState == 'purged') continue;
      final raw = attachment.cloudExpiresAt;
      if (raw == null) continue;
      final expiry = DateTime.tryParse(raw);
      if (expiry == null) continue;
      final days = expiry.difference(now).inHours ~/ 24;
      if (nearest == null || days < nearest) {
        nearest = days;
      }
    }
    return nearest;
  }

  String? _statusText(MessageView view) {
    if (view.isIgnored) return '不归类';
    if (view.isReview) return '待审核';
    if (view.topic == null) return '待归类';
    return null;
  }
}

/// 列表中的折叠正文：最多两行，末尾显示省略号，右侧提示“全文”。
///
/// 为什么不直接在 Text 上设 maxLines 然后让整行可点：
/// 用户需要一个明确的“这里可以点”的信号。只把文字截断的话，
/// 看起来和普通消息没区别，用户不知道点进去能看到更多。
class _CollapsedBody extends StatelessWidget {
  const _CollapsedBody({required this.text, this.onTap});

  final String text;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.end,
      children: [
        Text(
          text,
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
          style: const TextStyle(
            color: Color(0xFF192638),
            fontSize: 14,
            fontWeight: FontWeight.w600,
            height: 1.45,
          ),
        ),
        const SizedBox(height: 2),
        // 用 InkWell 包住“全文”而不是整块正文：
        // 正文区域已经承担了长按选择、滑动等手势，再叠一层点击容易误触。
        InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(4),
          child: Padding(
            padding: const EdgeInsets.symmetric(horizontal: 2, vertical: 1),
            child: Text(
              '全文',
              style: TextStyle(
                fontSize: 12,
                fontWeight: FontWeight.w600,
                color: Theme.of(context).colorScheme.primary,
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _MetadataLine extends StatelessWidget {
  const _MetadataLine({required this.parts, required this.attention});

  final List<String> parts;
  final bool attention;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final spans = <InlineSpan>[];
    for (var index = 0; index < parts.length; index++) {
      if (index > 0) {
        spans.add(
          TextSpan(
            text: ' · ',
            style: theme.textTheme.bodySmall?.copyWith(
              color: const Color(0xFF8B98A8),
            ),
          ),
        );
      }
      // 前两段是来源与内容类型，保持灰色；从第三段开始是处理状态，
      // 未归类时用琥珀色强调，让用户一眼看到哪里需要处理。
      final emphasize = attention && index >= 2;
      spans.add(
        TextSpan(
          text: parts[index],
          style: theme.textTheme.bodySmall?.copyWith(
            color: emphasize ? const Color(0xFF80502B) : const Color(0xFF526172),
            fontWeight: emphasize ? FontWeight.w600 : FontWeight.w400,
          ),
        ),
      );
    }
    return Padding(
      padding: const EdgeInsets.only(top: 2),
      child: Text.rich(TextSpan(children: spans)),
    );
  }
}

class _SuggestionBox extends StatelessWidget {
  const _SuggestionBox({required this.view});

  final MessageView view;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Container(
      width: double.infinity,
      margin: const EdgeInsets.only(top: 7),
      padding: const EdgeInsets.fromLTRB(10, 8, 10, 9),
      decoration: BoxDecoration(
        color: const Color(0xFFEEF3FA),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text.rich(
            TextSpan(
              children: [
                TextSpan(
                  text: 'AI 建议归入  ',
                  style: theme.textTheme.labelSmall?.copyWith(
                    color: theme.colorScheme.primary,
                  ),
                ),
                TextSpan(
                  text: view.suggestedTopic!.name,
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: theme.colorScheme.primary,
                    fontWeight: FontWeight.w700,
                  ),
                ),
              ],
            ),
          ),
          if ((view.message.suggestionReason ?? '').isNotEmpty) ...[
            const SizedBox(height: 3),
            Text(
              view.message.suggestionReason!,
              style: theme.textTheme.bodySmall?.copyWith(
                color: const Color(0xFF526172),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

enum _IconTone { defaultTone, file, wechat }

/// 单个附件行：文件名 + 保存状态 + 手动保存按钮。
class _AttachmentRow extends StatelessWidget {
  const _AttachmentRow({
    required this.attachment,
    required this.downloading,
    this.onDownload,
  });

  final AttachmentRow attachment;
  final bool downloading;
  final VoidCallback? onDownload;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final saved = attachment.localPath.isNotEmpty;
    final expired = attachment.purgeState == 'purged' && !saved;

    return Padding(
      padding: const EdgeInsets.only(top: 2),
      child: Row(
        children: [
          Icon(
            Icons.attach_file_rounded,
            size: 14,
            color: expired
                ? theme.colorScheme.error
                : theme.colorScheme.onSurfaceVariant,
          ),
          const SizedBox(width: 4),
          Expanded(
            child: Text(
              attachment.fileName,
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: theme.textTheme.bodySmall?.copyWith(
                color: expired
                    ? theme.colorScheme.error
                    : const Color(0xFF526172),
              ),
            ),
          ),
          if (saved)
            Row(
              children: [
                Icon(
                  Icons.check_circle_rounded,
                  size: 14,
                  color: theme.colorScheme.primary,
                ),
                const SizedBox(width: 2),
                Text(
                  '已保存',
                  style: theme.textTheme.labelSmall?.copyWith(
                    color: theme.colorScheme.primary,
                  ),
                ),
              ],
            )
          else if (expired)
            Text(
              '已过期',
              style: theme.textTheme.labelSmall?.copyWith(
                color: theme.colorScheme.error,
              ),
            )
          else ...[
            if (attachment.fileSize > 0)
              Text(
                formatFileSize(attachment.fileSize),
                style: theme.textTheme.labelSmall?.copyWith(
                  color: theme.colorScheme.onSurfaceVariant,
                ),
              ),
            if (onDownload != null)
              TextButton(
                onPressed: downloading ? null : onDownload,
                style: TextButton.styleFrom(
                  minimumSize: const Size(0, 28),
                  padding: const EdgeInsets.symmetric(horizontal: 6),
                  tapTargetSize: MaterialTapTargetSize.shrinkWrap,
                  textStyle: const TextStyle(fontSize: 12),
                ),
                child: Text(downloading ? '保存中…' : '保存'),
              ),
          ],
        ],
      ),
    );
  }
}

/// 附件保留期提示条。
class _RetentionHint extends StatelessWidget {
  const _RetentionHint({required this.daysLeft, this.onTap});

  final int daysLeft;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final urgent = daysLeft <= 3;
    final background = urgent ? const Color(0xFFFDECEA) : const Color(0xFFFFF6E5);
    final foreground = urgent ? const Color(0xFFB3261E) : const Color(0xFF80502B);
    final text = daysLeft <= 0
        ? '附件即将被云端清理，点此保存到本机'
        : urgent
            ? '云端还有 $daysLeft 天清理，点此保存到本机'
            : '云端保留 14 天，还有 $daysLeft 天，可点此保存';

    return Padding(
      padding: const EdgeInsets.only(top: 4),
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(8),
        child: Container(
          width: double.infinity,
          padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 5),
          decoration: BoxDecoration(
            color: background,
            borderRadius: BorderRadius.circular(8),
          ),
          child: Row(
            children: [
              Icon(
                urgent
                    ? Icons.warning_amber_rounded
                    : Icons.schedule_rounded,
                size: 14,
                color: foreground,
              ),
              const SizedBox(width: 4),
              Expanded(
                child: Text(
                  text,
                  style: theme.textTheme.labelSmall?.copyWith(
                    color: foreground,
                    fontWeight: urgent ? FontWeight.w600 : FontWeight.w400,
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _EntryIcon extends StatelessWidget {
  const _EntryIcon({required this.icon, required this.tone});

  final IconData icon;
  final _IconTone tone;

  @override
  Widget build(BuildContext context) {
    final (background, foreground) = switch (tone) {
      _IconTone.file => (const Color(0xFFF8EEE4), const Color(0xFF80502B)),
      _IconTone.wechat => (const Color(0xFFE4F3EC), const Color(0xFF24634E)),
      _IconTone.defaultTone => (const Color(0xFFE1EAF8), const Color(0xFF284578)),
    };
    return Container(
      width: 33,
      height: 34,
      decoration: BoxDecoration(
        color: background,
        borderRadius: BorderRadius.circular(10),
      ),
      child: Icon(icon, size: 17, color: foreground),
    );
  }
}
