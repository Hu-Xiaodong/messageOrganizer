import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../../core/database/app_database.dart';
import '../library/data/message_repository.dart';
import '../library/library_providers.dart';
import '../../shared/utils/formatters.dart';

/// 新增内容页。
///
/// 本机新增的内容不上云：正文、附件和文件校验值只写入设备 SQLite 与 App 私有目录。
/// 如果从分类详情进入，会自动带上目标分类；从消息页进入则保持“待归类”。
class EntryComposerPage extends ConsumerStatefulWidget {
  const EntryComposerPage({super.key, this.topic});

  final TopicRow? topic;

  @override
  ConsumerState<EntryComposerPage> createState() => _EntryComposerPageState();
}

class _EntryComposerPageState extends ConsumerState<EntryComposerPage> {
  final _bodyController = TextEditingController();
  final _attachments = <_PickedFile>[];

  bool _saving = false;
  String? _error;

  @override
  void dispose() {
    _bodyController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: const Text('新增内容'),
        leading: IconButton(
          tooltip: '返回',
          onPressed: _saving ? null : () => Navigator.of(context).pop(),
          icon: const Icon(Icons.arrow_back_rounded),
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 14, 16, 132),
        children: [
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: theme.colorScheme.surface,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: const Color(0xFFE6ECF4)),
            ),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    const Icon(
                      Icons.drive_file_move_outline,
                      size: 18,
                      color: Color(0xFF284578),
                    ),
                    const SizedBox(width: 7),
                    Expanded(
                      child: Text(
                        widget.topic == null
                            ? '保存到本机资料库 · 消息页'
                            : '保存到「${widget.topic!.name}」',
                        style: theme.textTheme.bodySmall?.copyWith(
                          color: const Color(0xFF284578),
                          fontWeight: FontWeight.w600,
                        ),
                      ),
                    ),
                    Text(
                      '本机保存',
                      style: theme.textTheme.labelSmall?.copyWith(
                        color: const Color(0xFF526172),
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _bodyController,
                  minLines: 6,
                  maxLines: null,
                  maxLength: 5000,
                  autofocus: true,
                  textInputAction: TextInputAction.newline,
                  decoration: const InputDecoration(
                    hintText: '粘贴文字或链接，或添加一条语音…',
                    border: InputBorder.none,
                    hintStyle: TextStyle(color: Color(0xFF8B98A8)),
                  ),
                  style: theme.textTheme.bodyMedium?.copyWith(height: 1.6),
                ),
              ],
            ),
          ),
          if (_attachments.isNotEmpty) ...[
            const SizedBox(height: 14),
            Text(
              '附件',
              style: theme.textTheme.labelLarge?.copyWith(
                color: const Color(0xFF526172),
                fontWeight: FontWeight.w600,
              ),
            ),
            const SizedBox(height: 8),
            Container(
              decoration: BoxDecoration(
                color: theme.colorScheme.surface,
                borderRadius: BorderRadius.circular(14),
                border: Border.all(color: const Color(0xFFE6ECF4)),
              ),
              child: Column(
                children: [
                  for (var index = 0; index < _attachments.length; index++) ...[
                    if (index > 0)
                      const Divider(
                        height: 1,
                        color: Color(0xFFEDF1F7),
                        indent: 12,
                        endIndent: 12,
                      ),
                    _AttachmentRow(
                      item: _attachments[index],
                      onRemove: _saving
                          ? null
                          : () => setState(() => _attachments.removeAt(index)),
                    ),
                  ],
                ],
              ),
            ),
          ],
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _saving ? null : () => _pickFiles(audio: false),
                  icon: const Icon(Icons.attach_file_rounded, size: 18),
                  label: const Text('添加附件'),
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(0, 46),
                    foregroundColor: const Color(0xFF284578),
                    side: const BorderSide(color: Color(0xFFD9E3F0)),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                ),
              ),
              const SizedBox(width: 10),
              Expanded(
                child: OutlinedButton.icon(
                  onPressed: _saving ? null : () => _pickFiles(audio: true),
                  icon: const Icon(Icons.mic_none_rounded, size: 18),
                  label: const Text('导入音频'),
                  style: OutlinedButton.styleFrom(
                    minimumSize: const Size(0, 46),
                    foregroundColor: const Color(0xFF284578),
                    side: const BorderSide(color: Color(0xFFD9E3F0)),
                    shape: RoundedRectangleBorder(
                      borderRadius: BorderRadius.circular(12),
                    ),
                  ),
                ),
              ),
            ],
          ),
          const SizedBox(height: 10),
          Text(
            '附件会复制到 App 私有目录；删除 App 会一起删除，备份功能在 M5 提供。',
            style: theme.textTheme.bodySmall?.copyWith(
              color: const Color(0xFF8B98A8),
              height: 1.5,
            ),
          ),
          if (_error != null) ...[
            const SizedBox(height: 12),
            Container(
              padding: const EdgeInsets.all(10),
              decoration: BoxDecoration(
                color: theme.colorScheme.errorContainer,
                borderRadius: BorderRadius.circular(10),
              ),
              child: Text(
                _error!,
                style: theme.textTheme.bodySmall?.copyWith(
                  color: theme.colorScheme.onErrorContainer,
                ),
              ),
            ),
          ],
        ],
      ),
      bottomNavigationBar: SafeArea(
        minimum: const EdgeInsets.fromLTRB(16, 8, 16, 14),
        child: FilledButton(
          onPressed: _saving ? null : _save,
          style: FilledButton.styleFrom(
            minimumSize: const Size.fromHeight(50),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(13),
            ),
          ),
          child: _saving
              ? const SizedBox(
                  width: 20,
                  height: 20,
                  child: CircularProgressIndicator(
                    strokeWidth: 2,
                    color: Colors.white,
                  ),
                )
              : const Text('保存到本机'),
        ),
      ),
    );
  }

  Future<void> _pickFiles({required bool audio}) async {
    // 用官方 file_selector，而不是第三方 file_picker：
    // file_picker 11 仍依赖旧 Kotlin Gradle 插件，在最新 Flutter 上会导致
    // GeneratedPluginRegistrant 找不到 FilePickerPlugin。
    // file_selector 由 Flutter 团队维护，安卓、Windows、iOS 的平台实现都随版本更新。
    final typeGroup = XTypeGroup(
      label: audio ? '音频' : '所有文件',
      mimeTypes: audio ? const ['audio/*'] : null,
    );

    try {
      List<XFile> files;
      if (audio) {
        final file = await openFile(acceptedTypeGroups: [typeGroup]);
        files = file == null ? const [] : [file];
      } else {
        files = await openFiles(acceptedTypeGroups: [typeGroup]);
      }
      if (files.isEmpty) return;

      final picked = <_PickedFile>[];
      for (final file in files) {
        final bytes = await file.readAsBytes();
        picked.add(
          _PickedFile(
            draft: AttachmentDraft(
              fileName: file.name,
              bytes: bytes,
              mimeType: file.mimeType,
              attachmentType: audio ? 'audio' : null,
            ),
            size: bytes.length,
            isAudio: audio,
          ),
        );
      }
      if (!mounted) return;
      setState(() => _attachments.addAll(picked));
    } catch (_) {
      if (!mounted) return;
      setState(() => _error = '无法读取所选文件，请重试');
    }
  }

  Future<void> _save() async {
    final text = _bodyController.text.trim();
    if (text.isEmpty && _attachments.isEmpty) {
      setState(() => _error = '请填写内容或添加附件');
      return;
    }
    setState(() {
      _saving = true;
      _error = null;
    });
    try {
      await ref
          .read(messageRepositoryProvider)
          .addLocalEntry(
            body: text,
            topicId: widget.topic?.topicId,
            attachments: _attachments.map((item) => item.draft).toList(),
          );
      if (!mounted) return;
      Navigator.of(context).pop(true);
    } catch (error) {
      if (!mounted) return;
      setState(() {
        _saving = false;
        _error = error is ArgumentError
            ? error.message?.toString() ?? '保存失败'
            : '保存失败，请稍后重试';
      });
    }
  }
}

class _PickedFile {
  const _PickedFile({
    required this.draft,
    required this.size,
    required this.isAudio,
  });

  final AttachmentDraft draft;
  final int size;
  final bool isAudio;
}

class _AttachmentRow extends StatelessWidget {
  const _AttachmentRow({required this.item, required this.onRemove});

  final _PickedFile item;
  final VoidCallback? onRemove;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.fromLTRB(12, 6, 4, 6),
      child: Row(
        children: [
          Icon(
            item.isAudio
                ? Icons.audiotrack_rounded
                : Icons.insert_drive_file_outlined,
            size: 19,
            color: const Color(0xFF284578),
          ),
          const SizedBox(width: 8),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  item.draft.fileName,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: theme.textTheme.bodySmall?.copyWith(
                    fontWeight: FontWeight.w600,
                  ),
                ),
                Text(
                  '${item.isAudio ? '音频' : '附件'} · ${formatFileSize(item.size)}',
                  style: theme.textTheme.labelSmall?.copyWith(
                    color: const Color(0xFF8B98A8),
                  ),
                ),
              ],
            ),
          ),
          IconButton(
            tooltip: '移除',
            onPressed: onRemove,
            icon: const Icon(Icons.close_rounded, size: 18),
          ),
        ],
      ),
    );
  }
}
