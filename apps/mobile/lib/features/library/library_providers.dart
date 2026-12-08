import 'dart:async';
import 'dart:io';

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/database/app_database.dart';
import '../../core/database/library_location.dart';
import '../../core/network/api_client.dart';
import '../auth/auth_controller.dart';
import 'data/attachment_download_service.dart';
import 'data/attachments_api.dart';
import 'data/message_repository.dart';
import 'data/messages_api.dart';
import 'data/sync_service.dart';

/// 全局唯一的本地数据库。
///
/// Provider 只在第一次读取时创建，之后所有页面共享同一个连接。
/// ref.onDispose 在 Provider 容器销毁时关闭数据库，避免文件句柄泄漏。
final databaseProvider = Provider<AppDatabase>((ref) {
  final database = AppDatabase();
  ref.onDispose(database.close);
  return database;
});

final messageRepositoryProvider = Provider<MessageRepository>(
  (ref) => MessageRepository(ref.watch(databaseProvider)),
);

final messagesProvider = StreamProvider<List<MessageRow>>(
  (ref) => ref.watch(messageRepositoryProvider).watchAllMessages(),
);

final attachmentsProvider = StreamProvider<List<AttachmentRow>>(
  (ref) => ref.watch(messageRepositoryProvider).watchAttachments(),
);

final localTopicsProvider = StreamProvider<List<TopicRow>>(
  (ref) => ref.watch(messageRepositoryProvider).watchTopics(),
);

/// 页面真正使用的消息视图：把消息、附件、分类名称拼在一起。
///
/// 为什么要组合而不是让数据库 join：
/// - 消息、附件、分类是三个独立的响应式查询，任何一个变化都能触发刷新；
/// - 拼装在内存里完成，几百条消息的开销可以忽略，代码也更容易读。
final messageViewsProvider = Provider<AsyncValue<List<MessageView>>>((ref) {
  final messages = ref.watch(messagesProvider);
  final attachments = ref.watch(attachmentsProvider);
  final topics = ref.watch(localTopicsProvider);

  if (messages.hasError) {
    return AsyncError(messages.error!, messages.stackTrace!);
  }
  if (attachments.hasError) {
    return AsyncError(attachments.error!, attachments.stackTrace!);
  }
  if (topics.hasError) {
    return AsyncError(topics.error!, topics.stackTrace!);
  }
  if (!messages.hasValue || !attachments.hasValue || !topics.hasValue) {
    return const AsyncLoading();
  }

  final attachmentsByMessage = <String, List<AttachmentRow>>{};
  for (final attachment in attachments.requireValue) {
    attachmentsByMessage
        .putIfAbsent(attachment.messageId, () => [])
        .add(attachment);
  }

  final topicsById = {
    for (final topic in topics.requireValue) topic.topicId: topic,
  };

  final views = messages.requireValue.map((message) {
    return MessageView(
      message: message,
      attachments: attachmentsByMessage[message.messageId] ?? const [],
      topic: message.topicId == null ? null : topicsById[message.topicId],
      suggestedTopic: message.suggestedTopicId == null
          ? null
          : topicsById[message.suggestedTopicId],
    );
  }).toList();

  return AsyncData(views);
});

/// 当前“待审核”数量：只统计 AI 拿不准、等用户决定的微信消息。
///
/// 本机新增但还没归类的消息不算“待审核”，
/// 它们还没经过 AI，不能把用户自己刚写的内容塞进审核队列。
final pendingReviewCountProvider = Provider<int>((ref) {
  final views = ref.watch(messageViewsProvider).valueOrNull ?? const [];
  return views.where((view) => view.isReview).length;
});

final syncServiceProvider = Provider<MessageSyncService>(
  (ref) => MessageSyncService(
    ref.watch(messageRepositoryProvider),
    ref.watch(messagesApiProvider),
  ),
);

/// 自动下载开关。默认开启；数据库里没有记录时视为开启。
final autoDownloadProvider = StreamProvider<bool>(
  (ref) => ref.watch(messageRepositoryProvider).watchAutoDownload(),
);

/// 上次备份时间。页面用它显示“尚未备份 / 上次备份：…”。
final lastBackupAtProvider = StreamProvider<DateTime?>(
  (ref) => ref.watch(messageRepositoryProvider).watchLastBackupAt(),
);

final attachmentDownloadServiceProvider = Provider<AttachmentDownloadService>(
  (ref) => AttachmentDownloadService(
    ref.watch(messageRepositoryProvider),
    ref.watch(attachmentsApiProvider),
  ),
);

/// 附件下载状态：页面用它显示“正在保存…”“下载失败”。
class DownloadStatus {
  const DownloadStatus({
    this.isDownloading = false,
    this.saved = 0,
    this.failed = 0,
    this.total = 0,
    this.error,
  });

  final bool isDownloading;
  final int saved;
  final int failed;
  final int total;
  final String? error;
}

final attachmentDownloadControllerProvider =
    NotifierProvider<AttachmentDownloadController, DownloadStatus>(
  AttachmentDownloadController.new,
);

/// 附件下载控制器。
///
/// 两个入口：
/// - 自动下载：同步成功后如果开关开启，后台悄悄把新附件保存到本机；
/// - 手动下载：用户在消息行点“保存”或“立即下载全部”。
class AttachmentDownloadController extends Notifier<DownloadStatus> {
  bool _running = false;

  @override
  DownloadStatus build() => const DownloadStatus();

  Future<DownloadSummary?> downloadAll({bool silent = false}) async {
    if (_running) return null;
    final auth = ref.read(authControllerProvider).valueOrNull;
    if (auth?.user == null) {
      if (!silent) state = const DownloadStatus(error: '登录后才能下载云端附件');
      return null;
    }

    _running = true;
    state = const DownloadStatus(isDownloading: true);
    try {
      final summary = await ref
          .read(attachmentDownloadServiceProvider)
          .downloadPending(
            onProgress: (done, total) {
              state = DownloadStatus(
                isDownloading: true,
                saved: state.saved,
                failed: state.failed,
                total: total,
              );
            },
          );
      state = DownloadStatus(
        isDownloading: false,
        saved: summary.saved,
        failed: summary.failed,
        total: summary.total,
        // 自动下载失败不显示红色错误：网络抖动时每次同步都弹错误会非常烦。
        // 手动下载仍保留错误提示，让用户知道这次为什么没保存。
        error: silent ? null : summary.lastError,
      );
      return summary;
    } catch (error) {
      state = DownloadStatus(
        isDownloading: false,
        error: silent ? null : _messageOf(error),
      );
      return null;
    } finally {
      _running = false;
    }
  }

  /// 同步成功后调用。silent=true 表示失败不弹提示，避免网络差时反复打扰。
  Future<void> autoDownload() async {
    final enabled = await ref.read(messageRepositoryProvider).isAutoDownloadEnabled();
    if (!enabled) return;
    await downloadAll(silent: true);
  }

  Future<bool> downloadOne(AttachmentRow attachment) async {
    final auth = ref.read(authControllerProvider).valueOrNull;
    if (auth?.user == null) {
      state = const DownloadStatus(error: '登录后才能下载云端附件');
      return false;
    }
    state = const DownloadStatus(isDownloading: true);
    try {
      await ref.read(attachmentDownloadServiceProvider).downloadOne(attachment);
      state = const DownloadStatus(saved: 1, total: 1);
      return true;
    } catch (error) {
      state = DownloadStatus(error: _messageOf(error));
      return false;
    }
  }

  String _messageOf(Object error) {
    if (error is ApiException) return error.message;
    return error.toString().replaceFirst(RegExp(r'^\w+: '), '');
  }
}

/// 本地存储页需要的统计信息。
class LibraryStats {
  const LibraryStats({
    required this.rootPath,
    required this.messageCount,
    required this.attachmentCount,
    required this.pendingAttachmentCount,
    required this.databaseBytes,
    required this.attachmentBytes,
  });

  final String rootPath;
  final int messageCount;
  final int attachmentCount;
  final int pendingAttachmentCount;
  final int databaseBytes;
  final int attachmentBytes;

  int get totalBytes => databaseBytes + attachmentBytes;

  bool get isEmpty => messageCount == 0;
}

final libraryStatsProvider = FutureProvider.autoDispose<LibraryStats>((ref) async {
  final repository = ref.watch(messageRepositoryProvider);
  final messages = await repository.countMessages();
  final attachments = await repository.allAttachments();
  final pending = attachments
      .where((item) => item.localPath.isEmpty && item.purgeState != 'purged')
      .length;

  final databaseFile = File(LibraryLocation.databasePath);
  var databaseBytes = 0;
  if (await databaseFile.exists()) {
    databaseBytes = await databaseFile.length();
  }

  var attachmentBytes = 0;
  final folder = Directory(LibraryLocation.attachmentsPath);
  if (await folder.exists()) {
    await for (final entity in folder.list(recursive: true)) {
      if (entity is File) {
        attachmentBytes += await entity.length();
      }
    }
  }

  return LibraryStats(
    rootPath: LibraryLocation.rootPath,
    messageCount: messages,
    attachmentCount: attachments.length,
    pendingAttachmentCount: pending,
    databaseBytes: databaseBytes,
    attachmentBytes: attachmentBytes,
  );
});

/// 同步状态：页面用它显示进度、错误和“还有几条离线决定没上报”。
class SyncStatus {
  const SyncStatus({
    this.isSyncing = false,
    this.lastSyncedAt,
    this.pendingCount = 0,
    this.error,
    this.pulled = 0,
    this.uploaded = 0,
    this.hasSynced = false,
  });

  final bool isSyncing;
  final DateTime? lastSyncedAt;
  final int pendingCount;
  final String? error;
  final int pulled;
  final int uploaded;
  final bool hasSynced;

  SyncStatus copyWith({
    bool? isSyncing,
    DateTime? lastSyncedAt,
    int? pendingCount,
    String? error,
    bool clearError = false,
    int? pulled,
    int? uploaded,
    bool? hasSynced,
  }) {
    return SyncStatus(
      isSyncing: isSyncing ?? this.isSyncing,
      lastSyncedAt: lastSyncedAt ?? this.lastSyncedAt,
      pendingCount: pendingCount ?? this.pendingCount,
      error: clearError ? null : (error ?? this.error),
      pulled: pulled ?? this.pulled,
      uploaded: uploaded ?? this.uploaded,
      hasSynced: hasSynced ?? this.hasSynced,
    );
  }
}

final syncControllerProvider = NotifierProvider<SyncController, SyncStatus>(
  SyncController.new,
);

/// 同步控制器。
///
/// 负责三件事：
/// 1. 登录后自动同步一次；
/// 2. 下拉刷新/手动同步；
/// 3. 把异常翻译成页面能显示的中文提示。
class SyncController extends Notifier<SyncStatus> {
  /// 同步进行中又收到新的同步请求时，记下来，等当前同步结束再跑一次。
  /// 典型场景：用户连续处理两条未归类消息，第二次请求不能因为“正在同步”被丢掉。
  bool _rerunRequested = false;

  @override
  SyncStatus build() {
    ref.listen(authControllerProvider, (previous, next) {
      final authenticated = next.valueOrNull?.isAuthenticated ?? false;
      if (authenticated) {
        // 登录态恢复完成后自动拉一次。用 microtask 避免在 build 期间改状态。
        Future.microtask(sync);
      } else if (previous?.valueOrNull?.isAuthenticated == true) {
        state = const SyncStatus();
      }
    });

    Future.microtask(_loadLocalMeta);
    if (ref.read(authControllerProvider).valueOrNull?.isAuthenticated == true) {
      Future.microtask(sync);
    }
    return const SyncStatus();
  }

  Future<void> _loadLocalMeta() async {
    final repository = ref.read(messageRepositoryProvider);
    final last = await repository.readLastSyncAt();
    final outbox = await repository.readOutbox();
    state = state.copyWith(
      lastSyncedAt: last,
      pendingCount: outbox.length,
      hasSynced: last != null,
    );
  }

  /// 执行同步。页面可以在下拉刷新时直接 await 它。
  Future<void> sync() async {
    if (state.isSyncing) {
      _rerunRequested = true;
      return;
    }
    final auth = ref.read(authControllerProvider).valueOrNull;
    if (auth == null || auth.user == null) {
      // 未登录时只维护本机数据，不提示“同步失败”，避免打扰本机用户。
      final pending = await ref.read(messageRepositoryProvider).readOutbox();
      state = state.copyWith(pendingCount: pending.length);
      return;
    }

    state = state.copyWith(isSyncing: true, clearError: true);
    try {
      final summary = await ref
          .read(syncServiceProvider)
          .sync(userId: auth.user!.userId);
      state = SyncStatus(
        isSyncing: false,
        lastSyncedAt: DateTime.now(),
        pendingCount: summary.pendingCount,
        pulled: summary.pulled,
        uploaded: summary.uploaded,
        hasSynced: true,
      );
      // 同步完成后按需把新附件保存到本机。
      // 不 await：附件下载可能很慢，不能挡住“同步完成”的界面反馈。
      unawaited(
        ref.read(attachmentDownloadControllerProvider.notifier).autoDownload(),
      );
    } catch (error) {
      final pending = await ref.read(messageRepositoryProvider).readOutbox();
      state = state.copyWith(
        isSyncing: false,
        pendingCount: pending.length,
        error: _friendlyError(error),
      );
    } finally {
      if (_rerunRequested) {
        _rerunRequested = false;
        Future.microtask(sync);
      }
    }
  }

  String _friendlyError(Object error) {
    if (error is ApiException) {
      return error.message;
    }
    return '同步失败，请检查网络后重试';
  }
}

/// 页面展示用的消息视图。
class MessageView {
  const MessageView({
    required this.message,
    required this.attachments,
    required this.topic,
    required this.suggestedTopic,
  });

  final MessageRow message;
  final List<AttachmentRow> attachments;
  final TopicRow? topic;
  final TopicRow? suggestedTopic;

  bool get isReview => message.sortState == 'review';
  bool get isIgnored => message.sortState == 'ignored';
  bool get isLocal => message.source == 'local';
  bool get isWechat => message.source == 'wechat';
  bool get canRestore => isIgnored && isWechat;
  bool get hasSuggestion => suggestedTopic != null;

  DateTime get occurredLocal => DateTime.parse(message.occurredAt).toLocal();

  String get previewText {
    final body = message.body?.trim() ?? '';
    if (body.isNotEmpty) return body;
    // 微信语音的正文可能为空，真正可读的内容在转写文本里。
    final transcript = message.voiceTranscript?.trim() ?? '';
    if (transcript.isNotEmpty) return transcript;
    if (attachments.isNotEmpty) return attachments.first.fileName;
    return '';
  }

  /// 列表里正文是否需要折叠成两行。
  ///
  /// 判断依据是“换行符数量 + 估算的显示宽度”，不依赖具体字体度量：
  /// - 有 3 行及以上显式换行，肯定超过两行；
  /// - 没有换行但字符数很多，也几乎一定超过两行。
  ///
  /// 为什么不用 TextPainter 精确测量：
  /// 渲染期间做文本排版会带来额外开销，滚动长列表时容易掉帧。
  /// 这里宁可保守（偶尔多显示“全文”链接），也不要在滚动时卡顿。
  bool get hasMoreThanTwoLines {
    final text = previewText;
    if (text.isEmpty) return false;
    final lines = text.split('\n');
    if (lines.length >= 3) return true;
    if (lines.length == 2) {
      // 两行换行也可能是两行短句，按最长的两段估算总宽度。
      if (lines[0].length + lines[1].length > 60) return true;
    }
    // 中文按每行约 20–22 字估算（14 号字、手机宽度、扣除图标与时间列）。
    return text.length > 44;
  }

  String get typeLabel {
    if (message.type == 'wechat_voice') return '语音';
    if (message.type == 'link') return '链接';
    if (message.type == 'image') return '图片';
    if (message.type == 'video') return '视频';
    if (message.type == 'wechat_test') return '测试消息';
    if (message.type == 'file') {
      if (attachments.any((item) => item.attachmentType == 'audio')) {
        return '语音';
      }
      return '附件';
    }
    return '文本';
  }

  String get statusLabel {
    if (topic != null) return topic!.name;
    if (isIgnored) return '不归类';
    if (isReview) return '待审核';
    return '待归类';
  }

  /// 消息行下方的状态颜色：未处理用琥珀色，已归类不强调。
  bool get needsAttention => topic == null;
}
