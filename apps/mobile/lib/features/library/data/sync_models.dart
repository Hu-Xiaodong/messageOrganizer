// 移动端与服务端消息同步接口之间的数据模型。
//
// 服务端字段是下划线命名，这里统一转换成语义清晰的 Dart 字段。
// 所有时间在传输时都是 ISO8601 字符串，进入本地库前统一转成 UTC。

class RemoteAttachment {
  const RemoteAttachment({
    required this.attachmentId,
    required this.fileName,
    required this.mimeType,
    required this.fileSize,
    required this.checksum,
    required this.attachmentType,
    required this.expiresAt,
    required this.purgeState,
  });

  final String attachmentId;
  final String fileName;
  final String mimeType;
  final int fileSize;

  /// 服务端算好的 SHA-256。手机下载后重新计算并比对。
  final String checksum;
  final String attachmentType;
  final DateTime expiresAt;
  final String purgeState;

  /// 只有 purged 才是真正过期。
  ///
  /// soft_deleted 只是服务端内部“待清理”标记，14–21 天内仍可下载，
  /// 界面上不能让用户看到“已过期”。
  bool get isExpired => purgeState == 'purged';

  factory RemoteAttachment.fromJson(Map<String, dynamic> json) {
    return RemoteAttachment(
      attachmentId: json['attachment_id'] as String,
      fileName: json['file_name'] as String,
      mimeType: json['mime_type'] as String,
      fileSize: json['file_size'] as int,
      checksum: json['checksum'] as String? ?? '',
      attachmentType: json['attachment_type'] as String,
      expiresAt: DateTime.parse(json['expires_at'] as String).toUtc(),
      purgeState: json['purge_state'] as String,
    );
  }
}

class RemoteTopic {
  const RemoteTopic({
    required this.topicId,
    required this.name,
    required this.origin,
    required this.createdAt,
  });

  final String topicId;
  final String name;
  final String origin;
  final DateTime createdAt;

  factory RemoteTopic.fromJson(Map<String, dynamic> json) {
    return RemoteTopic(
      topicId: json['topic_id'] as String,
      name: json['name'] as String,
      origin: json['origin'] as String,
      createdAt: DateTime.parse(json['created_at'] as String).toUtc(),
    );
  }
}

class RemoteMessage {
  const RemoteMessage({
    required this.messageId,
    required this.wechatMsgId,
    required this.msgType,
    required this.body,
    required this.voiceTranscript,
    required this.occurredAt,
    required this.createdAt,
    required this.updatedAt,
    required this.sortState,
    required this.decision,
    required this.topicId,
    required this.topicName,
    required this.aiConfidence,
    required this.suggestedTopicId,
    required this.suggestedTopicName,
    required this.suggestionReason,
    required this.reviewEnteredAt,
    required this.reviewResolvedAt,
    required this.attachments,
  });

  final String messageId;
  final String wechatMsgId;
  final int msgType;
  final String? body;
  final String? voiceTranscript;
  final DateTime occurredAt;
  final DateTime createdAt;
  final DateTime updatedAt;
  final String sortState;
  final String? decision;
  final String? topicId;
  final String? topicName;
  final double? aiConfidence;
  final String? suggestedTopicId;
  final String? suggestedTopicName;
  final String? suggestionReason;
  final DateTime? reviewEnteredAt;
  final DateTime? reviewResolvedAt;
  final List<RemoteAttachment> attachments;

  /// 把服务端的消息类型映射成设备端类型。
  ///
  /// 微信平台的 msg_type 是数字，不同平台含义不同，不能直接展示。
  /// 这里按“有没有语音转写、有没有附件、正文是不是链接”做稳定映射。
  String get localType {
    if (msgType == 34 || (voiceTranscript?.isNotEmpty ?? false)) {
      return 'wechat_voice';
    }
    final firstAttachment = attachments.isEmpty ? null : attachments.first;
    if (firstAttachment != null) {
      switch (firstAttachment.attachmentType) {
        case 'image':
          return 'image';
        case 'video':
          return 'video';
        case 'audio':
          return 'wechat_voice';
        default:
          return 'file';
      }
    }
    final text = body?.trim() ?? '';
    if (text.startsWith('http://') || text.startsWith('https://')) {
      return 'link';
    }
    return 'text';
  }

  factory RemoteMessage.fromJson(Map<String, dynamic> json) {
    final rawAttachments = json['attachments'] as List<dynamic>? ?? const [];
    return RemoteMessage(
      messageId: json['message_id'] as String,
      wechatMsgId: json['wechat_msg_id'] as String,
      msgType: json['msg_type'] as int,
      body: json['body'] as String?,
      voiceTranscript: json['voice_transcript'] as String?,
      occurredAt: DateTime.parse(json['occurred_at'] as String).toUtc(),
      createdAt: DateTime.parse(json['created_at'] as String).toUtc(),
      updatedAt: DateTime.parse(json['updated_at'] as String).toUtc(),
      sortState: json['sort_state'] as String,
      decision: json['decision'] as String?,
      topicId: json['topic_id'] as String?,
      topicName: json['topic_name'] as String?,
      aiConfidence: (json['ai_confidence'] as num?)?.toDouble(),
      suggestedTopicId: json['suggested_topic_id'] as String?,
      suggestedTopicName: json['suggested_topic_name'] as String?,
      suggestionReason: json['suggestion_reason'] as String?,
      reviewEnteredAt: _parseTime(json['review_entered_at']),
      reviewResolvedAt: _parseTime(json['review_resolved_at']),
      attachments: rawAttachments
          .map((item) => RemoteAttachment.fromJson(item as Map<String, dynamic>))
          .toList(),
    );
  }

  static DateTime? _parseTime(dynamic value) {
    if (value is! String || value.isEmpty) {
      return null;
    }
    return DateTime.parse(value).toUtc();
  }
}

class SyncPage {
  const SyncPage({
    required this.messages,
    required this.topics,
    required this.nextSince,
    required this.nextAfterId,
    required this.hasMore,
    required this.serverTime,
  });

  final List<RemoteMessage> messages;
  final List<RemoteTopic> topics;
  final DateTime? nextSince;
  final String? nextAfterId;
  final bool hasMore;
  final DateTime serverTime;

  factory SyncPage.fromJson(Map<String, dynamic> json) {
    return SyncPage(
      messages: (json['messages'] as List<dynamic>? ?? const [])
          .map((item) => RemoteMessage.fromJson(item as Map<String, dynamic>))
          .toList(),
      topics: (json['topics'] as List<dynamic>? ?? const [])
          .map((item) => RemoteTopic.fromJson(item as Map<String, dynamic>))
          .toList(),
      nextSince: RemoteMessage._parseTime(json['next_since']),
      nextAfterId: json['next_after_id'] as String?,
      hasMore: json['has_more'] as bool? ?? false,
      serverTime: DateTime.parse(json['server_time'] as String).toUtc(),
    );
  }
}

class SyncDecisionResult {
  const SyncDecisionResult({required this.message, required this.topic});

  final RemoteMessage message;
  final RemoteTopic? topic;

  factory SyncDecisionResult.fromJson(Map<String, dynamic> json) {
    final rawTopic = json['topic'];
    return SyncDecisionResult(
      message: RemoteMessage.fromJson(json['message'] as Map<String, dynamic>),
      topic: rawTopic is Map<String, dynamic>
          ? RemoteTopic.fromJson(rawTopic)
          : null,
    );
  }
}
