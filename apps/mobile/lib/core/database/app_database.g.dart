// GENERATED CODE - DO NOT MODIFY BY HAND

part of 'app_database.dart';

// ignore_for_file: type=lint
class $MessagesTable extends Messages
    with TableInfo<$MessagesTable, MessageRow> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $MessagesTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _messageIdMeta = const VerificationMeta(
    'messageId',
  );
  @override
  late final GeneratedColumn<String> messageId = GeneratedColumn<String>(
    'message_id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _seqNoMeta = const VerificationMeta('seqNo');
  @override
  late final GeneratedColumn<int> seqNo = GeneratedColumn<int>(
    'seq_no',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _sourceMeta = const VerificationMeta('source');
  @override
  late final GeneratedColumn<String> source = GeneratedColumn<String>(
    'source',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _typeMeta = const VerificationMeta('type');
  @override
  late final GeneratedColumn<String> type = GeneratedColumn<String>(
    'type',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _bodyMeta = const VerificationMeta('body');
  @override
  late final GeneratedColumn<String> body = GeneratedColumn<String>(
    'body',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _voiceTranscriptMeta = const VerificationMeta(
    'voiceTranscript',
  );
  @override
  late final GeneratedColumn<String> voiceTranscript = GeneratedColumn<String>(
    'voice_transcript',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _occurredAtMeta = const VerificationMeta(
    'occurredAt',
  );
  @override
  late final GeneratedColumn<String> occurredAt = GeneratedColumn<String>(
    'occurred_at',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _createdAtMeta = const VerificationMeta(
    'createdAt',
  );
  @override
  late final GeneratedColumn<String> createdAt = GeneratedColumn<String>(
    'created_at',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _topicIdMeta = const VerificationMeta(
    'topicId',
  );
  @override
  late final GeneratedColumn<String> topicId = GeneratedColumn<String>(
    'topic_id',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _sortStateMeta = const VerificationMeta(
    'sortState',
  );
  @override
  late final GeneratedColumn<String> sortState = GeneratedColumn<String>(
    'sort_state',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
    defaultValue: const Constant('pending_ai'),
  );
  static const VerificationMeta _decisionMeta = const VerificationMeta(
    'decision',
  );
  @override
  late final GeneratedColumn<String> decision = GeneratedColumn<String>(
    'decision',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _aiConfidenceMeta = const VerificationMeta(
    'aiConfidence',
  );
  @override
  late final GeneratedColumn<double> aiConfidence = GeneratedColumn<double>(
    'ai_confidence',
    aliasedName,
    true,
    type: DriftSqlType.double,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _suggestedTopicIdMeta = const VerificationMeta(
    'suggestedTopicId',
  );
  @override
  late final GeneratedColumn<String> suggestedTopicId = GeneratedColumn<String>(
    'suggested_topic_id',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _suggestionReasonMeta = const VerificationMeta(
    'suggestionReason',
  );
  @override
  late final GeneratedColumn<String> suggestionReason = GeneratedColumn<String>(
    'suggestion_reason',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _reviewEnteredAtMeta = const VerificationMeta(
    'reviewEnteredAt',
  );
  @override
  late final GeneratedColumn<String> reviewEnteredAt = GeneratedColumn<String>(
    'review_entered_at',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _reviewResolvedAtMeta = const VerificationMeta(
    'reviewResolvedAt',
  );
  @override
  late final GeneratedColumn<String> reviewResolvedAt = GeneratedColumn<String>(
    'review_resolved_at',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _wechatMsgIdMeta = const VerificationMeta(
    'wechatMsgId',
  );
  @override
  late final GeneratedColumn<String> wechatMsgId = GeneratedColumn<String>(
    'wechat_msg_id',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _attachmentSavedMeta = const VerificationMeta(
    'attachmentSaved',
  );
  @override
  late final GeneratedColumn<bool> attachmentSaved = GeneratedColumn<bool>(
    'attachment_saved',
    aliasedName,
    false,
    type: DriftSqlType.bool,
    requiredDuringInsert: false,
    defaultConstraints: GeneratedColumn.constraintIsAlways(
      'CHECK ("attachment_saved" IN (0, 1))',
    ),
    defaultValue: const Constant(false),
  );
  @override
  List<GeneratedColumn> get $columns => [
    messageId,
    seqNo,
    source,
    type,
    body,
    voiceTranscript,
    occurredAt,
    createdAt,
    topicId,
    sortState,
    decision,
    aiConfidence,
    suggestedTopicId,
    suggestionReason,
    reviewEnteredAt,
    reviewResolvedAt,
    wechatMsgId,
    attachmentSaved,
  ];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'messages';
  @override
  VerificationContext validateIntegrity(
    Insertable<MessageRow> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('message_id')) {
      context.handle(
        _messageIdMeta,
        messageId.isAcceptableOrUnknown(data['message_id']!, _messageIdMeta),
      );
    } else if (isInserting) {
      context.missing(_messageIdMeta);
    }
    if (data.containsKey('seq_no')) {
      context.handle(
        _seqNoMeta,
        seqNo.isAcceptableOrUnknown(data['seq_no']!, _seqNoMeta),
      );
    } else if (isInserting) {
      context.missing(_seqNoMeta);
    }
    if (data.containsKey('source')) {
      context.handle(
        _sourceMeta,
        source.isAcceptableOrUnknown(data['source']!, _sourceMeta),
      );
    } else if (isInserting) {
      context.missing(_sourceMeta);
    }
    if (data.containsKey('type')) {
      context.handle(
        _typeMeta,
        type.isAcceptableOrUnknown(data['type']!, _typeMeta),
      );
    } else if (isInserting) {
      context.missing(_typeMeta);
    }
    if (data.containsKey('body')) {
      context.handle(
        _bodyMeta,
        body.isAcceptableOrUnknown(data['body']!, _bodyMeta),
      );
    }
    if (data.containsKey('voice_transcript')) {
      context.handle(
        _voiceTranscriptMeta,
        voiceTranscript.isAcceptableOrUnknown(
          data['voice_transcript']!,
          _voiceTranscriptMeta,
        ),
      );
    }
    if (data.containsKey('occurred_at')) {
      context.handle(
        _occurredAtMeta,
        occurredAt.isAcceptableOrUnknown(data['occurred_at']!, _occurredAtMeta),
      );
    } else if (isInserting) {
      context.missing(_occurredAtMeta);
    }
    if (data.containsKey('created_at')) {
      context.handle(
        _createdAtMeta,
        createdAt.isAcceptableOrUnknown(data['created_at']!, _createdAtMeta),
      );
    } else if (isInserting) {
      context.missing(_createdAtMeta);
    }
    if (data.containsKey('topic_id')) {
      context.handle(
        _topicIdMeta,
        topicId.isAcceptableOrUnknown(data['topic_id']!, _topicIdMeta),
      );
    }
    if (data.containsKey('sort_state')) {
      context.handle(
        _sortStateMeta,
        sortState.isAcceptableOrUnknown(data['sort_state']!, _sortStateMeta),
      );
    }
    if (data.containsKey('decision')) {
      context.handle(
        _decisionMeta,
        decision.isAcceptableOrUnknown(data['decision']!, _decisionMeta),
      );
    }
    if (data.containsKey('ai_confidence')) {
      context.handle(
        _aiConfidenceMeta,
        aiConfidence.isAcceptableOrUnknown(
          data['ai_confidence']!,
          _aiConfidenceMeta,
        ),
      );
    }
    if (data.containsKey('suggested_topic_id')) {
      context.handle(
        _suggestedTopicIdMeta,
        suggestedTopicId.isAcceptableOrUnknown(
          data['suggested_topic_id']!,
          _suggestedTopicIdMeta,
        ),
      );
    }
    if (data.containsKey('suggestion_reason')) {
      context.handle(
        _suggestionReasonMeta,
        suggestionReason.isAcceptableOrUnknown(
          data['suggestion_reason']!,
          _suggestionReasonMeta,
        ),
      );
    }
    if (data.containsKey('review_entered_at')) {
      context.handle(
        _reviewEnteredAtMeta,
        reviewEnteredAt.isAcceptableOrUnknown(
          data['review_entered_at']!,
          _reviewEnteredAtMeta,
        ),
      );
    }
    if (data.containsKey('review_resolved_at')) {
      context.handle(
        _reviewResolvedAtMeta,
        reviewResolvedAt.isAcceptableOrUnknown(
          data['review_resolved_at']!,
          _reviewResolvedAtMeta,
        ),
      );
    }
    if (data.containsKey('wechat_msg_id')) {
      context.handle(
        _wechatMsgIdMeta,
        wechatMsgId.isAcceptableOrUnknown(
          data['wechat_msg_id']!,
          _wechatMsgIdMeta,
        ),
      );
    }
    if (data.containsKey('attachment_saved')) {
      context.handle(
        _attachmentSavedMeta,
        attachmentSaved.isAcceptableOrUnknown(
          data['attachment_saved']!,
          _attachmentSavedMeta,
        ),
      );
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {messageId};
  @override
  MessageRow map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return MessageRow(
      messageId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}message_id'],
      )!,
      seqNo: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}seq_no'],
      )!,
      source: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}source'],
      )!,
      type: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}type'],
      )!,
      body: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}body'],
      ),
      voiceTranscript: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}voice_transcript'],
      ),
      occurredAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}occurred_at'],
      )!,
      createdAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}created_at'],
      )!,
      topicId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}topic_id'],
      ),
      sortState: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}sort_state'],
      )!,
      decision: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}decision'],
      ),
      aiConfidence: attachedDatabase.typeMapping.read(
        DriftSqlType.double,
        data['${effectivePrefix}ai_confidence'],
      ),
      suggestedTopicId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}suggested_topic_id'],
      ),
      suggestionReason: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}suggestion_reason'],
      ),
      reviewEnteredAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}review_entered_at'],
      ),
      reviewResolvedAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}review_resolved_at'],
      ),
      wechatMsgId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}wechat_msg_id'],
      ),
      attachmentSaved: attachedDatabase.typeMapping.read(
        DriftSqlType.bool,
        data['${effectivePrefix}attachment_saved'],
      )!,
    );
  }

  @override
  $MessagesTable createAlias(String alias) {
    return $MessagesTable(attachedDatabase, alias);
  }
}

class MessageRow extends DataClass implements Insertable<MessageRow> {
  final String messageId;

  /// 本地自增序号。迁移资料库目录时 rowid 可能变化，业务排序不能依赖 rowid。
  /// 同一时间戳有多条消息时，用它做稳定兜底排序。
  final int seqNo;

  /// local：App 内新增；wechat：从服务端同步下来的微信消息。
  final String source;

  /// text / link / image / file / video / wechat_voice / wechat_test。
  final String type;
  final String? body;
  final String? voiceTranscript;

  /// 消息在微信里发生的时间（UTC ISO8601）。
  final String occurredAt;
  final String createdAt;
  final String? topicId;

  /// pending_ai / auto_sorted / manual_sorted / review / ignored。
  final String sortState;

  /// accept / reselect / new_topic / ignore；NULL 表示用户还没处理。
  final String? decision;
  final double? aiConfidence;
  final String? suggestedTopicId;
  final String? suggestionReason;
  final String? reviewEnteredAt;
  final String? reviewResolvedAt;

  /// 微信消息 ID。唯一约束由同步仓库在写入时按 ID 去重保证。
  final String? wechatMsgId;

  /// 附件是否已经保存到本机。M4 同步只保存元数据，真正的下载在 M5。
  final bool attachmentSaved;
  const MessageRow({
    required this.messageId,
    required this.seqNo,
    required this.source,
    required this.type,
    this.body,
    this.voiceTranscript,
    required this.occurredAt,
    required this.createdAt,
    this.topicId,
    required this.sortState,
    this.decision,
    this.aiConfidence,
    this.suggestedTopicId,
    this.suggestionReason,
    this.reviewEnteredAt,
    this.reviewResolvedAt,
    this.wechatMsgId,
    required this.attachmentSaved,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['message_id'] = Variable<String>(messageId);
    map['seq_no'] = Variable<int>(seqNo);
    map['source'] = Variable<String>(source);
    map['type'] = Variable<String>(type);
    if (!nullToAbsent || body != null) {
      map['body'] = Variable<String>(body);
    }
    if (!nullToAbsent || voiceTranscript != null) {
      map['voice_transcript'] = Variable<String>(voiceTranscript);
    }
    map['occurred_at'] = Variable<String>(occurredAt);
    map['created_at'] = Variable<String>(createdAt);
    if (!nullToAbsent || topicId != null) {
      map['topic_id'] = Variable<String>(topicId);
    }
    map['sort_state'] = Variable<String>(sortState);
    if (!nullToAbsent || decision != null) {
      map['decision'] = Variable<String>(decision);
    }
    if (!nullToAbsent || aiConfidence != null) {
      map['ai_confidence'] = Variable<double>(aiConfidence);
    }
    if (!nullToAbsent || suggestedTopicId != null) {
      map['suggested_topic_id'] = Variable<String>(suggestedTopicId);
    }
    if (!nullToAbsent || suggestionReason != null) {
      map['suggestion_reason'] = Variable<String>(suggestionReason);
    }
    if (!nullToAbsent || reviewEnteredAt != null) {
      map['review_entered_at'] = Variable<String>(reviewEnteredAt);
    }
    if (!nullToAbsent || reviewResolvedAt != null) {
      map['review_resolved_at'] = Variable<String>(reviewResolvedAt);
    }
    if (!nullToAbsent || wechatMsgId != null) {
      map['wechat_msg_id'] = Variable<String>(wechatMsgId);
    }
    map['attachment_saved'] = Variable<bool>(attachmentSaved);
    return map;
  }

  MessagesCompanion toCompanion(bool nullToAbsent) {
    return MessagesCompanion(
      messageId: Value(messageId),
      seqNo: Value(seqNo),
      source: Value(source),
      type: Value(type),
      body: body == null && nullToAbsent ? const Value.absent() : Value(body),
      voiceTranscript: voiceTranscript == null && nullToAbsent
          ? const Value.absent()
          : Value(voiceTranscript),
      occurredAt: Value(occurredAt),
      createdAt: Value(createdAt),
      topicId: topicId == null && nullToAbsent
          ? const Value.absent()
          : Value(topicId),
      sortState: Value(sortState),
      decision: decision == null && nullToAbsent
          ? const Value.absent()
          : Value(decision),
      aiConfidence: aiConfidence == null && nullToAbsent
          ? const Value.absent()
          : Value(aiConfidence),
      suggestedTopicId: suggestedTopicId == null && nullToAbsent
          ? const Value.absent()
          : Value(suggestedTopicId),
      suggestionReason: suggestionReason == null && nullToAbsent
          ? const Value.absent()
          : Value(suggestionReason),
      reviewEnteredAt: reviewEnteredAt == null && nullToAbsent
          ? const Value.absent()
          : Value(reviewEnteredAt),
      reviewResolvedAt: reviewResolvedAt == null && nullToAbsent
          ? const Value.absent()
          : Value(reviewResolvedAt),
      wechatMsgId: wechatMsgId == null && nullToAbsent
          ? const Value.absent()
          : Value(wechatMsgId),
      attachmentSaved: Value(attachmentSaved),
    );
  }

  factory MessageRow.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return MessageRow(
      messageId: serializer.fromJson<String>(json['messageId']),
      seqNo: serializer.fromJson<int>(json['seqNo']),
      source: serializer.fromJson<String>(json['source']),
      type: serializer.fromJson<String>(json['type']),
      body: serializer.fromJson<String?>(json['body']),
      voiceTranscript: serializer.fromJson<String?>(json['voiceTranscript']),
      occurredAt: serializer.fromJson<String>(json['occurredAt']),
      createdAt: serializer.fromJson<String>(json['createdAt']),
      topicId: serializer.fromJson<String?>(json['topicId']),
      sortState: serializer.fromJson<String>(json['sortState']),
      decision: serializer.fromJson<String?>(json['decision']),
      aiConfidence: serializer.fromJson<double?>(json['aiConfidence']),
      suggestedTopicId: serializer.fromJson<String?>(json['suggestedTopicId']),
      suggestionReason: serializer.fromJson<String?>(json['suggestionReason']),
      reviewEnteredAt: serializer.fromJson<String?>(json['reviewEnteredAt']),
      reviewResolvedAt: serializer.fromJson<String?>(json['reviewResolvedAt']),
      wechatMsgId: serializer.fromJson<String?>(json['wechatMsgId']),
      attachmentSaved: serializer.fromJson<bool>(json['attachmentSaved']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'messageId': serializer.toJson<String>(messageId),
      'seqNo': serializer.toJson<int>(seqNo),
      'source': serializer.toJson<String>(source),
      'type': serializer.toJson<String>(type),
      'body': serializer.toJson<String?>(body),
      'voiceTranscript': serializer.toJson<String?>(voiceTranscript),
      'occurredAt': serializer.toJson<String>(occurredAt),
      'createdAt': serializer.toJson<String>(createdAt),
      'topicId': serializer.toJson<String?>(topicId),
      'sortState': serializer.toJson<String>(sortState),
      'decision': serializer.toJson<String?>(decision),
      'aiConfidence': serializer.toJson<double?>(aiConfidence),
      'suggestedTopicId': serializer.toJson<String?>(suggestedTopicId),
      'suggestionReason': serializer.toJson<String?>(suggestionReason),
      'reviewEnteredAt': serializer.toJson<String?>(reviewEnteredAt),
      'reviewResolvedAt': serializer.toJson<String?>(reviewResolvedAt),
      'wechatMsgId': serializer.toJson<String?>(wechatMsgId),
      'attachmentSaved': serializer.toJson<bool>(attachmentSaved),
    };
  }

  MessageRow copyWith({
    String? messageId,
    int? seqNo,
    String? source,
    String? type,
    Value<String?> body = const Value.absent(),
    Value<String?> voiceTranscript = const Value.absent(),
    String? occurredAt,
    String? createdAt,
    Value<String?> topicId = const Value.absent(),
    String? sortState,
    Value<String?> decision = const Value.absent(),
    Value<double?> aiConfidence = const Value.absent(),
    Value<String?> suggestedTopicId = const Value.absent(),
    Value<String?> suggestionReason = const Value.absent(),
    Value<String?> reviewEnteredAt = const Value.absent(),
    Value<String?> reviewResolvedAt = const Value.absent(),
    Value<String?> wechatMsgId = const Value.absent(),
    bool? attachmentSaved,
  }) => MessageRow(
    messageId: messageId ?? this.messageId,
    seqNo: seqNo ?? this.seqNo,
    source: source ?? this.source,
    type: type ?? this.type,
    body: body.present ? body.value : this.body,
    voiceTranscript: voiceTranscript.present
        ? voiceTranscript.value
        : this.voiceTranscript,
    occurredAt: occurredAt ?? this.occurredAt,
    createdAt: createdAt ?? this.createdAt,
    topicId: topicId.present ? topicId.value : this.topicId,
    sortState: sortState ?? this.sortState,
    decision: decision.present ? decision.value : this.decision,
    aiConfidence: aiConfidence.present ? aiConfidence.value : this.aiConfidence,
    suggestedTopicId: suggestedTopicId.present
        ? suggestedTopicId.value
        : this.suggestedTopicId,
    suggestionReason: suggestionReason.present
        ? suggestionReason.value
        : this.suggestionReason,
    reviewEnteredAt: reviewEnteredAt.present
        ? reviewEnteredAt.value
        : this.reviewEnteredAt,
    reviewResolvedAt: reviewResolvedAt.present
        ? reviewResolvedAt.value
        : this.reviewResolvedAt,
    wechatMsgId: wechatMsgId.present ? wechatMsgId.value : this.wechatMsgId,
    attachmentSaved: attachmentSaved ?? this.attachmentSaved,
  );
  MessageRow copyWithCompanion(MessagesCompanion data) {
    return MessageRow(
      messageId: data.messageId.present ? data.messageId.value : this.messageId,
      seqNo: data.seqNo.present ? data.seqNo.value : this.seqNo,
      source: data.source.present ? data.source.value : this.source,
      type: data.type.present ? data.type.value : this.type,
      body: data.body.present ? data.body.value : this.body,
      voiceTranscript: data.voiceTranscript.present
          ? data.voiceTranscript.value
          : this.voiceTranscript,
      occurredAt: data.occurredAt.present
          ? data.occurredAt.value
          : this.occurredAt,
      createdAt: data.createdAt.present ? data.createdAt.value : this.createdAt,
      topicId: data.topicId.present ? data.topicId.value : this.topicId,
      sortState: data.sortState.present ? data.sortState.value : this.sortState,
      decision: data.decision.present ? data.decision.value : this.decision,
      aiConfidence: data.aiConfidence.present
          ? data.aiConfidence.value
          : this.aiConfidence,
      suggestedTopicId: data.suggestedTopicId.present
          ? data.suggestedTopicId.value
          : this.suggestedTopicId,
      suggestionReason: data.suggestionReason.present
          ? data.suggestionReason.value
          : this.suggestionReason,
      reviewEnteredAt: data.reviewEnteredAt.present
          ? data.reviewEnteredAt.value
          : this.reviewEnteredAt,
      reviewResolvedAt: data.reviewResolvedAt.present
          ? data.reviewResolvedAt.value
          : this.reviewResolvedAt,
      wechatMsgId: data.wechatMsgId.present
          ? data.wechatMsgId.value
          : this.wechatMsgId,
      attachmentSaved: data.attachmentSaved.present
          ? data.attachmentSaved.value
          : this.attachmentSaved,
    );
  }

  @override
  String toString() {
    return (StringBuffer('MessageRow(')
          ..write('messageId: $messageId, ')
          ..write('seqNo: $seqNo, ')
          ..write('source: $source, ')
          ..write('type: $type, ')
          ..write('body: $body, ')
          ..write('voiceTranscript: $voiceTranscript, ')
          ..write('occurredAt: $occurredAt, ')
          ..write('createdAt: $createdAt, ')
          ..write('topicId: $topicId, ')
          ..write('sortState: $sortState, ')
          ..write('decision: $decision, ')
          ..write('aiConfidence: $aiConfidence, ')
          ..write('suggestedTopicId: $suggestedTopicId, ')
          ..write('suggestionReason: $suggestionReason, ')
          ..write('reviewEnteredAt: $reviewEnteredAt, ')
          ..write('reviewResolvedAt: $reviewResolvedAt, ')
          ..write('wechatMsgId: $wechatMsgId, ')
          ..write('attachmentSaved: $attachmentSaved')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(
    messageId,
    seqNo,
    source,
    type,
    body,
    voiceTranscript,
    occurredAt,
    createdAt,
    topicId,
    sortState,
    decision,
    aiConfidence,
    suggestedTopicId,
    suggestionReason,
    reviewEnteredAt,
    reviewResolvedAt,
    wechatMsgId,
    attachmentSaved,
  );
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is MessageRow &&
          other.messageId == this.messageId &&
          other.seqNo == this.seqNo &&
          other.source == this.source &&
          other.type == this.type &&
          other.body == this.body &&
          other.voiceTranscript == this.voiceTranscript &&
          other.occurredAt == this.occurredAt &&
          other.createdAt == this.createdAt &&
          other.topicId == this.topicId &&
          other.sortState == this.sortState &&
          other.decision == this.decision &&
          other.aiConfidence == this.aiConfidence &&
          other.suggestedTopicId == this.suggestedTopicId &&
          other.suggestionReason == this.suggestionReason &&
          other.reviewEnteredAt == this.reviewEnteredAt &&
          other.reviewResolvedAt == this.reviewResolvedAt &&
          other.wechatMsgId == this.wechatMsgId &&
          other.attachmentSaved == this.attachmentSaved);
}

class MessagesCompanion extends UpdateCompanion<MessageRow> {
  final Value<String> messageId;
  final Value<int> seqNo;
  final Value<String> source;
  final Value<String> type;
  final Value<String?> body;
  final Value<String?> voiceTranscript;
  final Value<String> occurredAt;
  final Value<String> createdAt;
  final Value<String?> topicId;
  final Value<String> sortState;
  final Value<String?> decision;
  final Value<double?> aiConfidence;
  final Value<String?> suggestedTopicId;
  final Value<String?> suggestionReason;
  final Value<String?> reviewEnteredAt;
  final Value<String?> reviewResolvedAt;
  final Value<String?> wechatMsgId;
  final Value<bool> attachmentSaved;
  final Value<int> rowid;
  const MessagesCompanion({
    this.messageId = const Value.absent(),
    this.seqNo = const Value.absent(),
    this.source = const Value.absent(),
    this.type = const Value.absent(),
    this.body = const Value.absent(),
    this.voiceTranscript = const Value.absent(),
    this.occurredAt = const Value.absent(),
    this.createdAt = const Value.absent(),
    this.topicId = const Value.absent(),
    this.sortState = const Value.absent(),
    this.decision = const Value.absent(),
    this.aiConfidence = const Value.absent(),
    this.suggestedTopicId = const Value.absent(),
    this.suggestionReason = const Value.absent(),
    this.reviewEnteredAt = const Value.absent(),
    this.reviewResolvedAt = const Value.absent(),
    this.wechatMsgId = const Value.absent(),
    this.attachmentSaved = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  MessagesCompanion.insert({
    required String messageId,
    required int seqNo,
    required String source,
    required String type,
    this.body = const Value.absent(),
    this.voiceTranscript = const Value.absent(),
    required String occurredAt,
    required String createdAt,
    this.topicId = const Value.absent(),
    this.sortState = const Value.absent(),
    this.decision = const Value.absent(),
    this.aiConfidence = const Value.absent(),
    this.suggestedTopicId = const Value.absent(),
    this.suggestionReason = const Value.absent(),
    this.reviewEnteredAt = const Value.absent(),
    this.reviewResolvedAt = const Value.absent(),
    this.wechatMsgId = const Value.absent(),
    this.attachmentSaved = const Value.absent(),
    this.rowid = const Value.absent(),
  }) : messageId = Value(messageId),
       seqNo = Value(seqNo),
       source = Value(source),
       type = Value(type),
       occurredAt = Value(occurredAt),
       createdAt = Value(createdAt);
  static Insertable<MessageRow> custom({
    Expression<String>? messageId,
    Expression<int>? seqNo,
    Expression<String>? source,
    Expression<String>? type,
    Expression<String>? body,
    Expression<String>? voiceTranscript,
    Expression<String>? occurredAt,
    Expression<String>? createdAt,
    Expression<String>? topicId,
    Expression<String>? sortState,
    Expression<String>? decision,
    Expression<double>? aiConfidence,
    Expression<String>? suggestedTopicId,
    Expression<String>? suggestionReason,
    Expression<String>? reviewEnteredAt,
    Expression<String>? reviewResolvedAt,
    Expression<String>? wechatMsgId,
    Expression<bool>? attachmentSaved,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (messageId != null) 'message_id': messageId,
      if (seqNo != null) 'seq_no': seqNo,
      if (source != null) 'source': source,
      if (type != null) 'type': type,
      if (body != null) 'body': body,
      if (voiceTranscript != null) 'voice_transcript': voiceTranscript,
      if (occurredAt != null) 'occurred_at': occurredAt,
      if (createdAt != null) 'created_at': createdAt,
      if (topicId != null) 'topic_id': topicId,
      if (sortState != null) 'sort_state': sortState,
      if (decision != null) 'decision': decision,
      if (aiConfidence != null) 'ai_confidence': aiConfidence,
      if (suggestedTopicId != null) 'suggested_topic_id': suggestedTopicId,
      if (suggestionReason != null) 'suggestion_reason': suggestionReason,
      if (reviewEnteredAt != null) 'review_entered_at': reviewEnteredAt,
      if (reviewResolvedAt != null) 'review_resolved_at': reviewResolvedAt,
      if (wechatMsgId != null) 'wechat_msg_id': wechatMsgId,
      if (attachmentSaved != null) 'attachment_saved': attachmentSaved,
      if (rowid != null) 'rowid': rowid,
    });
  }

  MessagesCompanion copyWith({
    Value<String>? messageId,
    Value<int>? seqNo,
    Value<String>? source,
    Value<String>? type,
    Value<String?>? body,
    Value<String?>? voiceTranscript,
    Value<String>? occurredAt,
    Value<String>? createdAt,
    Value<String?>? topicId,
    Value<String>? sortState,
    Value<String?>? decision,
    Value<double?>? aiConfidence,
    Value<String?>? suggestedTopicId,
    Value<String?>? suggestionReason,
    Value<String?>? reviewEnteredAt,
    Value<String?>? reviewResolvedAt,
    Value<String?>? wechatMsgId,
    Value<bool>? attachmentSaved,
    Value<int>? rowid,
  }) {
    return MessagesCompanion(
      messageId: messageId ?? this.messageId,
      seqNo: seqNo ?? this.seqNo,
      source: source ?? this.source,
      type: type ?? this.type,
      body: body ?? this.body,
      voiceTranscript: voiceTranscript ?? this.voiceTranscript,
      occurredAt: occurredAt ?? this.occurredAt,
      createdAt: createdAt ?? this.createdAt,
      topicId: topicId ?? this.topicId,
      sortState: sortState ?? this.sortState,
      decision: decision ?? this.decision,
      aiConfidence: aiConfidence ?? this.aiConfidence,
      suggestedTopicId: suggestedTopicId ?? this.suggestedTopicId,
      suggestionReason: suggestionReason ?? this.suggestionReason,
      reviewEnteredAt: reviewEnteredAt ?? this.reviewEnteredAt,
      reviewResolvedAt: reviewResolvedAt ?? this.reviewResolvedAt,
      wechatMsgId: wechatMsgId ?? this.wechatMsgId,
      attachmentSaved: attachmentSaved ?? this.attachmentSaved,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (messageId.present) {
      map['message_id'] = Variable<String>(messageId.value);
    }
    if (seqNo.present) {
      map['seq_no'] = Variable<int>(seqNo.value);
    }
    if (source.present) {
      map['source'] = Variable<String>(source.value);
    }
    if (type.present) {
      map['type'] = Variable<String>(type.value);
    }
    if (body.present) {
      map['body'] = Variable<String>(body.value);
    }
    if (voiceTranscript.present) {
      map['voice_transcript'] = Variable<String>(voiceTranscript.value);
    }
    if (occurredAt.present) {
      map['occurred_at'] = Variable<String>(occurredAt.value);
    }
    if (createdAt.present) {
      map['created_at'] = Variable<String>(createdAt.value);
    }
    if (topicId.present) {
      map['topic_id'] = Variable<String>(topicId.value);
    }
    if (sortState.present) {
      map['sort_state'] = Variable<String>(sortState.value);
    }
    if (decision.present) {
      map['decision'] = Variable<String>(decision.value);
    }
    if (aiConfidence.present) {
      map['ai_confidence'] = Variable<double>(aiConfidence.value);
    }
    if (suggestedTopicId.present) {
      map['suggested_topic_id'] = Variable<String>(suggestedTopicId.value);
    }
    if (suggestionReason.present) {
      map['suggestion_reason'] = Variable<String>(suggestionReason.value);
    }
    if (reviewEnteredAt.present) {
      map['review_entered_at'] = Variable<String>(reviewEnteredAt.value);
    }
    if (reviewResolvedAt.present) {
      map['review_resolved_at'] = Variable<String>(reviewResolvedAt.value);
    }
    if (wechatMsgId.present) {
      map['wechat_msg_id'] = Variable<String>(wechatMsgId.value);
    }
    if (attachmentSaved.present) {
      map['attachment_saved'] = Variable<bool>(attachmentSaved.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('MessagesCompanion(')
          ..write('messageId: $messageId, ')
          ..write('seqNo: $seqNo, ')
          ..write('source: $source, ')
          ..write('type: $type, ')
          ..write('body: $body, ')
          ..write('voiceTranscript: $voiceTranscript, ')
          ..write('occurredAt: $occurredAt, ')
          ..write('createdAt: $createdAt, ')
          ..write('topicId: $topicId, ')
          ..write('sortState: $sortState, ')
          ..write('decision: $decision, ')
          ..write('aiConfidence: $aiConfidence, ')
          ..write('suggestedTopicId: $suggestedTopicId, ')
          ..write('suggestionReason: $suggestionReason, ')
          ..write('reviewEnteredAt: $reviewEnteredAt, ')
          ..write('reviewResolvedAt: $reviewResolvedAt, ')
          ..write('wechatMsgId: $wechatMsgId, ')
          ..write('attachmentSaved: $attachmentSaved, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

class $AttachmentsTable extends Attachments
    with TableInfo<$AttachmentsTable, AttachmentRow> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $AttachmentsTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _attachmentIdMeta = const VerificationMeta(
    'attachmentId',
  );
  @override
  late final GeneratedColumn<String> attachmentId = GeneratedColumn<String>(
    'attachment_id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _messageIdMeta = const VerificationMeta(
    'messageId',
  );
  @override
  late final GeneratedColumn<String> messageId = GeneratedColumn<String>(
    'message_id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
    defaultConstraints: GeneratedColumn.constraintIsAlways(
      'REFERENCES messages (message_id) ON DELETE CASCADE',
    ),
  );
  static const VerificationMeta _fileNameMeta = const VerificationMeta(
    'fileName',
  );
  @override
  late final GeneratedColumn<String> fileName = GeneratedColumn<String>(
    'file_name',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _mimeTypeMeta = const VerificationMeta(
    'mimeType',
  );
  @override
  late final GeneratedColumn<String> mimeType = GeneratedColumn<String>(
    'mime_type',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _fileSizeMeta = const VerificationMeta(
    'fileSize',
  );
  @override
  late final GeneratedColumn<int> fileSize = GeneratedColumn<int>(
    'file_size',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _localPathMeta = const VerificationMeta(
    'localPath',
  );
  @override
  late final GeneratedColumn<String> localPath = GeneratedColumn<String>(
    'local_path',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _checksumMeta = const VerificationMeta(
    'checksum',
  );
  @override
  late final GeneratedColumn<String> checksum = GeneratedColumn<String>(
    'checksum',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _attachmentTypeMeta = const VerificationMeta(
    'attachmentType',
  );
  @override
  late final GeneratedColumn<String> attachmentType = GeneratedColumn<String>(
    'attachment_type',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _cloudExpiresAtMeta = const VerificationMeta(
    'cloudExpiresAt',
  );
  @override
  late final GeneratedColumn<String> cloudExpiresAt = GeneratedColumn<String>(
    'cloud_expires_at',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _purgeStateMeta = const VerificationMeta(
    'purgeState',
  );
  @override
  late final GeneratedColumn<String> purgeState = GeneratedColumn<String>(
    'purge_state',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
    defaultValue: const Constant('active'),
  );
  static const VerificationMeta _createdAtMeta = const VerificationMeta(
    'createdAt',
  );
  @override
  late final GeneratedColumn<String> createdAt = GeneratedColumn<String>(
    'created_at',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  @override
  List<GeneratedColumn> get $columns => [
    attachmentId,
    messageId,
    fileName,
    mimeType,
    fileSize,
    localPath,
    checksum,
    attachmentType,
    cloudExpiresAt,
    purgeState,
    createdAt,
  ];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'attachments';
  @override
  VerificationContext validateIntegrity(
    Insertable<AttachmentRow> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('attachment_id')) {
      context.handle(
        _attachmentIdMeta,
        attachmentId.isAcceptableOrUnknown(
          data['attachment_id']!,
          _attachmentIdMeta,
        ),
      );
    } else if (isInserting) {
      context.missing(_attachmentIdMeta);
    }
    if (data.containsKey('message_id')) {
      context.handle(
        _messageIdMeta,
        messageId.isAcceptableOrUnknown(data['message_id']!, _messageIdMeta),
      );
    } else if (isInserting) {
      context.missing(_messageIdMeta);
    }
    if (data.containsKey('file_name')) {
      context.handle(
        _fileNameMeta,
        fileName.isAcceptableOrUnknown(data['file_name']!, _fileNameMeta),
      );
    } else if (isInserting) {
      context.missing(_fileNameMeta);
    }
    if (data.containsKey('mime_type')) {
      context.handle(
        _mimeTypeMeta,
        mimeType.isAcceptableOrUnknown(data['mime_type']!, _mimeTypeMeta),
      );
    } else if (isInserting) {
      context.missing(_mimeTypeMeta);
    }
    if (data.containsKey('file_size')) {
      context.handle(
        _fileSizeMeta,
        fileSize.isAcceptableOrUnknown(data['file_size']!, _fileSizeMeta),
      );
    } else if (isInserting) {
      context.missing(_fileSizeMeta);
    }
    if (data.containsKey('local_path')) {
      context.handle(
        _localPathMeta,
        localPath.isAcceptableOrUnknown(data['local_path']!, _localPathMeta),
      );
    } else if (isInserting) {
      context.missing(_localPathMeta);
    }
    if (data.containsKey('checksum')) {
      context.handle(
        _checksumMeta,
        checksum.isAcceptableOrUnknown(data['checksum']!, _checksumMeta),
      );
    } else if (isInserting) {
      context.missing(_checksumMeta);
    }
    if (data.containsKey('attachment_type')) {
      context.handle(
        _attachmentTypeMeta,
        attachmentType.isAcceptableOrUnknown(
          data['attachment_type']!,
          _attachmentTypeMeta,
        ),
      );
    } else if (isInserting) {
      context.missing(_attachmentTypeMeta);
    }
    if (data.containsKey('cloud_expires_at')) {
      context.handle(
        _cloudExpiresAtMeta,
        cloudExpiresAt.isAcceptableOrUnknown(
          data['cloud_expires_at']!,
          _cloudExpiresAtMeta,
        ),
      );
    }
    if (data.containsKey('purge_state')) {
      context.handle(
        _purgeStateMeta,
        purgeState.isAcceptableOrUnknown(data['purge_state']!, _purgeStateMeta),
      );
    }
    if (data.containsKey('created_at')) {
      context.handle(
        _createdAtMeta,
        createdAt.isAcceptableOrUnknown(data['created_at']!, _createdAtMeta),
      );
    } else if (isInserting) {
      context.missing(_createdAtMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {attachmentId};
  @override
  AttachmentRow map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return AttachmentRow(
      attachmentId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}attachment_id'],
      )!,
      messageId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}message_id'],
      )!,
      fileName: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}file_name'],
      )!,
      mimeType: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}mime_type'],
      )!,
      fileSize: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}file_size'],
      )!,
      localPath: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}local_path'],
      )!,
      checksum: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}checksum'],
      )!,
      attachmentType: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}attachment_type'],
      )!,
      cloudExpiresAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}cloud_expires_at'],
      ),
      purgeState: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}purge_state'],
      )!,
      createdAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}created_at'],
      )!,
    );
  }

  @override
  $AttachmentsTable createAlias(String alias) {
    return $AttachmentsTable(attachedDatabase, alias);
  }
}

class AttachmentRow extends DataClass implements Insertable<AttachmentRow> {
  final String attachmentId;
  final String messageId;
  final String fileName;
  final String mimeType;
  final int fileSize;

  /// 空字符串表示这是微信附件，还没下载到本机（M5 下载后填充）。
  final String localPath;
  final String checksum;
  final String attachmentType;

  /// 云端保留截止时间（UTC ISO8601）。
  ///
  /// 本机新增附件不上云，这里为空；微信来源附件由同步接口下发。
  /// 空值表示“没有云端过期概念”，不能当成已经过期。
  final String? cloudExpiresAt;

  /// 云端清理状态：active / soft_deleted / purged。
  ///
  /// 本机附件恒为 active；微信附件由服务端同步更新。
  /// 已下载到本机的文件即使云端 purged 也仍然可读，界面按 localPath 判断。
  final String purgeState;
  final String createdAt;
  const AttachmentRow({
    required this.attachmentId,
    required this.messageId,
    required this.fileName,
    required this.mimeType,
    required this.fileSize,
    required this.localPath,
    required this.checksum,
    required this.attachmentType,
    this.cloudExpiresAt,
    required this.purgeState,
    required this.createdAt,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['attachment_id'] = Variable<String>(attachmentId);
    map['message_id'] = Variable<String>(messageId);
    map['file_name'] = Variable<String>(fileName);
    map['mime_type'] = Variable<String>(mimeType);
    map['file_size'] = Variable<int>(fileSize);
    map['local_path'] = Variable<String>(localPath);
    map['checksum'] = Variable<String>(checksum);
    map['attachment_type'] = Variable<String>(attachmentType);
    if (!nullToAbsent || cloudExpiresAt != null) {
      map['cloud_expires_at'] = Variable<String>(cloudExpiresAt);
    }
    map['purge_state'] = Variable<String>(purgeState);
    map['created_at'] = Variable<String>(createdAt);
    return map;
  }

  AttachmentsCompanion toCompanion(bool nullToAbsent) {
    return AttachmentsCompanion(
      attachmentId: Value(attachmentId),
      messageId: Value(messageId),
      fileName: Value(fileName),
      mimeType: Value(mimeType),
      fileSize: Value(fileSize),
      localPath: Value(localPath),
      checksum: Value(checksum),
      attachmentType: Value(attachmentType),
      cloudExpiresAt: cloudExpiresAt == null && nullToAbsent
          ? const Value.absent()
          : Value(cloudExpiresAt),
      purgeState: Value(purgeState),
      createdAt: Value(createdAt),
    );
  }

  factory AttachmentRow.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return AttachmentRow(
      attachmentId: serializer.fromJson<String>(json['attachmentId']),
      messageId: serializer.fromJson<String>(json['messageId']),
      fileName: serializer.fromJson<String>(json['fileName']),
      mimeType: serializer.fromJson<String>(json['mimeType']),
      fileSize: serializer.fromJson<int>(json['fileSize']),
      localPath: serializer.fromJson<String>(json['localPath']),
      checksum: serializer.fromJson<String>(json['checksum']),
      attachmentType: serializer.fromJson<String>(json['attachmentType']),
      cloudExpiresAt: serializer.fromJson<String?>(json['cloudExpiresAt']),
      purgeState: serializer.fromJson<String>(json['purgeState']),
      createdAt: serializer.fromJson<String>(json['createdAt']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'attachmentId': serializer.toJson<String>(attachmentId),
      'messageId': serializer.toJson<String>(messageId),
      'fileName': serializer.toJson<String>(fileName),
      'mimeType': serializer.toJson<String>(mimeType),
      'fileSize': serializer.toJson<int>(fileSize),
      'localPath': serializer.toJson<String>(localPath),
      'checksum': serializer.toJson<String>(checksum),
      'attachmentType': serializer.toJson<String>(attachmentType),
      'cloudExpiresAt': serializer.toJson<String?>(cloudExpiresAt),
      'purgeState': serializer.toJson<String>(purgeState),
      'createdAt': serializer.toJson<String>(createdAt),
    };
  }

  AttachmentRow copyWith({
    String? attachmentId,
    String? messageId,
    String? fileName,
    String? mimeType,
    int? fileSize,
    String? localPath,
    String? checksum,
    String? attachmentType,
    Value<String?> cloudExpiresAt = const Value.absent(),
    String? purgeState,
    String? createdAt,
  }) => AttachmentRow(
    attachmentId: attachmentId ?? this.attachmentId,
    messageId: messageId ?? this.messageId,
    fileName: fileName ?? this.fileName,
    mimeType: mimeType ?? this.mimeType,
    fileSize: fileSize ?? this.fileSize,
    localPath: localPath ?? this.localPath,
    checksum: checksum ?? this.checksum,
    attachmentType: attachmentType ?? this.attachmentType,
    cloudExpiresAt: cloudExpiresAt.present
        ? cloudExpiresAt.value
        : this.cloudExpiresAt,
    purgeState: purgeState ?? this.purgeState,
    createdAt: createdAt ?? this.createdAt,
  );
  AttachmentRow copyWithCompanion(AttachmentsCompanion data) {
    return AttachmentRow(
      attachmentId: data.attachmentId.present
          ? data.attachmentId.value
          : this.attachmentId,
      messageId: data.messageId.present ? data.messageId.value : this.messageId,
      fileName: data.fileName.present ? data.fileName.value : this.fileName,
      mimeType: data.mimeType.present ? data.mimeType.value : this.mimeType,
      fileSize: data.fileSize.present ? data.fileSize.value : this.fileSize,
      localPath: data.localPath.present ? data.localPath.value : this.localPath,
      checksum: data.checksum.present ? data.checksum.value : this.checksum,
      attachmentType: data.attachmentType.present
          ? data.attachmentType.value
          : this.attachmentType,
      cloudExpiresAt: data.cloudExpiresAt.present
          ? data.cloudExpiresAt.value
          : this.cloudExpiresAt,
      purgeState: data.purgeState.present
          ? data.purgeState.value
          : this.purgeState,
      createdAt: data.createdAt.present ? data.createdAt.value : this.createdAt,
    );
  }

  @override
  String toString() {
    return (StringBuffer('AttachmentRow(')
          ..write('attachmentId: $attachmentId, ')
          ..write('messageId: $messageId, ')
          ..write('fileName: $fileName, ')
          ..write('mimeType: $mimeType, ')
          ..write('fileSize: $fileSize, ')
          ..write('localPath: $localPath, ')
          ..write('checksum: $checksum, ')
          ..write('attachmentType: $attachmentType, ')
          ..write('cloudExpiresAt: $cloudExpiresAt, ')
          ..write('purgeState: $purgeState, ')
          ..write('createdAt: $createdAt')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(
    attachmentId,
    messageId,
    fileName,
    mimeType,
    fileSize,
    localPath,
    checksum,
    attachmentType,
    cloudExpiresAt,
    purgeState,
    createdAt,
  );
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is AttachmentRow &&
          other.attachmentId == this.attachmentId &&
          other.messageId == this.messageId &&
          other.fileName == this.fileName &&
          other.mimeType == this.mimeType &&
          other.fileSize == this.fileSize &&
          other.localPath == this.localPath &&
          other.checksum == this.checksum &&
          other.attachmentType == this.attachmentType &&
          other.cloudExpiresAt == this.cloudExpiresAt &&
          other.purgeState == this.purgeState &&
          other.createdAt == this.createdAt);
}

class AttachmentsCompanion extends UpdateCompanion<AttachmentRow> {
  final Value<String> attachmentId;
  final Value<String> messageId;
  final Value<String> fileName;
  final Value<String> mimeType;
  final Value<int> fileSize;
  final Value<String> localPath;
  final Value<String> checksum;
  final Value<String> attachmentType;
  final Value<String?> cloudExpiresAt;
  final Value<String> purgeState;
  final Value<String> createdAt;
  final Value<int> rowid;
  const AttachmentsCompanion({
    this.attachmentId = const Value.absent(),
    this.messageId = const Value.absent(),
    this.fileName = const Value.absent(),
    this.mimeType = const Value.absent(),
    this.fileSize = const Value.absent(),
    this.localPath = const Value.absent(),
    this.checksum = const Value.absent(),
    this.attachmentType = const Value.absent(),
    this.cloudExpiresAt = const Value.absent(),
    this.purgeState = const Value.absent(),
    this.createdAt = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  AttachmentsCompanion.insert({
    required String attachmentId,
    required String messageId,
    required String fileName,
    required String mimeType,
    required int fileSize,
    required String localPath,
    required String checksum,
    required String attachmentType,
    this.cloudExpiresAt = const Value.absent(),
    this.purgeState = const Value.absent(),
    required String createdAt,
    this.rowid = const Value.absent(),
  }) : attachmentId = Value(attachmentId),
       messageId = Value(messageId),
       fileName = Value(fileName),
       mimeType = Value(mimeType),
       fileSize = Value(fileSize),
       localPath = Value(localPath),
       checksum = Value(checksum),
       attachmentType = Value(attachmentType),
       createdAt = Value(createdAt);
  static Insertable<AttachmentRow> custom({
    Expression<String>? attachmentId,
    Expression<String>? messageId,
    Expression<String>? fileName,
    Expression<String>? mimeType,
    Expression<int>? fileSize,
    Expression<String>? localPath,
    Expression<String>? checksum,
    Expression<String>? attachmentType,
    Expression<String>? cloudExpiresAt,
    Expression<String>? purgeState,
    Expression<String>? createdAt,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (attachmentId != null) 'attachment_id': attachmentId,
      if (messageId != null) 'message_id': messageId,
      if (fileName != null) 'file_name': fileName,
      if (mimeType != null) 'mime_type': mimeType,
      if (fileSize != null) 'file_size': fileSize,
      if (localPath != null) 'local_path': localPath,
      if (checksum != null) 'checksum': checksum,
      if (attachmentType != null) 'attachment_type': attachmentType,
      if (cloudExpiresAt != null) 'cloud_expires_at': cloudExpiresAt,
      if (purgeState != null) 'purge_state': purgeState,
      if (createdAt != null) 'created_at': createdAt,
      if (rowid != null) 'rowid': rowid,
    });
  }

  AttachmentsCompanion copyWith({
    Value<String>? attachmentId,
    Value<String>? messageId,
    Value<String>? fileName,
    Value<String>? mimeType,
    Value<int>? fileSize,
    Value<String>? localPath,
    Value<String>? checksum,
    Value<String>? attachmentType,
    Value<String?>? cloudExpiresAt,
    Value<String>? purgeState,
    Value<String>? createdAt,
    Value<int>? rowid,
  }) {
    return AttachmentsCompanion(
      attachmentId: attachmentId ?? this.attachmentId,
      messageId: messageId ?? this.messageId,
      fileName: fileName ?? this.fileName,
      mimeType: mimeType ?? this.mimeType,
      fileSize: fileSize ?? this.fileSize,
      localPath: localPath ?? this.localPath,
      checksum: checksum ?? this.checksum,
      attachmentType: attachmentType ?? this.attachmentType,
      cloudExpiresAt: cloudExpiresAt ?? this.cloudExpiresAt,
      purgeState: purgeState ?? this.purgeState,
      createdAt: createdAt ?? this.createdAt,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (attachmentId.present) {
      map['attachment_id'] = Variable<String>(attachmentId.value);
    }
    if (messageId.present) {
      map['message_id'] = Variable<String>(messageId.value);
    }
    if (fileName.present) {
      map['file_name'] = Variable<String>(fileName.value);
    }
    if (mimeType.present) {
      map['mime_type'] = Variable<String>(mimeType.value);
    }
    if (fileSize.present) {
      map['file_size'] = Variable<int>(fileSize.value);
    }
    if (localPath.present) {
      map['local_path'] = Variable<String>(localPath.value);
    }
    if (checksum.present) {
      map['checksum'] = Variable<String>(checksum.value);
    }
    if (attachmentType.present) {
      map['attachment_type'] = Variable<String>(attachmentType.value);
    }
    if (cloudExpiresAt.present) {
      map['cloud_expires_at'] = Variable<String>(cloudExpiresAt.value);
    }
    if (purgeState.present) {
      map['purge_state'] = Variable<String>(purgeState.value);
    }
    if (createdAt.present) {
      map['created_at'] = Variable<String>(createdAt.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('AttachmentsCompanion(')
          ..write('attachmentId: $attachmentId, ')
          ..write('messageId: $messageId, ')
          ..write('fileName: $fileName, ')
          ..write('mimeType: $mimeType, ')
          ..write('fileSize: $fileSize, ')
          ..write('localPath: $localPath, ')
          ..write('checksum: $checksum, ')
          ..write('attachmentType: $attachmentType, ')
          ..write('cloudExpiresAt: $cloudExpiresAt, ')
          ..write('purgeState: $purgeState, ')
          ..write('createdAt: $createdAt, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

class $TopicsTable extends Topics with TableInfo<$TopicsTable, TopicRow> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $TopicsTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _topicIdMeta = const VerificationMeta(
    'topicId',
  );
  @override
  late final GeneratedColumn<String> topicId = GeneratedColumn<String>(
    'topic_id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _nameMeta = const VerificationMeta('name');
  @override
  late final GeneratedColumn<String> name = GeneratedColumn<String>(
    'name',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _originMeta = const VerificationMeta('origin');
  @override
  late final GeneratedColumn<String> origin = GeneratedColumn<String>(
    'origin',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
    defaultValue: const Constant('manual'),
  );
  static const VerificationMeta _createdAtMeta = const VerificationMeta(
    'createdAt',
  );
  @override
  late final GeneratedColumn<String> createdAt = GeneratedColumn<String>(
    'created_at',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  @override
  List<GeneratedColumn> get $columns => [topicId, name, origin, createdAt];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'topics';
  @override
  VerificationContext validateIntegrity(
    Insertable<TopicRow> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('topic_id')) {
      context.handle(
        _topicIdMeta,
        topicId.isAcceptableOrUnknown(data['topic_id']!, _topicIdMeta),
      );
    } else if (isInserting) {
      context.missing(_topicIdMeta);
    }
    if (data.containsKey('name')) {
      context.handle(
        _nameMeta,
        name.isAcceptableOrUnknown(data['name']!, _nameMeta),
      );
    } else if (isInserting) {
      context.missing(_nameMeta);
    }
    if (data.containsKey('origin')) {
      context.handle(
        _originMeta,
        origin.isAcceptableOrUnknown(data['origin']!, _originMeta),
      );
    }
    if (data.containsKey('created_at')) {
      context.handle(
        _createdAtMeta,
        createdAt.isAcceptableOrUnknown(data['created_at']!, _createdAtMeta),
      );
    } else if (isInserting) {
      context.missing(_createdAtMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {topicId};
  @override
  TopicRow map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return TopicRow(
      topicId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}topic_id'],
      )!,
      name: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}name'],
      )!,
      origin: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}origin'],
      )!,
      createdAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}created_at'],
      )!,
    );
  }

  @override
  $TopicsTable createAlias(String alias) {
    return $TopicsTable(attachedDatabase, alias);
  }
}

class TopicRow extends DataClass implements Insertable<TopicRow> {
  final String topicId;
  final String name;
  final String origin;
  final String createdAt;
  const TopicRow({
    required this.topicId,
    required this.name,
    required this.origin,
    required this.createdAt,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['topic_id'] = Variable<String>(topicId);
    map['name'] = Variable<String>(name);
    map['origin'] = Variable<String>(origin);
    map['created_at'] = Variable<String>(createdAt);
    return map;
  }

  TopicsCompanion toCompanion(bool nullToAbsent) {
    return TopicsCompanion(
      topicId: Value(topicId),
      name: Value(name),
      origin: Value(origin),
      createdAt: Value(createdAt),
    );
  }

  factory TopicRow.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return TopicRow(
      topicId: serializer.fromJson<String>(json['topicId']),
      name: serializer.fromJson<String>(json['name']),
      origin: serializer.fromJson<String>(json['origin']),
      createdAt: serializer.fromJson<String>(json['createdAt']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'topicId': serializer.toJson<String>(topicId),
      'name': serializer.toJson<String>(name),
      'origin': serializer.toJson<String>(origin),
      'createdAt': serializer.toJson<String>(createdAt),
    };
  }

  TopicRow copyWith({
    String? topicId,
    String? name,
    String? origin,
    String? createdAt,
  }) => TopicRow(
    topicId: topicId ?? this.topicId,
    name: name ?? this.name,
    origin: origin ?? this.origin,
    createdAt: createdAt ?? this.createdAt,
  );
  TopicRow copyWithCompanion(TopicsCompanion data) {
    return TopicRow(
      topicId: data.topicId.present ? data.topicId.value : this.topicId,
      name: data.name.present ? data.name.value : this.name,
      origin: data.origin.present ? data.origin.value : this.origin,
      createdAt: data.createdAt.present ? data.createdAt.value : this.createdAt,
    );
  }

  @override
  String toString() {
    return (StringBuffer('TopicRow(')
          ..write('topicId: $topicId, ')
          ..write('name: $name, ')
          ..write('origin: $origin, ')
          ..write('createdAt: $createdAt')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(topicId, name, origin, createdAt);
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is TopicRow &&
          other.topicId == this.topicId &&
          other.name == this.name &&
          other.origin == this.origin &&
          other.createdAt == this.createdAt);
}

class TopicsCompanion extends UpdateCompanion<TopicRow> {
  final Value<String> topicId;
  final Value<String> name;
  final Value<String> origin;
  final Value<String> createdAt;
  final Value<int> rowid;
  const TopicsCompanion({
    this.topicId = const Value.absent(),
    this.name = const Value.absent(),
    this.origin = const Value.absent(),
    this.createdAt = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  TopicsCompanion.insert({
    required String topicId,
    required String name,
    this.origin = const Value.absent(),
    required String createdAt,
    this.rowid = const Value.absent(),
  }) : topicId = Value(topicId),
       name = Value(name),
       createdAt = Value(createdAt);
  static Insertable<TopicRow> custom({
    Expression<String>? topicId,
    Expression<String>? name,
    Expression<String>? origin,
    Expression<String>? createdAt,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (topicId != null) 'topic_id': topicId,
      if (name != null) 'name': name,
      if (origin != null) 'origin': origin,
      if (createdAt != null) 'created_at': createdAt,
      if (rowid != null) 'rowid': rowid,
    });
  }

  TopicsCompanion copyWith({
    Value<String>? topicId,
    Value<String>? name,
    Value<String>? origin,
    Value<String>? createdAt,
    Value<int>? rowid,
  }) {
    return TopicsCompanion(
      topicId: topicId ?? this.topicId,
      name: name ?? this.name,
      origin: origin ?? this.origin,
      createdAt: createdAt ?? this.createdAt,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (topicId.present) {
      map['topic_id'] = Variable<String>(topicId.value);
    }
    if (name.present) {
      map['name'] = Variable<String>(name.value);
    }
    if (origin.present) {
      map['origin'] = Variable<String>(origin.value);
    }
    if (createdAt.present) {
      map['created_at'] = Variable<String>(createdAt.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('TopicsCompanion(')
          ..write('topicId: $topicId, ')
          ..write('name: $name, ')
          ..write('origin: $origin, ')
          ..write('createdAt: $createdAt, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

class $LibraryMetaTable extends LibraryMeta
    with TableInfo<$LibraryMetaTable, LibraryMetaRow> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $LibraryMetaTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _keyMeta = const VerificationMeta('key');
  @override
  late final GeneratedColumn<String> key = GeneratedColumn<String>(
    'key',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _valueMeta = const VerificationMeta('value');
  @override
  late final GeneratedColumn<String> value = GeneratedColumn<String>(
    'value',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  @override
  List<GeneratedColumn> get $columns => [key, value];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'library_meta';
  @override
  VerificationContext validateIntegrity(
    Insertable<LibraryMetaRow> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('key')) {
      context.handle(
        _keyMeta,
        key.isAcceptableOrUnknown(data['key']!, _keyMeta),
      );
    } else if (isInserting) {
      context.missing(_keyMeta);
    }
    if (data.containsKey('value')) {
      context.handle(
        _valueMeta,
        value.isAcceptableOrUnknown(data['value']!, _valueMeta),
      );
    } else if (isInserting) {
      context.missing(_valueMeta);
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {key};
  @override
  LibraryMetaRow map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return LibraryMetaRow(
      key: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}key'],
      )!,
      value: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}value'],
      )!,
    );
  }

  @override
  $LibraryMetaTable createAlias(String alias) {
    return $LibraryMetaTable(attachedDatabase, alias);
  }
}

class LibraryMetaRow extends DataClass implements Insertable<LibraryMetaRow> {
  final String key;
  final String value;
  const LibraryMetaRow({required this.key, required this.value});
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['key'] = Variable<String>(key);
    map['value'] = Variable<String>(value);
    return map;
  }

  LibraryMetaCompanion toCompanion(bool nullToAbsent) {
    return LibraryMetaCompanion(key: Value(key), value: Value(value));
  }

  factory LibraryMetaRow.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return LibraryMetaRow(
      key: serializer.fromJson<String>(json['key']),
      value: serializer.fromJson<String>(json['value']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'key': serializer.toJson<String>(key),
      'value': serializer.toJson<String>(value),
    };
  }

  LibraryMetaRow copyWith({String? key, String? value}) =>
      LibraryMetaRow(key: key ?? this.key, value: value ?? this.value);
  LibraryMetaRow copyWithCompanion(LibraryMetaCompanion data) {
    return LibraryMetaRow(
      key: data.key.present ? data.key.value : this.key,
      value: data.value.present ? data.value.value : this.value,
    );
  }

  @override
  String toString() {
    return (StringBuffer('LibraryMetaRow(')
          ..write('key: $key, ')
          ..write('value: $value')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(key, value);
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is LibraryMetaRow &&
          other.key == this.key &&
          other.value == this.value);
}

class LibraryMetaCompanion extends UpdateCompanion<LibraryMetaRow> {
  final Value<String> key;
  final Value<String> value;
  final Value<int> rowid;
  const LibraryMetaCompanion({
    this.key = const Value.absent(),
    this.value = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  LibraryMetaCompanion.insert({
    required String key,
    required String value,
    this.rowid = const Value.absent(),
  }) : key = Value(key),
       value = Value(value);
  static Insertable<LibraryMetaRow> custom({
    Expression<String>? key,
    Expression<String>? value,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (key != null) 'key': key,
      if (value != null) 'value': value,
      if (rowid != null) 'rowid': rowid,
    });
  }

  LibraryMetaCompanion copyWith({
    Value<String>? key,
    Value<String>? value,
    Value<int>? rowid,
  }) {
    return LibraryMetaCompanion(
      key: key ?? this.key,
      value: value ?? this.value,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (key.present) {
      map['key'] = Variable<String>(key.value);
    }
    if (value.present) {
      map['value'] = Variable<String>(value.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('LibraryMetaCompanion(')
          ..write('key: $key, ')
          ..write('value: $value, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

class $BackupRecordsTable extends BackupRecords
    with TableInfo<$BackupRecordsTable, BackupRecordRow> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $BackupRecordsTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _backupIdMeta = const VerificationMeta(
    'backupId',
  );
  @override
  late final GeneratedColumn<String> backupId = GeneratedColumn<String>(
    'backup_id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _fileNameMeta = const VerificationMeta(
    'fileName',
  );
  @override
  late final GeneratedColumn<String> fileName = GeneratedColumn<String>(
    'file_name',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _filePathMeta = const VerificationMeta(
    'filePath',
  );
  @override
  late final GeneratedColumn<String> filePath = GeneratedColumn<String>(
    'file_path',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _createdAtMeta = const VerificationMeta(
    'createdAt',
  );
  @override
  late final GeneratedColumn<String> createdAt = GeneratedColumn<String>(
    'created_at',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _messageCountMeta = const VerificationMeta(
    'messageCount',
  );
  @override
  late final GeneratedColumn<int> messageCount = GeneratedColumn<int>(
    'message_count',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _attachmentCountMeta = const VerificationMeta(
    'attachmentCount',
  );
  @override
  late final GeneratedColumn<int> attachmentCount = GeneratedColumn<int>(
    'attachment_count',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _totalSizeBytesMeta = const VerificationMeta(
    'totalSizeBytes',
  );
  @override
  late final GeneratedColumn<int> totalSizeBytes = GeneratedColumn<int>(
    'total_size_bytes',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _manifestVersionMeta = const VerificationMeta(
    'manifestVersion',
  );
  @override
  late final GeneratedColumn<int> manifestVersion = GeneratedColumn<int>(
    'manifest_version',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _schemaVersionMeta = const VerificationMeta(
    'schemaVersion',
  );
  @override
  late final GeneratedColumn<int> schemaVersion = GeneratedColumn<int>(
    'schema_version',
    aliasedName,
    false,
    type: DriftSqlType.int,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _resultMeta = const VerificationMeta('result');
  @override
  late final GeneratedColumn<String> result = GeneratedColumn<String>(
    'result',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _failReasonMeta = const VerificationMeta(
    'failReason',
  );
  @override
  late final GeneratedColumn<String> failReason = GeneratedColumn<String>(
    'fail_reason',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  @override
  List<GeneratedColumn> get $columns => [
    backupId,
    fileName,
    filePath,
    createdAt,
    messageCount,
    attachmentCount,
    totalSizeBytes,
    manifestVersion,
    schemaVersion,
    result,
    failReason,
  ];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'backup_records';
  @override
  VerificationContext validateIntegrity(
    Insertable<BackupRecordRow> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('backup_id')) {
      context.handle(
        _backupIdMeta,
        backupId.isAcceptableOrUnknown(data['backup_id']!, _backupIdMeta),
      );
    } else if (isInserting) {
      context.missing(_backupIdMeta);
    }
    if (data.containsKey('file_name')) {
      context.handle(
        _fileNameMeta,
        fileName.isAcceptableOrUnknown(data['file_name']!, _fileNameMeta),
      );
    } else if (isInserting) {
      context.missing(_fileNameMeta);
    }
    if (data.containsKey('file_path')) {
      context.handle(
        _filePathMeta,
        filePath.isAcceptableOrUnknown(data['file_path']!, _filePathMeta),
      );
    }
    if (data.containsKey('created_at')) {
      context.handle(
        _createdAtMeta,
        createdAt.isAcceptableOrUnknown(data['created_at']!, _createdAtMeta),
      );
    } else if (isInserting) {
      context.missing(_createdAtMeta);
    }
    if (data.containsKey('message_count')) {
      context.handle(
        _messageCountMeta,
        messageCount.isAcceptableOrUnknown(
          data['message_count']!,
          _messageCountMeta,
        ),
      );
    } else if (isInserting) {
      context.missing(_messageCountMeta);
    }
    if (data.containsKey('attachment_count')) {
      context.handle(
        _attachmentCountMeta,
        attachmentCount.isAcceptableOrUnknown(
          data['attachment_count']!,
          _attachmentCountMeta,
        ),
      );
    } else if (isInserting) {
      context.missing(_attachmentCountMeta);
    }
    if (data.containsKey('total_size_bytes')) {
      context.handle(
        _totalSizeBytesMeta,
        totalSizeBytes.isAcceptableOrUnknown(
          data['total_size_bytes']!,
          _totalSizeBytesMeta,
        ),
      );
    } else if (isInserting) {
      context.missing(_totalSizeBytesMeta);
    }
    if (data.containsKey('manifest_version')) {
      context.handle(
        _manifestVersionMeta,
        manifestVersion.isAcceptableOrUnknown(
          data['manifest_version']!,
          _manifestVersionMeta,
        ),
      );
    } else if (isInserting) {
      context.missing(_manifestVersionMeta);
    }
    if (data.containsKey('schema_version')) {
      context.handle(
        _schemaVersionMeta,
        schemaVersion.isAcceptableOrUnknown(
          data['schema_version']!,
          _schemaVersionMeta,
        ),
      );
    } else if (isInserting) {
      context.missing(_schemaVersionMeta);
    }
    if (data.containsKey('result')) {
      context.handle(
        _resultMeta,
        result.isAcceptableOrUnknown(data['result']!, _resultMeta),
      );
    } else if (isInserting) {
      context.missing(_resultMeta);
    }
    if (data.containsKey('fail_reason')) {
      context.handle(
        _failReasonMeta,
        failReason.isAcceptableOrUnknown(data['fail_reason']!, _failReasonMeta),
      );
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {backupId};
  @override
  BackupRecordRow map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return BackupRecordRow(
      backupId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}backup_id'],
      )!,
      fileName: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}file_name'],
      )!,
      filePath: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}file_path'],
      ),
      createdAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}created_at'],
      )!,
      messageCount: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}message_count'],
      )!,
      attachmentCount: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}attachment_count'],
      )!,
      totalSizeBytes: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}total_size_bytes'],
      )!,
      manifestVersion: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}manifest_version'],
      )!,
      schemaVersion: attachedDatabase.typeMapping.read(
        DriftSqlType.int,
        data['${effectivePrefix}schema_version'],
      )!,
      result: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}result'],
      )!,
      failReason: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}fail_reason'],
      ),
    );
  }

  @override
  $BackupRecordsTable createAlias(String alias) {
    return $BackupRecordsTable(attachedDatabase, alias);
  }
}

class BackupRecordRow extends DataClass implements Insertable<BackupRecordRow> {
  final String backupId;
  final String fileName;
  final String? filePath;
  final String createdAt;
  final int messageCount;
  final int attachmentCount;
  final int totalSizeBytes;
  final int manifestVersion;
  final int schemaVersion;

  /// success / failed。
  final String result;
  final String? failReason;
  const BackupRecordRow({
    required this.backupId,
    required this.fileName,
    this.filePath,
    required this.createdAt,
    required this.messageCount,
    required this.attachmentCount,
    required this.totalSizeBytes,
    required this.manifestVersion,
    required this.schemaVersion,
    required this.result,
    this.failReason,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['backup_id'] = Variable<String>(backupId);
    map['file_name'] = Variable<String>(fileName);
    if (!nullToAbsent || filePath != null) {
      map['file_path'] = Variable<String>(filePath);
    }
    map['created_at'] = Variable<String>(createdAt);
    map['message_count'] = Variable<int>(messageCount);
    map['attachment_count'] = Variable<int>(attachmentCount);
    map['total_size_bytes'] = Variable<int>(totalSizeBytes);
    map['manifest_version'] = Variable<int>(manifestVersion);
    map['schema_version'] = Variable<int>(schemaVersion);
    map['result'] = Variable<String>(result);
    if (!nullToAbsent || failReason != null) {
      map['fail_reason'] = Variable<String>(failReason);
    }
    return map;
  }

  BackupRecordsCompanion toCompanion(bool nullToAbsent) {
    return BackupRecordsCompanion(
      backupId: Value(backupId),
      fileName: Value(fileName),
      filePath: filePath == null && nullToAbsent
          ? const Value.absent()
          : Value(filePath),
      createdAt: Value(createdAt),
      messageCount: Value(messageCount),
      attachmentCount: Value(attachmentCount),
      totalSizeBytes: Value(totalSizeBytes),
      manifestVersion: Value(manifestVersion),
      schemaVersion: Value(schemaVersion),
      result: Value(result),
      failReason: failReason == null && nullToAbsent
          ? const Value.absent()
          : Value(failReason),
    );
  }

  factory BackupRecordRow.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return BackupRecordRow(
      backupId: serializer.fromJson<String>(json['backupId']),
      fileName: serializer.fromJson<String>(json['fileName']),
      filePath: serializer.fromJson<String?>(json['filePath']),
      createdAt: serializer.fromJson<String>(json['createdAt']),
      messageCount: serializer.fromJson<int>(json['messageCount']),
      attachmentCount: serializer.fromJson<int>(json['attachmentCount']),
      totalSizeBytes: serializer.fromJson<int>(json['totalSizeBytes']),
      manifestVersion: serializer.fromJson<int>(json['manifestVersion']),
      schemaVersion: serializer.fromJson<int>(json['schemaVersion']),
      result: serializer.fromJson<String>(json['result']),
      failReason: serializer.fromJson<String?>(json['failReason']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'backupId': serializer.toJson<String>(backupId),
      'fileName': serializer.toJson<String>(fileName),
      'filePath': serializer.toJson<String?>(filePath),
      'createdAt': serializer.toJson<String>(createdAt),
      'messageCount': serializer.toJson<int>(messageCount),
      'attachmentCount': serializer.toJson<int>(attachmentCount),
      'totalSizeBytes': serializer.toJson<int>(totalSizeBytes),
      'manifestVersion': serializer.toJson<int>(manifestVersion),
      'schemaVersion': serializer.toJson<int>(schemaVersion),
      'result': serializer.toJson<String>(result),
      'failReason': serializer.toJson<String?>(failReason),
    };
  }

  BackupRecordRow copyWith({
    String? backupId,
    String? fileName,
    Value<String?> filePath = const Value.absent(),
    String? createdAt,
    int? messageCount,
    int? attachmentCount,
    int? totalSizeBytes,
    int? manifestVersion,
    int? schemaVersion,
    String? result,
    Value<String?> failReason = const Value.absent(),
  }) => BackupRecordRow(
    backupId: backupId ?? this.backupId,
    fileName: fileName ?? this.fileName,
    filePath: filePath.present ? filePath.value : this.filePath,
    createdAt: createdAt ?? this.createdAt,
    messageCount: messageCount ?? this.messageCount,
    attachmentCount: attachmentCount ?? this.attachmentCount,
    totalSizeBytes: totalSizeBytes ?? this.totalSizeBytes,
    manifestVersion: manifestVersion ?? this.manifestVersion,
    schemaVersion: schemaVersion ?? this.schemaVersion,
    result: result ?? this.result,
    failReason: failReason.present ? failReason.value : this.failReason,
  );
  BackupRecordRow copyWithCompanion(BackupRecordsCompanion data) {
    return BackupRecordRow(
      backupId: data.backupId.present ? data.backupId.value : this.backupId,
      fileName: data.fileName.present ? data.fileName.value : this.fileName,
      filePath: data.filePath.present ? data.filePath.value : this.filePath,
      createdAt: data.createdAt.present ? data.createdAt.value : this.createdAt,
      messageCount: data.messageCount.present
          ? data.messageCount.value
          : this.messageCount,
      attachmentCount: data.attachmentCount.present
          ? data.attachmentCount.value
          : this.attachmentCount,
      totalSizeBytes: data.totalSizeBytes.present
          ? data.totalSizeBytes.value
          : this.totalSizeBytes,
      manifestVersion: data.manifestVersion.present
          ? data.manifestVersion.value
          : this.manifestVersion,
      schemaVersion: data.schemaVersion.present
          ? data.schemaVersion.value
          : this.schemaVersion,
      result: data.result.present ? data.result.value : this.result,
      failReason: data.failReason.present
          ? data.failReason.value
          : this.failReason,
    );
  }

  @override
  String toString() {
    return (StringBuffer('BackupRecordRow(')
          ..write('backupId: $backupId, ')
          ..write('fileName: $fileName, ')
          ..write('filePath: $filePath, ')
          ..write('createdAt: $createdAt, ')
          ..write('messageCount: $messageCount, ')
          ..write('attachmentCount: $attachmentCount, ')
          ..write('totalSizeBytes: $totalSizeBytes, ')
          ..write('manifestVersion: $manifestVersion, ')
          ..write('schemaVersion: $schemaVersion, ')
          ..write('result: $result, ')
          ..write('failReason: $failReason')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(
    backupId,
    fileName,
    filePath,
    createdAt,
    messageCount,
    attachmentCount,
    totalSizeBytes,
    manifestVersion,
    schemaVersion,
    result,
    failReason,
  );
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is BackupRecordRow &&
          other.backupId == this.backupId &&
          other.fileName == this.fileName &&
          other.filePath == this.filePath &&
          other.createdAt == this.createdAt &&
          other.messageCount == this.messageCount &&
          other.attachmentCount == this.attachmentCount &&
          other.totalSizeBytes == this.totalSizeBytes &&
          other.manifestVersion == this.manifestVersion &&
          other.schemaVersion == this.schemaVersion &&
          other.result == this.result &&
          other.failReason == this.failReason);
}

class BackupRecordsCompanion extends UpdateCompanion<BackupRecordRow> {
  final Value<String> backupId;
  final Value<String> fileName;
  final Value<String?> filePath;
  final Value<String> createdAt;
  final Value<int> messageCount;
  final Value<int> attachmentCount;
  final Value<int> totalSizeBytes;
  final Value<int> manifestVersion;
  final Value<int> schemaVersion;
  final Value<String> result;
  final Value<String?> failReason;
  final Value<int> rowid;
  const BackupRecordsCompanion({
    this.backupId = const Value.absent(),
    this.fileName = const Value.absent(),
    this.filePath = const Value.absent(),
    this.createdAt = const Value.absent(),
    this.messageCount = const Value.absent(),
    this.attachmentCount = const Value.absent(),
    this.totalSizeBytes = const Value.absent(),
    this.manifestVersion = const Value.absent(),
    this.schemaVersion = const Value.absent(),
    this.result = const Value.absent(),
    this.failReason = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  BackupRecordsCompanion.insert({
    required String backupId,
    required String fileName,
    this.filePath = const Value.absent(),
    required String createdAt,
    required int messageCount,
    required int attachmentCount,
    required int totalSizeBytes,
    required int manifestVersion,
    required int schemaVersion,
    required String result,
    this.failReason = const Value.absent(),
    this.rowid = const Value.absent(),
  }) : backupId = Value(backupId),
       fileName = Value(fileName),
       createdAt = Value(createdAt),
       messageCount = Value(messageCount),
       attachmentCount = Value(attachmentCount),
       totalSizeBytes = Value(totalSizeBytes),
       manifestVersion = Value(manifestVersion),
       schemaVersion = Value(schemaVersion),
       result = Value(result);
  static Insertable<BackupRecordRow> custom({
    Expression<String>? backupId,
    Expression<String>? fileName,
    Expression<String>? filePath,
    Expression<String>? createdAt,
    Expression<int>? messageCount,
    Expression<int>? attachmentCount,
    Expression<int>? totalSizeBytes,
    Expression<int>? manifestVersion,
    Expression<int>? schemaVersion,
    Expression<String>? result,
    Expression<String>? failReason,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (backupId != null) 'backup_id': backupId,
      if (fileName != null) 'file_name': fileName,
      if (filePath != null) 'file_path': filePath,
      if (createdAt != null) 'created_at': createdAt,
      if (messageCount != null) 'message_count': messageCount,
      if (attachmentCount != null) 'attachment_count': attachmentCount,
      if (totalSizeBytes != null) 'total_size_bytes': totalSizeBytes,
      if (manifestVersion != null) 'manifest_version': manifestVersion,
      if (schemaVersion != null) 'schema_version': schemaVersion,
      if (result != null) 'result': result,
      if (failReason != null) 'fail_reason': failReason,
      if (rowid != null) 'rowid': rowid,
    });
  }

  BackupRecordsCompanion copyWith({
    Value<String>? backupId,
    Value<String>? fileName,
    Value<String?>? filePath,
    Value<String>? createdAt,
    Value<int>? messageCount,
    Value<int>? attachmentCount,
    Value<int>? totalSizeBytes,
    Value<int>? manifestVersion,
    Value<int>? schemaVersion,
    Value<String>? result,
    Value<String?>? failReason,
    Value<int>? rowid,
  }) {
    return BackupRecordsCompanion(
      backupId: backupId ?? this.backupId,
      fileName: fileName ?? this.fileName,
      filePath: filePath ?? this.filePath,
      createdAt: createdAt ?? this.createdAt,
      messageCount: messageCount ?? this.messageCount,
      attachmentCount: attachmentCount ?? this.attachmentCount,
      totalSizeBytes: totalSizeBytes ?? this.totalSizeBytes,
      manifestVersion: manifestVersion ?? this.manifestVersion,
      schemaVersion: schemaVersion ?? this.schemaVersion,
      result: result ?? this.result,
      failReason: failReason ?? this.failReason,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (backupId.present) {
      map['backup_id'] = Variable<String>(backupId.value);
    }
    if (fileName.present) {
      map['file_name'] = Variable<String>(fileName.value);
    }
    if (filePath.present) {
      map['file_path'] = Variable<String>(filePath.value);
    }
    if (createdAt.present) {
      map['created_at'] = Variable<String>(createdAt.value);
    }
    if (messageCount.present) {
      map['message_count'] = Variable<int>(messageCount.value);
    }
    if (attachmentCount.present) {
      map['attachment_count'] = Variable<int>(attachmentCount.value);
    }
    if (totalSizeBytes.present) {
      map['total_size_bytes'] = Variable<int>(totalSizeBytes.value);
    }
    if (manifestVersion.present) {
      map['manifest_version'] = Variable<int>(manifestVersion.value);
    }
    if (schemaVersion.present) {
      map['schema_version'] = Variable<int>(schemaVersion.value);
    }
    if (result.present) {
      map['result'] = Variable<String>(result.value);
    }
    if (failReason.present) {
      map['fail_reason'] = Variable<String>(failReason.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('BackupRecordsCompanion(')
          ..write('backupId: $backupId, ')
          ..write('fileName: $fileName, ')
          ..write('filePath: $filePath, ')
          ..write('createdAt: $createdAt, ')
          ..write('messageCount: $messageCount, ')
          ..write('attachmentCount: $attachmentCount, ')
          ..write('totalSizeBytes: $totalSizeBytes, ')
          ..write('manifestVersion: $manifestVersion, ')
          ..write('schemaVersion: $schemaVersion, ')
          ..write('result: $result, ')
          ..write('failReason: $failReason, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

class $RestoreRecordsTable extends RestoreRecords
    with TableInfo<$RestoreRecordsTable, RestoreRecordRow> {
  @override
  final GeneratedDatabase attachedDatabase;
  final String? _alias;
  $RestoreRecordsTable(this.attachedDatabase, [this._alias]);
  static const VerificationMeta _restoreIdMeta = const VerificationMeta(
    'restoreId',
  );
  @override
  late final GeneratedColumn<String> restoreId = GeneratedColumn<String>(
    'restore_id',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _backupIdMeta = const VerificationMeta(
    'backupId',
  );
  @override
  late final GeneratedColumn<String> backupId = GeneratedColumn<String>(
    'backup_id',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _sourcePathMeta = const VerificationMeta(
    'sourcePath',
  );
  @override
  late final GeneratedColumn<String> sourcePath = GeneratedColumn<String>(
    'source_path',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _targetRootMeta = const VerificationMeta(
    'targetRoot',
  );
  @override
  late final GeneratedColumn<String> targetRoot = GeneratedColumn<String>(
    'target_root',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _conflictModeMeta = const VerificationMeta(
    'conflictMode',
  );
  @override
  late final GeneratedColumn<String> conflictMode = GeneratedColumn<String>(
    'conflict_mode',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  static const VerificationMeta _restoredAtMeta = const VerificationMeta(
    'restoredAt',
  );
  @override
  late final GeneratedColumn<String> restoredAt = GeneratedColumn<String>(
    'restored_at',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _resultMeta = const VerificationMeta('result');
  @override
  late final GeneratedColumn<String> result = GeneratedColumn<String>(
    'result',
    aliasedName,
    false,
    type: DriftSqlType.string,
    requiredDuringInsert: true,
  );
  static const VerificationMeta _failReasonMeta = const VerificationMeta(
    'failReason',
  );
  @override
  late final GeneratedColumn<String> failReason = GeneratedColumn<String>(
    'fail_reason',
    aliasedName,
    true,
    type: DriftSqlType.string,
    requiredDuringInsert: false,
  );
  @override
  List<GeneratedColumn> get $columns => [
    restoreId,
    backupId,
    sourcePath,
    targetRoot,
    conflictMode,
    restoredAt,
    result,
    failReason,
  ];
  @override
  String get aliasedName => _alias ?? actualTableName;
  @override
  String get actualTableName => $name;
  static const String $name = 'restore_records';
  @override
  VerificationContext validateIntegrity(
    Insertable<RestoreRecordRow> instance, {
    bool isInserting = false,
  }) {
    final context = VerificationContext();
    final data = instance.toColumns(true);
    if (data.containsKey('restore_id')) {
      context.handle(
        _restoreIdMeta,
        restoreId.isAcceptableOrUnknown(data['restore_id']!, _restoreIdMeta),
      );
    } else if (isInserting) {
      context.missing(_restoreIdMeta);
    }
    if (data.containsKey('backup_id')) {
      context.handle(
        _backupIdMeta,
        backupId.isAcceptableOrUnknown(data['backup_id']!, _backupIdMeta),
      );
    }
    if (data.containsKey('source_path')) {
      context.handle(
        _sourcePathMeta,
        sourcePath.isAcceptableOrUnknown(data['source_path']!, _sourcePathMeta),
      );
    } else if (isInserting) {
      context.missing(_sourcePathMeta);
    }
    if (data.containsKey('target_root')) {
      context.handle(
        _targetRootMeta,
        targetRoot.isAcceptableOrUnknown(data['target_root']!, _targetRootMeta),
      );
    } else if (isInserting) {
      context.missing(_targetRootMeta);
    }
    if (data.containsKey('conflict_mode')) {
      context.handle(
        _conflictModeMeta,
        conflictMode.isAcceptableOrUnknown(
          data['conflict_mode']!,
          _conflictModeMeta,
        ),
      );
    }
    if (data.containsKey('restored_at')) {
      context.handle(
        _restoredAtMeta,
        restoredAt.isAcceptableOrUnknown(data['restored_at']!, _restoredAtMeta),
      );
    } else if (isInserting) {
      context.missing(_restoredAtMeta);
    }
    if (data.containsKey('result')) {
      context.handle(
        _resultMeta,
        result.isAcceptableOrUnknown(data['result']!, _resultMeta),
      );
    } else if (isInserting) {
      context.missing(_resultMeta);
    }
    if (data.containsKey('fail_reason')) {
      context.handle(
        _failReasonMeta,
        failReason.isAcceptableOrUnknown(data['fail_reason']!, _failReasonMeta),
      );
    }
    return context;
  }

  @override
  Set<GeneratedColumn> get $primaryKey => {restoreId};
  @override
  RestoreRecordRow map(Map<String, dynamic> data, {String? tablePrefix}) {
    final effectivePrefix = tablePrefix != null ? '$tablePrefix.' : '';
    return RestoreRecordRow(
      restoreId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}restore_id'],
      )!,
      backupId: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}backup_id'],
      ),
      sourcePath: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}source_path'],
      )!,
      targetRoot: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}target_root'],
      )!,
      conflictMode: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}conflict_mode'],
      ),
      restoredAt: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}restored_at'],
      )!,
      result: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}result'],
      )!,
      failReason: attachedDatabase.typeMapping.read(
        DriftSqlType.string,
        data['${effectivePrefix}fail_reason'],
      ),
    );
  }

  @override
  $RestoreRecordsTable createAlias(String alias) {
    return $RestoreRecordsTable(attachedDatabase, alias);
  }
}

class RestoreRecordRow extends DataClass
    implements Insertable<RestoreRecordRow> {
  final String restoreId;
  final String? backupId;
  final String sourcePath;
  final String targetRoot;

  /// overwrite / merge；空表示目标库原本为空，不需要冲突处理。
  final String? conflictMode;
  final String restoredAt;
  final String result;
  final String? failReason;
  const RestoreRecordRow({
    required this.restoreId,
    this.backupId,
    required this.sourcePath,
    required this.targetRoot,
    this.conflictMode,
    required this.restoredAt,
    required this.result,
    this.failReason,
  });
  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    map['restore_id'] = Variable<String>(restoreId);
    if (!nullToAbsent || backupId != null) {
      map['backup_id'] = Variable<String>(backupId);
    }
    map['source_path'] = Variable<String>(sourcePath);
    map['target_root'] = Variable<String>(targetRoot);
    if (!nullToAbsent || conflictMode != null) {
      map['conflict_mode'] = Variable<String>(conflictMode);
    }
    map['restored_at'] = Variable<String>(restoredAt);
    map['result'] = Variable<String>(result);
    if (!nullToAbsent || failReason != null) {
      map['fail_reason'] = Variable<String>(failReason);
    }
    return map;
  }

  RestoreRecordsCompanion toCompanion(bool nullToAbsent) {
    return RestoreRecordsCompanion(
      restoreId: Value(restoreId),
      backupId: backupId == null && nullToAbsent
          ? const Value.absent()
          : Value(backupId),
      sourcePath: Value(sourcePath),
      targetRoot: Value(targetRoot),
      conflictMode: conflictMode == null && nullToAbsent
          ? const Value.absent()
          : Value(conflictMode),
      restoredAt: Value(restoredAt),
      result: Value(result),
      failReason: failReason == null && nullToAbsent
          ? const Value.absent()
          : Value(failReason),
    );
  }

  factory RestoreRecordRow.fromJson(
    Map<String, dynamic> json, {
    ValueSerializer? serializer,
  }) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return RestoreRecordRow(
      restoreId: serializer.fromJson<String>(json['restoreId']),
      backupId: serializer.fromJson<String?>(json['backupId']),
      sourcePath: serializer.fromJson<String>(json['sourcePath']),
      targetRoot: serializer.fromJson<String>(json['targetRoot']),
      conflictMode: serializer.fromJson<String?>(json['conflictMode']),
      restoredAt: serializer.fromJson<String>(json['restoredAt']),
      result: serializer.fromJson<String>(json['result']),
      failReason: serializer.fromJson<String?>(json['failReason']),
    );
  }
  @override
  Map<String, dynamic> toJson({ValueSerializer? serializer}) {
    serializer ??= driftRuntimeOptions.defaultSerializer;
    return <String, dynamic>{
      'restoreId': serializer.toJson<String>(restoreId),
      'backupId': serializer.toJson<String?>(backupId),
      'sourcePath': serializer.toJson<String>(sourcePath),
      'targetRoot': serializer.toJson<String>(targetRoot),
      'conflictMode': serializer.toJson<String?>(conflictMode),
      'restoredAt': serializer.toJson<String>(restoredAt),
      'result': serializer.toJson<String>(result),
      'failReason': serializer.toJson<String?>(failReason),
    };
  }

  RestoreRecordRow copyWith({
    String? restoreId,
    Value<String?> backupId = const Value.absent(),
    String? sourcePath,
    String? targetRoot,
    Value<String?> conflictMode = const Value.absent(),
    String? restoredAt,
    String? result,
    Value<String?> failReason = const Value.absent(),
  }) => RestoreRecordRow(
    restoreId: restoreId ?? this.restoreId,
    backupId: backupId.present ? backupId.value : this.backupId,
    sourcePath: sourcePath ?? this.sourcePath,
    targetRoot: targetRoot ?? this.targetRoot,
    conflictMode: conflictMode.present ? conflictMode.value : this.conflictMode,
    restoredAt: restoredAt ?? this.restoredAt,
    result: result ?? this.result,
    failReason: failReason.present ? failReason.value : this.failReason,
  );
  RestoreRecordRow copyWithCompanion(RestoreRecordsCompanion data) {
    return RestoreRecordRow(
      restoreId: data.restoreId.present ? data.restoreId.value : this.restoreId,
      backupId: data.backupId.present ? data.backupId.value : this.backupId,
      sourcePath: data.sourcePath.present
          ? data.sourcePath.value
          : this.sourcePath,
      targetRoot: data.targetRoot.present
          ? data.targetRoot.value
          : this.targetRoot,
      conflictMode: data.conflictMode.present
          ? data.conflictMode.value
          : this.conflictMode,
      restoredAt: data.restoredAt.present
          ? data.restoredAt.value
          : this.restoredAt,
      result: data.result.present ? data.result.value : this.result,
      failReason: data.failReason.present
          ? data.failReason.value
          : this.failReason,
    );
  }

  @override
  String toString() {
    return (StringBuffer('RestoreRecordRow(')
          ..write('restoreId: $restoreId, ')
          ..write('backupId: $backupId, ')
          ..write('sourcePath: $sourcePath, ')
          ..write('targetRoot: $targetRoot, ')
          ..write('conflictMode: $conflictMode, ')
          ..write('restoredAt: $restoredAt, ')
          ..write('result: $result, ')
          ..write('failReason: $failReason')
          ..write(')'))
        .toString();
  }

  @override
  int get hashCode => Object.hash(
    restoreId,
    backupId,
    sourcePath,
    targetRoot,
    conflictMode,
    restoredAt,
    result,
    failReason,
  );
  @override
  bool operator ==(Object other) =>
      identical(this, other) ||
      (other is RestoreRecordRow &&
          other.restoreId == this.restoreId &&
          other.backupId == this.backupId &&
          other.sourcePath == this.sourcePath &&
          other.targetRoot == this.targetRoot &&
          other.conflictMode == this.conflictMode &&
          other.restoredAt == this.restoredAt &&
          other.result == this.result &&
          other.failReason == this.failReason);
}

class RestoreRecordsCompanion extends UpdateCompanion<RestoreRecordRow> {
  final Value<String> restoreId;
  final Value<String?> backupId;
  final Value<String> sourcePath;
  final Value<String> targetRoot;
  final Value<String?> conflictMode;
  final Value<String> restoredAt;
  final Value<String> result;
  final Value<String?> failReason;
  final Value<int> rowid;
  const RestoreRecordsCompanion({
    this.restoreId = const Value.absent(),
    this.backupId = const Value.absent(),
    this.sourcePath = const Value.absent(),
    this.targetRoot = const Value.absent(),
    this.conflictMode = const Value.absent(),
    this.restoredAt = const Value.absent(),
    this.result = const Value.absent(),
    this.failReason = const Value.absent(),
    this.rowid = const Value.absent(),
  });
  RestoreRecordsCompanion.insert({
    required String restoreId,
    this.backupId = const Value.absent(),
    required String sourcePath,
    required String targetRoot,
    this.conflictMode = const Value.absent(),
    required String restoredAt,
    required String result,
    this.failReason = const Value.absent(),
    this.rowid = const Value.absent(),
  }) : restoreId = Value(restoreId),
       sourcePath = Value(sourcePath),
       targetRoot = Value(targetRoot),
       restoredAt = Value(restoredAt),
       result = Value(result);
  static Insertable<RestoreRecordRow> custom({
    Expression<String>? restoreId,
    Expression<String>? backupId,
    Expression<String>? sourcePath,
    Expression<String>? targetRoot,
    Expression<String>? conflictMode,
    Expression<String>? restoredAt,
    Expression<String>? result,
    Expression<String>? failReason,
    Expression<int>? rowid,
  }) {
    return RawValuesInsertable({
      if (restoreId != null) 'restore_id': restoreId,
      if (backupId != null) 'backup_id': backupId,
      if (sourcePath != null) 'source_path': sourcePath,
      if (targetRoot != null) 'target_root': targetRoot,
      if (conflictMode != null) 'conflict_mode': conflictMode,
      if (restoredAt != null) 'restored_at': restoredAt,
      if (result != null) 'result': result,
      if (failReason != null) 'fail_reason': failReason,
      if (rowid != null) 'rowid': rowid,
    });
  }

  RestoreRecordsCompanion copyWith({
    Value<String>? restoreId,
    Value<String?>? backupId,
    Value<String>? sourcePath,
    Value<String>? targetRoot,
    Value<String?>? conflictMode,
    Value<String>? restoredAt,
    Value<String>? result,
    Value<String?>? failReason,
    Value<int>? rowid,
  }) {
    return RestoreRecordsCompanion(
      restoreId: restoreId ?? this.restoreId,
      backupId: backupId ?? this.backupId,
      sourcePath: sourcePath ?? this.sourcePath,
      targetRoot: targetRoot ?? this.targetRoot,
      conflictMode: conflictMode ?? this.conflictMode,
      restoredAt: restoredAt ?? this.restoredAt,
      result: result ?? this.result,
      failReason: failReason ?? this.failReason,
      rowid: rowid ?? this.rowid,
    );
  }

  @override
  Map<String, Expression> toColumns(bool nullToAbsent) {
    final map = <String, Expression>{};
    if (restoreId.present) {
      map['restore_id'] = Variable<String>(restoreId.value);
    }
    if (backupId.present) {
      map['backup_id'] = Variable<String>(backupId.value);
    }
    if (sourcePath.present) {
      map['source_path'] = Variable<String>(sourcePath.value);
    }
    if (targetRoot.present) {
      map['target_root'] = Variable<String>(targetRoot.value);
    }
    if (conflictMode.present) {
      map['conflict_mode'] = Variable<String>(conflictMode.value);
    }
    if (restoredAt.present) {
      map['restored_at'] = Variable<String>(restoredAt.value);
    }
    if (result.present) {
      map['result'] = Variable<String>(result.value);
    }
    if (failReason.present) {
      map['fail_reason'] = Variable<String>(failReason.value);
    }
    if (rowid.present) {
      map['rowid'] = Variable<int>(rowid.value);
    }
    return map;
  }

  @override
  String toString() {
    return (StringBuffer('RestoreRecordsCompanion(')
          ..write('restoreId: $restoreId, ')
          ..write('backupId: $backupId, ')
          ..write('sourcePath: $sourcePath, ')
          ..write('targetRoot: $targetRoot, ')
          ..write('conflictMode: $conflictMode, ')
          ..write('restoredAt: $restoredAt, ')
          ..write('result: $result, ')
          ..write('failReason: $failReason, ')
          ..write('rowid: $rowid')
          ..write(')'))
        .toString();
  }
}

abstract class _$AppDatabase extends GeneratedDatabase {
  _$AppDatabase(QueryExecutor e) : super(e);
  $AppDatabaseManager get managers => $AppDatabaseManager(this);
  late final $MessagesTable messages = $MessagesTable(this);
  late final $AttachmentsTable attachments = $AttachmentsTable(this);
  late final $TopicsTable topics = $TopicsTable(this);
  late final $LibraryMetaTable libraryMeta = $LibraryMetaTable(this);
  late final $BackupRecordsTable backupRecords = $BackupRecordsTable(this);
  late final $RestoreRecordsTable restoreRecords = $RestoreRecordsTable(this);
  late final Index idxMsgTime = Index(
    'idx_msg_time',
    'CREATE INDEX idx_msg_time ON messages (occurred_at)',
  );
  late final Index idxMsgTopic = Index(
    'idx_msg_topic',
    'CREATE INDEX idx_msg_topic ON messages (topic_id)',
  );
  late final Index idxMsgReview = Index(
    'idx_msg_review',
    'CREATE INDEX idx_msg_review ON messages (sort_state)',
  );
  late final Index idxAttMsg = Index(
    'idx_att_msg',
    'CREATE INDEX idx_att_msg ON attachments (message_id)',
  );
  late final Index idxBackupTime = Index(
    'idx_backup_time',
    'CREATE INDEX idx_backup_time ON backup_records (created_at)',
  );
  late final Index idxRestoreTime = Index(
    'idx_restore_time',
    'CREATE INDEX idx_restore_time ON restore_records (restored_at)',
  );
  @override
  Iterable<TableInfo<Table, Object?>> get allTables =>
      allSchemaEntities.whereType<TableInfo<Table, Object?>>();
  @override
  List<DatabaseSchemaEntity> get allSchemaEntities => [
    messages,
    attachments,
    topics,
    libraryMeta,
    backupRecords,
    restoreRecords,
    idxMsgTime,
    idxMsgTopic,
    idxMsgReview,
    idxAttMsg,
    idxBackupTime,
    idxRestoreTime,
  ];
  @override
  StreamQueryUpdateRules get streamUpdateRules => const StreamQueryUpdateRules([
    WritePropagation(
      on: TableUpdateQuery.onTableName(
        'messages',
        limitUpdateKind: UpdateKind.delete,
      ),
      result: [TableUpdate('attachments', kind: UpdateKind.delete)],
    ),
  ]);
}

typedef $$MessagesTableCreateCompanionBuilder = MessagesCompanion Function({
  required String messageId,
  required int seqNo,
  required String source,
  required String type,
  Value<String?> body,
  Value<String?> voiceTranscript,
  required String occurredAt,
  required String createdAt,
  Value<String?> topicId,
  Value<String> sortState,
  Value<String?> decision,
  Value<double?> aiConfidence,
  Value<String?> suggestedTopicId,
  Value<String?> suggestionReason,
  Value<String?> reviewEnteredAt,
  Value<String?> reviewResolvedAt,
  Value<String?> wechatMsgId,
  Value<bool> attachmentSaved,
  Value<int> rowid,
});
typedef $$MessagesTableUpdateCompanionBuilder = MessagesCompanion Function({
  Value<String> messageId,
  Value<int> seqNo,
  Value<String> source,
  Value<String> type,
  Value<String?> body,
  Value<String?> voiceTranscript,
  Value<String> occurredAt,
  Value<String> createdAt,
  Value<String?> topicId,
  Value<String> sortState,
  Value<String?> decision,
  Value<double?> aiConfidence,
  Value<String?> suggestedTopicId,
  Value<String?> suggestionReason,
  Value<String?> reviewEnteredAt,
  Value<String?> reviewResolvedAt,
  Value<String?> wechatMsgId,
  Value<bool> attachmentSaved,
  Value<int> rowid,
});

final class $$MessagesTableReferences
    extends BaseReferences<_$AppDatabase, $MessagesTable, MessageRow> {
  $$MessagesTableReferences(super.$_db, super.$_table, super.$_typedResult);

  static MultiTypedResultKey<$AttachmentsTable, List<AttachmentRow>>
  _attachmentsRefsTable(_$AppDatabase db) => MultiTypedResultKey.fromTable(
    db.attachments,
    aliasName: 'messages__message_id__attachments__message_id',
  );

  $$AttachmentsTableProcessedTableManager get attachmentsRefs {
    final manager = $$AttachmentsTableTableManager($_db, $_db.attachments)
        .filter(
          (f) => f.messageId.messageId.sqlEquals(
            $_itemColumn<String>('message_id')!,
          ),
        );

    final cache = $_typedResult.readTableOrNull(_attachmentsRefsTable($_db));
    return ProcessedTableManager(
      manager.$state.copyWith(prefetchedData: cache),
    );
  }
}

class $$MessagesTableFilterComposer
    extends Composer<_$AppDatabase, $MessagesTable> {
  $$MessagesTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get messageId => $composableBuilder(
    column: $table.messageId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get seqNo => $composableBuilder(
    column: $table.seqNo,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get source => $composableBuilder(
    column: $table.source,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get type => $composableBuilder(
    column: $table.type,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get body => $composableBuilder(
    column: $table.body,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get voiceTranscript => $composableBuilder(
    column: $table.voiceTranscript,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get occurredAt => $composableBuilder(
    column: $table.occurredAt,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get topicId => $composableBuilder(
    column: $table.topicId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get sortState => $composableBuilder(
    column: $table.sortState,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get decision => $composableBuilder(
    column: $table.decision,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<double> get aiConfidence => $composableBuilder(
    column: $table.aiConfidence,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get suggestedTopicId => $composableBuilder(
    column: $table.suggestedTopicId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get suggestionReason => $composableBuilder(
    column: $table.suggestionReason,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get reviewEnteredAt => $composableBuilder(
    column: $table.reviewEnteredAt,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get reviewResolvedAt => $composableBuilder(
    column: $table.reviewResolvedAt,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get wechatMsgId => $composableBuilder(
    column: $table.wechatMsgId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<bool> get attachmentSaved => $composableBuilder(
    column: $table.attachmentSaved,
    builder: (column) => ColumnFilters(column),
  );

  Expression<bool> attachmentsRefs(
    Expression<bool> Function($$AttachmentsTableFilterComposer f) f,
  ) {
    final $$AttachmentsTableFilterComposer composer = $composerBuilder(
      composer: this,
      getCurrentColumn: (t) => t.messageId,
      referencedTable: $db.attachments,
      getReferencedColumn: (t) => t.messageId,
      builder:
          (
            joinBuilder, {
            $addJoinBuilderToRootComposer,
            $removeJoinBuilderFromRootComposer,
          }) => $$AttachmentsTableFilterComposer(
            $db: $db,
            $table: $db.attachments,
            $addJoinBuilderToRootComposer: $addJoinBuilderToRootComposer,
            joinBuilder: joinBuilder,
            $removeJoinBuilderFromRootComposer:
                $removeJoinBuilderFromRootComposer,
          ),
    );
    return f(composer);
  }
}

class $$MessagesTableOrderingComposer
    extends Composer<_$AppDatabase, $MessagesTable> {
  $$MessagesTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get messageId => $composableBuilder(
    column: $table.messageId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get seqNo => $composableBuilder(
    column: $table.seqNo,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get source => $composableBuilder(
    column: $table.source,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get type => $composableBuilder(
    column: $table.type,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get body => $composableBuilder(
    column: $table.body,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get voiceTranscript => $composableBuilder(
    column: $table.voiceTranscript,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get occurredAt => $composableBuilder(
    column: $table.occurredAt,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get topicId => $composableBuilder(
    column: $table.topicId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get sortState => $composableBuilder(
    column: $table.sortState,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get decision => $composableBuilder(
    column: $table.decision,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<double> get aiConfidence => $composableBuilder(
    column: $table.aiConfidence,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get suggestedTopicId => $composableBuilder(
    column: $table.suggestedTopicId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get suggestionReason => $composableBuilder(
    column: $table.suggestionReason,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get reviewEnteredAt => $composableBuilder(
    column: $table.reviewEnteredAt,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get reviewResolvedAt => $composableBuilder(
    column: $table.reviewResolvedAt,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get wechatMsgId => $composableBuilder(
    column: $table.wechatMsgId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<bool> get attachmentSaved => $composableBuilder(
    column: $table.attachmentSaved,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$MessagesTableAnnotationComposer
    extends Composer<_$AppDatabase, $MessagesTable> {
  $$MessagesTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get messageId =>
      $composableBuilder(column: $table.messageId, builder: (column) => column);

  GeneratedColumn<int> get seqNo =>
      $composableBuilder(column: $table.seqNo, builder: (column) => column);

  GeneratedColumn<String> get source =>
      $composableBuilder(column: $table.source, builder: (column) => column);

  GeneratedColumn<String> get type =>
      $composableBuilder(column: $table.type, builder: (column) => column);

  GeneratedColumn<String> get body =>
      $composableBuilder(column: $table.body, builder: (column) => column);

  GeneratedColumn<String> get voiceTranscript => $composableBuilder(
    column: $table.voiceTranscript,
    builder: (column) => column,
  );

  GeneratedColumn<String> get occurredAt => $composableBuilder(
    column: $table.occurredAt,
    builder: (column) => column,
  );

  GeneratedColumn<String> get createdAt =>
      $composableBuilder(column: $table.createdAt, builder: (column) => column);

  GeneratedColumn<String> get topicId =>
      $composableBuilder(column: $table.topicId, builder: (column) => column);

  GeneratedColumn<String> get sortState =>
      $composableBuilder(column: $table.sortState, builder: (column) => column);

  GeneratedColumn<String> get decision =>
      $composableBuilder(column: $table.decision, builder: (column) => column);

  GeneratedColumn<double> get aiConfidence => $composableBuilder(
    column: $table.aiConfidence,
    builder: (column) => column,
  );

  GeneratedColumn<String> get suggestedTopicId => $composableBuilder(
    column: $table.suggestedTopicId,
    builder: (column) => column,
  );

  GeneratedColumn<String> get suggestionReason => $composableBuilder(
    column: $table.suggestionReason,
    builder: (column) => column,
  );

  GeneratedColumn<String> get reviewEnteredAt => $composableBuilder(
    column: $table.reviewEnteredAt,
    builder: (column) => column,
  );

  GeneratedColumn<String> get reviewResolvedAt => $composableBuilder(
    column: $table.reviewResolvedAt,
    builder: (column) => column,
  );

  GeneratedColumn<String> get wechatMsgId => $composableBuilder(
    column: $table.wechatMsgId,
    builder: (column) => column,
  );

  GeneratedColumn<bool> get attachmentSaved => $composableBuilder(
    column: $table.attachmentSaved,
    builder: (column) => column,
  );

  Expression<T> attachmentsRefs<T extends Object>(
    Expression<T> Function($$AttachmentsTableAnnotationComposer a) f,
  ) {
    final $$AttachmentsTableAnnotationComposer composer = $composerBuilder(
      composer: this,
      getCurrentColumn: (t) => t.messageId,
      referencedTable: $db.attachments,
      getReferencedColumn: (t) => t.messageId,
      builder:
          (
            joinBuilder, {
            $addJoinBuilderToRootComposer,
            $removeJoinBuilderFromRootComposer,
          }) => $$AttachmentsTableAnnotationComposer(
            $db: $db,
            $table: $db.attachments,
            $addJoinBuilderToRootComposer: $addJoinBuilderToRootComposer,
            joinBuilder: joinBuilder,
            $removeJoinBuilderFromRootComposer:
                $removeJoinBuilderFromRootComposer,
          ),
    );
    return f(composer);
  }
}

class $$MessagesTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $MessagesTable,
          MessageRow,
          $$MessagesTableFilterComposer,
          $$MessagesTableOrderingComposer,
          $$MessagesTableAnnotationComposer,
          $$MessagesTableCreateCompanionBuilder,
          $$MessagesTableUpdateCompanionBuilder,
          (MessageRow, $$MessagesTableReferences),
          MessageRow,
          PrefetchHooks Function({bool attachmentsRefs})
        > {
  $$MessagesTableTableManager(_$AppDatabase db, $MessagesTable table)
    : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$MessagesTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$MessagesTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$MessagesTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<String> messageId = const Value.absent(),
                Value<int> seqNo = const Value.absent(),
                Value<String> source = const Value.absent(),
                Value<String> type = const Value.absent(),
                Value<String?> body = const Value.absent(),
                Value<String?> voiceTranscript = const Value.absent(),
                Value<String> occurredAt = const Value.absent(),
                Value<String> createdAt = const Value.absent(),
                Value<String?> topicId = const Value.absent(),
                Value<String> sortState = const Value.absent(),
                Value<String?> decision = const Value.absent(),
                Value<double?> aiConfidence = const Value.absent(),
                Value<String?> suggestedTopicId = const Value.absent(),
                Value<String?> suggestionReason = const Value.absent(),
                Value<String?> reviewEnteredAt = const Value.absent(),
                Value<String?> reviewResolvedAt = const Value.absent(),
                Value<String?> wechatMsgId = const Value.absent(),
                Value<bool> attachmentSaved = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => MessagesCompanion(
                messageId: messageId,
                seqNo: seqNo,
                source: source,
                type: type,
                body: body,
                voiceTranscript: voiceTranscript,
                occurredAt: occurredAt,
                createdAt: createdAt,
                topicId: topicId,
                sortState: sortState,
                decision: decision,
                aiConfidence: aiConfidence,
                suggestedTopicId: suggestedTopicId,
                suggestionReason: suggestionReason,
                reviewEnteredAt: reviewEnteredAt,
                reviewResolvedAt: reviewResolvedAt,
                wechatMsgId: wechatMsgId,
                attachmentSaved: attachmentSaved,
                rowid: rowid,
              ),
          createCompanionCallback:
              ({
                required String messageId,
                required int seqNo,
                required String source,
                required String type,
                Value<String?> body = const Value.absent(),
                Value<String?> voiceTranscript = const Value.absent(),
                required String occurredAt,
                required String createdAt,
                Value<String?> topicId = const Value.absent(),
                Value<String> sortState = const Value.absent(),
                Value<String?> decision = const Value.absent(),
                Value<double?> aiConfidence = const Value.absent(),
                Value<String?> suggestedTopicId = const Value.absent(),
                Value<String?> suggestionReason = const Value.absent(),
                Value<String?> reviewEnteredAt = const Value.absent(),
                Value<String?> reviewResolvedAt = const Value.absent(),
                Value<String?> wechatMsgId = const Value.absent(),
                Value<bool> attachmentSaved = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => MessagesCompanion.insert(
                messageId: messageId,
                seqNo: seqNo,
                source: source,
                type: type,
                body: body,
                voiceTranscript: voiceTranscript,
                occurredAt: occurredAt,
                createdAt: createdAt,
                topicId: topicId,
                sortState: sortState,
                decision: decision,
                aiConfidence: aiConfidence,
                suggestedTopicId: suggestedTopicId,
                suggestionReason: suggestionReason,
                reviewEnteredAt: reviewEnteredAt,
                reviewResolvedAt: reviewResolvedAt,
                wechatMsgId: wechatMsgId,
                attachmentSaved: attachmentSaved,
                rowid: rowid,
              ),
          withReferenceMapper: (p0) => p0
              .map(
                (e) => (
                  e.readTable<$MessagesTable, MessageRow>(table),
                  $$MessagesTableReferences(db, table, e),
                ),
              )
              .toList(),
          prefetchHooksCallback: ({attachmentsRefs = false}) {
            return PrefetchHooks(
              db: db,
              explicitlyWatchedTables: [if (attachmentsRefs) db.attachments],
              addJoins: null,
              getPrefetchedDataCallback: (items) async {
                return [
                  if (attachmentsRefs)
                    await $_getPrefetchedDataByColumns<
                      MessageRow,
                      $MessagesTable,
                      AttachmentRow,
                      $AttachmentsTable
                    >(
                      currentTable: table,
                      referencedTable: $$MessagesTableReferences
                          ._attachmentsRefsTable(db),
                      managerFromTypedResult: (p0) => $$MessagesTableReferences(
                        db,
                        table,
                        p0,
                      ).attachmentsRefs,
                      currentColumn: 'message_id',
                      referencedColumn: 'message_id',
                      typedResults: items,
                    ),
                ];
              },
            );
          },
        ),
      );
}

typedef $$MessagesTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $MessagesTable,
      MessageRow,
      $$MessagesTableFilterComposer,
      $$MessagesTableOrderingComposer,
      $$MessagesTableAnnotationComposer,
      $$MessagesTableCreateCompanionBuilder,
      $$MessagesTableUpdateCompanionBuilder,
      (MessageRow, $$MessagesTableReferences),
      MessageRow,
      PrefetchHooks Function({bool attachmentsRefs})
    >;
typedef $$AttachmentsTableCreateCompanionBuilder =
    AttachmentsCompanion Function({
      required String attachmentId,
      required String messageId,
      required String fileName,
      required String mimeType,
      required int fileSize,
      required String localPath,
      required String checksum,
      required String attachmentType,
      Value<String?> cloudExpiresAt,
      Value<String> purgeState,
      required String createdAt,
      Value<int> rowid,
    });
typedef $$AttachmentsTableUpdateCompanionBuilder =
    AttachmentsCompanion Function({
      Value<String> attachmentId,
      Value<String> messageId,
      Value<String> fileName,
      Value<String> mimeType,
      Value<int> fileSize,
      Value<String> localPath,
      Value<String> checksum,
      Value<String> attachmentType,
      Value<String?> cloudExpiresAt,
      Value<String> purgeState,
      Value<String> createdAt,
      Value<int> rowid,
    });

final class $$AttachmentsTableReferences
    extends BaseReferences<_$AppDatabase, $AttachmentsTable, AttachmentRow> {
  $$AttachmentsTableReferences(super.$_db, super.$_table, super.$_typedResult);

  static $MessagesTable _messageIdTable(_$AppDatabase db) =>
      db.messages.createAlias('attachments__message_id__messages__message_id');

  $$MessagesTableProcessedTableManager get messageId {
    final $_column = $_itemColumn<String>('message_id')!;

    final manager = $$MessagesTableTableManager(
      $_db,
      $_db.messages,
    ).filter((f) => f.messageId.sqlEquals($_column));
    final item = $_typedResult.readTableOrNull(_messageIdTable($_db));
    if (item == null) return manager;
    return ProcessedTableManager(
      manager.$state.copyWith(prefetchedData: [item]),
    );
  }
}

class $$AttachmentsTableFilterComposer
    extends Composer<_$AppDatabase, $AttachmentsTable> {
  $$AttachmentsTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get attachmentId => $composableBuilder(
    column: $table.attachmentId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get fileName => $composableBuilder(
    column: $table.fileName,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get mimeType => $composableBuilder(
    column: $table.mimeType,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get fileSize => $composableBuilder(
    column: $table.fileSize,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get localPath => $composableBuilder(
    column: $table.localPath,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get checksum => $composableBuilder(
    column: $table.checksum,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get attachmentType => $composableBuilder(
    column: $table.attachmentType,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get cloudExpiresAt => $composableBuilder(
    column: $table.cloudExpiresAt,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get purgeState => $composableBuilder(
    column: $table.purgeState,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnFilters(column),
  );

  $$MessagesTableFilterComposer get messageId {
    final $$MessagesTableFilterComposer composer = $composerBuilder(
      composer: this,
      getCurrentColumn: (t) => t.messageId,
      referencedTable: $db.messages,
      getReferencedColumn: (t) => t.messageId,
      builder:
          (
            joinBuilder, {
            $addJoinBuilderToRootComposer,
            $removeJoinBuilderFromRootComposer,
          }) => $$MessagesTableFilterComposer(
            $db: $db,
            $table: $db.messages,
            $addJoinBuilderToRootComposer: $addJoinBuilderToRootComposer,
            joinBuilder: joinBuilder,
            $removeJoinBuilderFromRootComposer:
                $removeJoinBuilderFromRootComposer,
          ),
    );
    return composer;
  }
}

class $$AttachmentsTableOrderingComposer
    extends Composer<_$AppDatabase, $AttachmentsTable> {
  $$AttachmentsTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get attachmentId => $composableBuilder(
    column: $table.attachmentId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get fileName => $composableBuilder(
    column: $table.fileName,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get mimeType => $composableBuilder(
    column: $table.mimeType,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get fileSize => $composableBuilder(
    column: $table.fileSize,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get localPath => $composableBuilder(
    column: $table.localPath,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get checksum => $composableBuilder(
    column: $table.checksum,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get attachmentType => $composableBuilder(
    column: $table.attachmentType,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get cloudExpiresAt => $composableBuilder(
    column: $table.cloudExpiresAt,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get purgeState => $composableBuilder(
    column: $table.purgeState,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnOrderings(column),
  );

  $$MessagesTableOrderingComposer get messageId {
    final $$MessagesTableOrderingComposer composer = $composerBuilder(
      composer: this,
      getCurrentColumn: (t) => t.messageId,
      referencedTable: $db.messages,
      getReferencedColumn: (t) => t.messageId,
      builder:
          (
            joinBuilder, {
            $addJoinBuilderToRootComposer,
            $removeJoinBuilderFromRootComposer,
          }) => $$MessagesTableOrderingComposer(
            $db: $db,
            $table: $db.messages,
            $addJoinBuilderToRootComposer: $addJoinBuilderToRootComposer,
            joinBuilder: joinBuilder,
            $removeJoinBuilderFromRootComposer:
                $removeJoinBuilderFromRootComposer,
          ),
    );
    return composer;
  }
}

class $$AttachmentsTableAnnotationComposer
    extends Composer<_$AppDatabase, $AttachmentsTable> {
  $$AttachmentsTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get attachmentId => $composableBuilder(
    column: $table.attachmentId,
    builder: (column) => column,
  );

  GeneratedColumn<String> get fileName =>
      $composableBuilder(column: $table.fileName, builder: (column) => column);

  GeneratedColumn<String> get mimeType =>
      $composableBuilder(column: $table.mimeType, builder: (column) => column);

  GeneratedColumn<int> get fileSize =>
      $composableBuilder(column: $table.fileSize, builder: (column) => column);

  GeneratedColumn<String> get localPath =>
      $composableBuilder(column: $table.localPath, builder: (column) => column);

  GeneratedColumn<String> get checksum =>
      $composableBuilder(column: $table.checksum, builder: (column) => column);

  GeneratedColumn<String> get attachmentType => $composableBuilder(
    column: $table.attachmentType,
    builder: (column) => column,
  );

  GeneratedColumn<String> get cloudExpiresAt => $composableBuilder(
    column: $table.cloudExpiresAt,
    builder: (column) => column,
  );

  GeneratedColumn<String> get purgeState => $composableBuilder(
    column: $table.purgeState,
    builder: (column) => column,
  );

  GeneratedColumn<String> get createdAt =>
      $composableBuilder(column: $table.createdAt, builder: (column) => column);

  $$MessagesTableAnnotationComposer get messageId {
    final $$MessagesTableAnnotationComposer composer = $composerBuilder(
      composer: this,
      getCurrentColumn: (t) => t.messageId,
      referencedTable: $db.messages,
      getReferencedColumn: (t) => t.messageId,
      builder:
          (
            joinBuilder, {
            $addJoinBuilderToRootComposer,
            $removeJoinBuilderFromRootComposer,
          }) => $$MessagesTableAnnotationComposer(
            $db: $db,
            $table: $db.messages,
            $addJoinBuilderToRootComposer: $addJoinBuilderToRootComposer,
            joinBuilder: joinBuilder,
            $removeJoinBuilderFromRootComposer:
                $removeJoinBuilderFromRootComposer,
          ),
    );
    return composer;
  }
}

class $$AttachmentsTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $AttachmentsTable,
          AttachmentRow,
          $$AttachmentsTableFilterComposer,
          $$AttachmentsTableOrderingComposer,
          $$AttachmentsTableAnnotationComposer,
          $$AttachmentsTableCreateCompanionBuilder,
          $$AttachmentsTableUpdateCompanionBuilder,
          (AttachmentRow, $$AttachmentsTableReferences),
          AttachmentRow,
          PrefetchHooks Function({bool messageId})
        > {
  $$AttachmentsTableTableManager(_$AppDatabase db, $AttachmentsTable table)
    : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$AttachmentsTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$AttachmentsTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$AttachmentsTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<String> attachmentId = const Value.absent(),
                Value<String> messageId = const Value.absent(),
                Value<String> fileName = const Value.absent(),
                Value<String> mimeType = const Value.absent(),
                Value<int> fileSize = const Value.absent(),
                Value<String> localPath = const Value.absent(),
                Value<String> checksum = const Value.absent(),
                Value<String> attachmentType = const Value.absent(),
                Value<String?> cloudExpiresAt = const Value.absent(),
                Value<String> purgeState = const Value.absent(),
                Value<String> createdAt = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => AttachmentsCompanion(
                attachmentId: attachmentId,
                messageId: messageId,
                fileName: fileName,
                mimeType: mimeType,
                fileSize: fileSize,
                localPath: localPath,
                checksum: checksum,
                attachmentType: attachmentType,
                cloudExpiresAt: cloudExpiresAt,
                purgeState: purgeState,
                createdAt: createdAt,
                rowid: rowid,
              ),
          createCompanionCallback:
              ({
                required String attachmentId,
                required String messageId,
                required String fileName,
                required String mimeType,
                required int fileSize,
                required String localPath,
                required String checksum,
                required String attachmentType,
                Value<String?> cloudExpiresAt = const Value.absent(),
                Value<String> purgeState = const Value.absent(),
                required String createdAt,
                Value<int> rowid = const Value.absent(),
              }) => AttachmentsCompanion.insert(
                attachmentId: attachmentId,
                messageId: messageId,
                fileName: fileName,
                mimeType: mimeType,
                fileSize: fileSize,
                localPath: localPath,
                checksum: checksum,
                attachmentType: attachmentType,
                cloudExpiresAt: cloudExpiresAt,
                purgeState: purgeState,
                createdAt: createdAt,
                rowid: rowid,
              ),
          withReferenceMapper: (p0) => p0
              .map(
                (e) => (
                  e.readTable<$AttachmentsTable, AttachmentRow>(table),
                  $$AttachmentsTableReferences(db, table, e),
                ),
              )
              .toList(),
          prefetchHooksCallback: ({messageId = false}) {
            return PrefetchHooks(
              db: db,
              explicitlyWatchedTables: [],
              addJoins:
                  <
                    T extends TableManagerState<
                      dynamic,
                      dynamic,
                      dynamic,
                      dynamic,
                      dynamic,
                      dynamic,
                      dynamic,
                      dynamic,
                      dynamic,
                      dynamic,
                      dynamic
                    >
                  >(state) {
                    if (messageId) {
                      state = state.withJoin(
                        currentTable: table,
                        currentColumn: table.messageId,
                        referencedTable: $$AttachmentsTableReferences
                            ._messageIdTable(db),
                        referencedColumn: $$AttachmentsTableReferences
                            ._messageIdTable(db)
                            .messageId,
                      ) as T;
                    }

                    return state;
                  },
              getPrefetchedDataCallback: (items) async {
                return [];
              },
            );
          },
        ),
      );
}

typedef $$AttachmentsTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $AttachmentsTable,
      AttachmentRow,
      $$AttachmentsTableFilterComposer,
      $$AttachmentsTableOrderingComposer,
      $$AttachmentsTableAnnotationComposer,
      $$AttachmentsTableCreateCompanionBuilder,
      $$AttachmentsTableUpdateCompanionBuilder,
      (AttachmentRow, $$AttachmentsTableReferences),
      AttachmentRow,
      PrefetchHooks Function({bool messageId})
    >;
typedef $$TopicsTableCreateCompanionBuilder = TopicsCompanion Function({
  required String topicId,
  required String name,
  Value<String> origin,
  required String createdAt,
  Value<int> rowid,
});
typedef $$TopicsTableUpdateCompanionBuilder = TopicsCompanion Function({
  Value<String> topicId,
  Value<String> name,
  Value<String> origin,
  Value<String> createdAt,
  Value<int> rowid,
});

class $$TopicsTableFilterComposer
    extends Composer<_$AppDatabase, $TopicsTable> {
  $$TopicsTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get topicId => $composableBuilder(
    column: $table.topicId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get name => $composableBuilder(
    column: $table.name,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get origin => $composableBuilder(
    column: $table.origin,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnFilters(column),
  );
}

class $$TopicsTableOrderingComposer
    extends Composer<_$AppDatabase, $TopicsTable> {
  $$TopicsTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get topicId => $composableBuilder(
    column: $table.topicId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get name => $composableBuilder(
    column: $table.name,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get origin => $composableBuilder(
    column: $table.origin,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$TopicsTableAnnotationComposer
    extends Composer<_$AppDatabase, $TopicsTable> {
  $$TopicsTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get topicId =>
      $composableBuilder(column: $table.topicId, builder: (column) => column);

  GeneratedColumn<String> get name =>
      $composableBuilder(column: $table.name, builder: (column) => column);

  GeneratedColumn<String> get origin =>
      $composableBuilder(column: $table.origin, builder: (column) => column);

  GeneratedColumn<String> get createdAt =>
      $composableBuilder(column: $table.createdAt, builder: (column) => column);
}

class $$TopicsTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $TopicsTable,
          TopicRow,
          $$TopicsTableFilterComposer,
          $$TopicsTableOrderingComposer,
          $$TopicsTableAnnotationComposer,
          $$TopicsTableCreateCompanionBuilder,
          $$TopicsTableUpdateCompanionBuilder,
          (TopicRow, BaseReferences<_$AppDatabase, $TopicsTable, TopicRow>),
          TopicRow,
          PrefetchHooks Function()
        > {
  $$TopicsTableTableManager(_$AppDatabase db, $TopicsTable table)
    : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$TopicsTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$TopicsTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$TopicsTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<String> topicId = const Value.absent(),
                Value<String> name = const Value.absent(),
                Value<String> origin = const Value.absent(),
                Value<String> createdAt = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => TopicsCompanion(
                topicId: topicId,
                name: name,
                origin: origin,
                createdAt: createdAt,
                rowid: rowid,
              ),
          createCompanionCallback:
              ({
                required String topicId,
                required String name,
                Value<String> origin = const Value.absent(),
                required String createdAt,
                Value<int> rowid = const Value.absent(),
              }) => TopicsCompanion.insert(
                topicId: topicId,
                name: name,
                origin: origin,
                createdAt: createdAt,
                rowid: rowid,
              ),
          withReferenceMapper: (p0) => p0
              .map(
                (e) => (
                  e.readTable<$TopicsTable, TopicRow>(table),
                  BaseReferences<_$AppDatabase, $TopicsTable, TopicRow>(
                    db,
                    table,
                    e,
                  ),
                ),
              )
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$TopicsTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $TopicsTable,
      TopicRow,
      $$TopicsTableFilterComposer,
      $$TopicsTableOrderingComposer,
      $$TopicsTableAnnotationComposer,
      $$TopicsTableCreateCompanionBuilder,
      $$TopicsTableUpdateCompanionBuilder,
      (TopicRow, BaseReferences<_$AppDatabase, $TopicsTable, TopicRow>),
      TopicRow,
      PrefetchHooks Function()
    >;
typedef $$LibraryMetaTableCreateCompanionBuilder =
    LibraryMetaCompanion Function({
      required String key,
      required String value,
      Value<int> rowid,
    });
typedef $$LibraryMetaTableUpdateCompanionBuilder =
    LibraryMetaCompanion Function({
      Value<String> key,
      Value<String> value,
      Value<int> rowid,
    });

class $$LibraryMetaTableFilterComposer
    extends Composer<_$AppDatabase, $LibraryMetaTable> {
  $$LibraryMetaTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get key => $composableBuilder(
    column: $table.key,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get value => $composableBuilder(
    column: $table.value,
    builder: (column) => ColumnFilters(column),
  );
}

class $$LibraryMetaTableOrderingComposer
    extends Composer<_$AppDatabase, $LibraryMetaTable> {
  $$LibraryMetaTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get key => $composableBuilder(
    column: $table.key,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get value => $composableBuilder(
    column: $table.value,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$LibraryMetaTableAnnotationComposer
    extends Composer<_$AppDatabase, $LibraryMetaTable> {
  $$LibraryMetaTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get key =>
      $composableBuilder(column: $table.key, builder: (column) => column);

  GeneratedColumn<String> get value =>
      $composableBuilder(column: $table.value, builder: (column) => column);
}

class $$LibraryMetaTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $LibraryMetaTable,
          LibraryMetaRow,
          $$LibraryMetaTableFilterComposer,
          $$LibraryMetaTableOrderingComposer,
          $$LibraryMetaTableAnnotationComposer,
          $$LibraryMetaTableCreateCompanionBuilder,
          $$LibraryMetaTableUpdateCompanionBuilder,
          (
            LibraryMetaRow,
            BaseReferences<_$AppDatabase, $LibraryMetaTable, LibraryMetaRow>,
          ),
          LibraryMetaRow,
          PrefetchHooks Function()
        > {
  $$LibraryMetaTableTableManager(_$AppDatabase db, $LibraryMetaTable table)
    : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$LibraryMetaTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$LibraryMetaTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$LibraryMetaTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback: ({
            Value<String> key = const Value.absent(),
            Value<String> value = const Value.absent(),
            Value<int> rowid = const Value.absent(),
          }) => LibraryMetaCompanion(key: key, value: value, rowid: rowid),
          createCompanionCallback:
              ({
                required String key,
                required String value,
                Value<int> rowid = const Value.absent(),
              }) => LibraryMetaCompanion.insert(
                key: key,
                value: value,
                rowid: rowid,
              ),
          withReferenceMapper: (p0) => p0
              .map(
                (e) => (
                  e.readTable<$LibraryMetaTable, LibraryMetaRow>(table),
                  BaseReferences<
                    _$AppDatabase,
                    $LibraryMetaTable,
                    LibraryMetaRow
                  >(db, table, e),
                ),
              )
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$LibraryMetaTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $LibraryMetaTable,
      LibraryMetaRow,
      $$LibraryMetaTableFilterComposer,
      $$LibraryMetaTableOrderingComposer,
      $$LibraryMetaTableAnnotationComposer,
      $$LibraryMetaTableCreateCompanionBuilder,
      $$LibraryMetaTableUpdateCompanionBuilder,
      (
        LibraryMetaRow,
        BaseReferences<_$AppDatabase, $LibraryMetaTable, LibraryMetaRow>,
      ),
      LibraryMetaRow,
      PrefetchHooks Function()
    >;
typedef $$BackupRecordsTableCreateCompanionBuilder =
    BackupRecordsCompanion Function({
      required String backupId,
      required String fileName,
      Value<String?> filePath,
      required String createdAt,
      required int messageCount,
      required int attachmentCount,
      required int totalSizeBytes,
      required int manifestVersion,
      required int schemaVersion,
      required String result,
      Value<String?> failReason,
      Value<int> rowid,
    });
typedef $$BackupRecordsTableUpdateCompanionBuilder =
    BackupRecordsCompanion Function({
      Value<String> backupId,
      Value<String> fileName,
      Value<String?> filePath,
      Value<String> createdAt,
      Value<int> messageCount,
      Value<int> attachmentCount,
      Value<int> totalSizeBytes,
      Value<int> manifestVersion,
      Value<int> schemaVersion,
      Value<String> result,
      Value<String?> failReason,
      Value<int> rowid,
    });

class $$BackupRecordsTableFilterComposer
    extends Composer<_$AppDatabase, $BackupRecordsTable> {
  $$BackupRecordsTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get backupId => $composableBuilder(
    column: $table.backupId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get fileName => $composableBuilder(
    column: $table.fileName,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get filePath => $composableBuilder(
    column: $table.filePath,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get messageCount => $composableBuilder(
    column: $table.messageCount,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get attachmentCount => $composableBuilder(
    column: $table.attachmentCount,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get totalSizeBytes => $composableBuilder(
    column: $table.totalSizeBytes,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get manifestVersion => $composableBuilder(
    column: $table.manifestVersion,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<int> get schemaVersion => $composableBuilder(
    column: $table.schemaVersion,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get result => $composableBuilder(
    column: $table.result,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get failReason => $composableBuilder(
    column: $table.failReason,
    builder: (column) => ColumnFilters(column),
  );
}

class $$BackupRecordsTableOrderingComposer
    extends Composer<_$AppDatabase, $BackupRecordsTable> {
  $$BackupRecordsTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get backupId => $composableBuilder(
    column: $table.backupId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get fileName => $composableBuilder(
    column: $table.fileName,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get filePath => $composableBuilder(
    column: $table.filePath,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get createdAt => $composableBuilder(
    column: $table.createdAt,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get messageCount => $composableBuilder(
    column: $table.messageCount,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get attachmentCount => $composableBuilder(
    column: $table.attachmentCount,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get totalSizeBytes => $composableBuilder(
    column: $table.totalSizeBytes,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get manifestVersion => $composableBuilder(
    column: $table.manifestVersion,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<int> get schemaVersion => $composableBuilder(
    column: $table.schemaVersion,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get result => $composableBuilder(
    column: $table.result,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get failReason => $composableBuilder(
    column: $table.failReason,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$BackupRecordsTableAnnotationComposer
    extends Composer<_$AppDatabase, $BackupRecordsTable> {
  $$BackupRecordsTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get backupId =>
      $composableBuilder(column: $table.backupId, builder: (column) => column);

  GeneratedColumn<String> get fileName =>
      $composableBuilder(column: $table.fileName, builder: (column) => column);

  GeneratedColumn<String> get filePath =>
      $composableBuilder(column: $table.filePath, builder: (column) => column);

  GeneratedColumn<String> get createdAt =>
      $composableBuilder(column: $table.createdAt, builder: (column) => column);

  GeneratedColumn<int> get messageCount => $composableBuilder(
    column: $table.messageCount,
    builder: (column) => column,
  );

  GeneratedColumn<int> get attachmentCount => $composableBuilder(
    column: $table.attachmentCount,
    builder: (column) => column,
  );

  GeneratedColumn<int> get totalSizeBytes => $composableBuilder(
    column: $table.totalSizeBytes,
    builder: (column) => column,
  );

  GeneratedColumn<int> get manifestVersion => $composableBuilder(
    column: $table.manifestVersion,
    builder: (column) => column,
  );

  GeneratedColumn<int> get schemaVersion => $composableBuilder(
    column: $table.schemaVersion,
    builder: (column) => column,
  );

  GeneratedColumn<String> get result =>
      $composableBuilder(column: $table.result, builder: (column) => column);

  GeneratedColumn<String> get failReason => $composableBuilder(
    column: $table.failReason,
    builder: (column) => column,
  );
}

class $$BackupRecordsTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $BackupRecordsTable,
          BackupRecordRow,
          $$BackupRecordsTableFilterComposer,
          $$BackupRecordsTableOrderingComposer,
          $$BackupRecordsTableAnnotationComposer,
          $$BackupRecordsTableCreateCompanionBuilder,
          $$BackupRecordsTableUpdateCompanionBuilder,
          (
            BackupRecordRow,
            BaseReferences<_$AppDatabase, $BackupRecordsTable, BackupRecordRow>,
          ),
          BackupRecordRow,
          PrefetchHooks Function()
        > {
  $$BackupRecordsTableTableManager(_$AppDatabase db, $BackupRecordsTable table)
    : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$BackupRecordsTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$BackupRecordsTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$BackupRecordsTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<String> backupId = const Value.absent(),
                Value<String> fileName = const Value.absent(),
                Value<String?> filePath = const Value.absent(),
                Value<String> createdAt = const Value.absent(),
                Value<int> messageCount = const Value.absent(),
                Value<int> attachmentCount = const Value.absent(),
                Value<int> totalSizeBytes = const Value.absent(),
                Value<int> manifestVersion = const Value.absent(),
                Value<int> schemaVersion = const Value.absent(),
                Value<String> result = const Value.absent(),
                Value<String?> failReason = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => BackupRecordsCompanion(
                backupId: backupId,
                fileName: fileName,
                filePath: filePath,
                createdAt: createdAt,
                messageCount: messageCount,
                attachmentCount: attachmentCount,
                totalSizeBytes: totalSizeBytes,
                manifestVersion: manifestVersion,
                schemaVersion: schemaVersion,
                result: result,
                failReason: failReason,
                rowid: rowid,
              ),
          createCompanionCallback:
              ({
                required String backupId,
                required String fileName,
                Value<String?> filePath = const Value.absent(),
                required String createdAt,
                required int messageCount,
                required int attachmentCount,
                required int totalSizeBytes,
                required int manifestVersion,
                required int schemaVersion,
                required String result,
                Value<String?> failReason = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => BackupRecordsCompanion.insert(
                backupId: backupId,
                fileName: fileName,
                filePath: filePath,
                createdAt: createdAt,
                messageCount: messageCount,
                attachmentCount: attachmentCount,
                totalSizeBytes: totalSizeBytes,
                manifestVersion: manifestVersion,
                schemaVersion: schemaVersion,
                result: result,
                failReason: failReason,
                rowid: rowid,
              ),
          withReferenceMapper: (p0) => p0
              .map(
                (e) => (
                  e.readTable<$BackupRecordsTable, BackupRecordRow>(table),
                  BaseReferences<
                    _$AppDatabase,
                    $BackupRecordsTable,
                    BackupRecordRow
                  >(db, table, e),
                ),
              )
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$BackupRecordsTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $BackupRecordsTable,
      BackupRecordRow,
      $$BackupRecordsTableFilterComposer,
      $$BackupRecordsTableOrderingComposer,
      $$BackupRecordsTableAnnotationComposer,
      $$BackupRecordsTableCreateCompanionBuilder,
      $$BackupRecordsTableUpdateCompanionBuilder,
      (
        BackupRecordRow,
        BaseReferences<_$AppDatabase, $BackupRecordsTable, BackupRecordRow>,
      ),
      BackupRecordRow,
      PrefetchHooks Function()
    >;
typedef $$RestoreRecordsTableCreateCompanionBuilder =
    RestoreRecordsCompanion Function({
      required String restoreId,
      Value<String?> backupId,
      required String sourcePath,
      required String targetRoot,
      Value<String?> conflictMode,
      required String restoredAt,
      required String result,
      Value<String?> failReason,
      Value<int> rowid,
    });
typedef $$RestoreRecordsTableUpdateCompanionBuilder =
    RestoreRecordsCompanion Function({
      Value<String> restoreId,
      Value<String?> backupId,
      Value<String> sourcePath,
      Value<String> targetRoot,
      Value<String?> conflictMode,
      Value<String> restoredAt,
      Value<String> result,
      Value<String?> failReason,
      Value<int> rowid,
    });

class $$RestoreRecordsTableFilterComposer
    extends Composer<_$AppDatabase, $RestoreRecordsTable> {
  $$RestoreRecordsTableFilterComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnFilters<String> get restoreId => $composableBuilder(
    column: $table.restoreId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get backupId => $composableBuilder(
    column: $table.backupId,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get sourcePath => $composableBuilder(
    column: $table.sourcePath,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get targetRoot => $composableBuilder(
    column: $table.targetRoot,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get conflictMode => $composableBuilder(
    column: $table.conflictMode,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get restoredAt => $composableBuilder(
    column: $table.restoredAt,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get result => $composableBuilder(
    column: $table.result,
    builder: (column) => ColumnFilters(column),
  );

  ColumnFilters<String> get failReason => $composableBuilder(
    column: $table.failReason,
    builder: (column) => ColumnFilters(column),
  );
}

class $$RestoreRecordsTableOrderingComposer
    extends Composer<_$AppDatabase, $RestoreRecordsTable> {
  $$RestoreRecordsTableOrderingComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  ColumnOrderings<String> get restoreId => $composableBuilder(
    column: $table.restoreId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get backupId => $composableBuilder(
    column: $table.backupId,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get sourcePath => $composableBuilder(
    column: $table.sourcePath,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get targetRoot => $composableBuilder(
    column: $table.targetRoot,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get conflictMode => $composableBuilder(
    column: $table.conflictMode,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get restoredAt => $composableBuilder(
    column: $table.restoredAt,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get result => $composableBuilder(
    column: $table.result,
    builder: (column) => ColumnOrderings(column),
  );

  ColumnOrderings<String> get failReason => $composableBuilder(
    column: $table.failReason,
    builder: (column) => ColumnOrderings(column),
  );
}

class $$RestoreRecordsTableAnnotationComposer
    extends Composer<_$AppDatabase, $RestoreRecordsTable> {
  $$RestoreRecordsTableAnnotationComposer({
    required super.$db,
    required super.$table,
    super.joinBuilder,
    super.$addJoinBuilderToRootComposer,
    super.$removeJoinBuilderFromRootComposer,
  });
  GeneratedColumn<String> get restoreId =>
      $composableBuilder(column: $table.restoreId, builder: (column) => column);

  GeneratedColumn<String> get backupId =>
      $composableBuilder(column: $table.backupId, builder: (column) => column);

  GeneratedColumn<String> get sourcePath => $composableBuilder(
    column: $table.sourcePath,
    builder: (column) => column,
  );

  GeneratedColumn<String> get targetRoot => $composableBuilder(
    column: $table.targetRoot,
    builder: (column) => column,
  );

  GeneratedColumn<String> get conflictMode => $composableBuilder(
    column: $table.conflictMode,
    builder: (column) => column,
  );

  GeneratedColumn<String> get restoredAt => $composableBuilder(
    column: $table.restoredAt,
    builder: (column) => column,
  );

  GeneratedColumn<String> get result =>
      $composableBuilder(column: $table.result, builder: (column) => column);

  GeneratedColumn<String> get failReason => $composableBuilder(
    column: $table.failReason,
    builder: (column) => column,
  );
}

class $$RestoreRecordsTableTableManager
    extends
        RootTableManager<
          _$AppDatabase,
          $RestoreRecordsTable,
          RestoreRecordRow,
          $$RestoreRecordsTableFilterComposer,
          $$RestoreRecordsTableOrderingComposer,
          $$RestoreRecordsTableAnnotationComposer,
          $$RestoreRecordsTableCreateCompanionBuilder,
          $$RestoreRecordsTableUpdateCompanionBuilder,
          (
            RestoreRecordRow,
            BaseReferences<
              _$AppDatabase,
              $RestoreRecordsTable,
              RestoreRecordRow
            >,
          ),
          RestoreRecordRow,
          PrefetchHooks Function()
        > {
  $$RestoreRecordsTableTableManager(
    _$AppDatabase db,
    $RestoreRecordsTable table,
  ) : super(
        TableManagerState(
          db: db,
          table: table,
          createFilteringComposer: () =>
              $$RestoreRecordsTableFilterComposer($db: db, $table: table),
          createOrderingComposer: () =>
              $$RestoreRecordsTableOrderingComposer($db: db, $table: table),
          createComputedFieldComposer: () =>
              $$RestoreRecordsTableAnnotationComposer($db: db, $table: table),
          updateCompanionCallback:
              ({
                Value<String> restoreId = const Value.absent(),
                Value<String?> backupId = const Value.absent(),
                Value<String> sourcePath = const Value.absent(),
                Value<String> targetRoot = const Value.absent(),
                Value<String?> conflictMode = const Value.absent(),
                Value<String> restoredAt = const Value.absent(),
                Value<String> result = const Value.absent(),
                Value<String?> failReason = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => RestoreRecordsCompanion(
                restoreId: restoreId,
                backupId: backupId,
                sourcePath: sourcePath,
                targetRoot: targetRoot,
                conflictMode: conflictMode,
                restoredAt: restoredAt,
                result: result,
                failReason: failReason,
                rowid: rowid,
              ),
          createCompanionCallback:
              ({
                required String restoreId,
                Value<String?> backupId = const Value.absent(),
                required String sourcePath,
                required String targetRoot,
                Value<String?> conflictMode = const Value.absent(),
                required String restoredAt,
                required String result,
                Value<String?> failReason = const Value.absent(),
                Value<int> rowid = const Value.absent(),
              }) => RestoreRecordsCompanion.insert(
                restoreId: restoreId,
                backupId: backupId,
                sourcePath: sourcePath,
                targetRoot: targetRoot,
                conflictMode: conflictMode,
                restoredAt: restoredAt,
                result: result,
                failReason: failReason,
                rowid: rowid,
              ),
          withReferenceMapper: (p0) => p0
              .map(
                (e) => (
                  e.readTable<$RestoreRecordsTable, RestoreRecordRow>(table),
                  BaseReferences<
                    _$AppDatabase,
                    $RestoreRecordsTable,
                    RestoreRecordRow
                  >(db, table, e),
                ),
              )
              .toList(),
          prefetchHooksCallback: null,
        ),
      );
}

typedef $$RestoreRecordsTableProcessedTableManager =
    ProcessedTableManager<
      _$AppDatabase,
      $RestoreRecordsTable,
      RestoreRecordRow,
      $$RestoreRecordsTableFilterComposer,
      $$RestoreRecordsTableOrderingComposer,
      $$RestoreRecordsTableAnnotationComposer,
      $$RestoreRecordsTableCreateCompanionBuilder,
      $$RestoreRecordsTableUpdateCompanionBuilder,
      (
        RestoreRecordRow,
        BaseReferences<_$AppDatabase, $RestoreRecordsTable, RestoreRecordRow>,
      ),
      RestoreRecordRow,
      PrefetchHooks Function()
    >;

class $AppDatabaseManager {
  final _$AppDatabase _db;
  $AppDatabaseManager(this._db);
  $$MessagesTableTableManager get messages =>
      $$MessagesTableTableManager(_db, _db.messages);
  $$AttachmentsTableTableManager get attachments =>
      $$AttachmentsTableTableManager(_db, _db.attachments);
  $$TopicsTableTableManager get topics =>
      $$TopicsTableTableManager(_db, _db.topics);
  $$LibraryMetaTableTableManager get libraryMeta =>
      $$LibraryMetaTableTableManager(_db, _db.libraryMeta);
  $$BackupRecordsTableTableManager get backupRecords =>
      $$BackupRecordsTableTableManager(_db, _db.backupRecords);
  $$RestoreRecordsTableTableManager get restoreRecords =>
      $$RestoreRecordsTableTableManager(_db, _db.restoreRecords);
}
