import 'dart:io';

import 'package:drift/drift.dart';
import 'package:drift/native.dart';

import 'library_location.dart';

part 'app_database.g.dart';

/// 本机消息表。
///
/// 设计原则：设备端的 SQLite 才是“本机资料”的唯一主库。
/// 云端只保存微信消息中转副本与本机判定标记，不保存本机新增的正文与附件。
///
/// 时间字段用 TEXT 存 ISO8601（例如 2026-12-03T10:20:30.000Z）：
/// SQLite 没有原生日期类型；ISO8601 的字符串字典序恰好等于时间顺序，
/// 所以 ORDER BY occurred_at 可以直接得到正确的时间排序。
@DataClassName('MessageRow')
@TableIndex(name: 'idx_msg_time', columns: {#occurredAt})
@TableIndex(name: 'idx_msg_topic', columns: {#topicId})
@TableIndex(name: 'idx_msg_review', columns: {#sortState})
class Messages extends Table {
  TextColumn get messageId => text()();

  /// 本地自增序号。迁移资料库目录时 rowid 可能变化，业务排序不能依赖 rowid。
  /// 同一时间戳有多条消息时，用它做稳定兜底排序。
  IntColumn get seqNo => integer()();

  /// local：App 内新增；wechat：从服务端同步下来的微信消息。
  TextColumn get source => text()();

  /// text / link / image / file / video / wechat_voice / wechat_test。
  TextColumn get type => text()();

  TextColumn get body => text().nullable()();
  TextColumn get voiceTranscript => text().nullable()();

  /// 消息在微信里发生的时间（UTC ISO8601）。
  TextColumn get occurredAt => text()();
  TextColumn get createdAt => text()();

  TextColumn get topicId => text().nullable()();

  /// pending_ai / auto_sorted / manual_sorted / review / ignored。
  TextColumn get sortState => text().withDefault(const Constant('pending_ai'))();

  /// accept / reselect / new_topic / ignore；NULL 表示用户还没处理。
  TextColumn get decision => text().nullable()();

  RealColumn get aiConfidence => real().nullable()();
  TextColumn get suggestedTopicId => text().nullable()();
  TextColumn get suggestionReason => text().nullable()();
  TextColumn get reviewEnteredAt => text().nullable()();
  TextColumn get reviewResolvedAt => text().nullable()();

  /// 微信消息 ID。唯一约束由同步仓库在写入时按 ID 去重保证。
  TextColumn get wechatMsgId => text().nullable()();

  /// 附件是否已经保存到本机。M4 同步只保存元数据，真正的下载在 M5。
  BoolColumn get attachmentSaved =>
      boolean().withDefault(const Constant(false))();

  @override
  Set<Column> get primaryKey => {messageId};

  @override
  String get tableName => 'messages';
}

/// 附件表。
///
/// 文件本体放文件系统，数据库只保存路径、大小与校验值。
/// 把大文件塞进 SQLite 会让备份、迁移和查询都变慢。
@DataClassName('AttachmentRow')
@TableIndex(name: 'idx_att_msg', columns: {#messageId})
class Attachments extends Table {
  TextColumn get attachmentId => text()();
  TextColumn get messageId =>
      text().references(Messages, #messageId, onDelete: KeyAction.cascade)();

  TextColumn get fileName => text()();
  TextColumn get mimeType => text()();
  IntColumn get fileSize => integer()();

  /// 空字符串表示这是微信附件，还没下载到本机（M5 下载后填充）。
  TextColumn get localPath => text()();

  TextColumn get checksum => text()();
  TextColumn get attachmentType => text()();

  /// 云端保留截止时间（UTC ISO8601）。
  ///
  /// 本机新增附件不上云，这里为空；微信来源附件由同步接口下发。
  /// 空值表示“没有云端过期概念”，不能当成已经过期。
  TextColumn get cloudExpiresAt => text().nullable()();

  /// 云端清理状态：active / soft_deleted / purged。
  ///
  /// 本机附件恒为 active；微信附件由服务端同步更新。
  /// 已下载到本机的文件即使云端 purged 也仍然可读，界面按 localPath 判断。
  TextColumn get purgeState => text().withDefault(const Constant('active'))();

  TextColumn get createdAt => text()();

  @override
  Set<Column> get primaryKey => {attachmentId};
}

/// 本机分类。
///
/// 与云端 topics 同名但相互独立：本机新增内容只能用本机分类；
/// 微信消息改选分类时会确保服务端也有同名分类，避免两边显示不一致。
@DataClassName('TopicRow')
class Topics extends Table {
  TextColumn get topicId => text()();
  TextColumn get name => text()();
  TextColumn get origin => text().withDefault(const Constant('manual'))();
  TextColumn get createdAt => text()();

  @override
  Set<Column> get primaryKey => {topicId};

  @override
  String get tableName => 'topics';
}

/// 备份记录（仅存设备端，不上云）。
///
/// 每次用户点“备份到本地文件”都写一行：成功记下文件位置与大小，
/// 失败也记一行并保存原因，方便用户回看“上次为什么没备份成功”。
@DataClassName('BackupRecordRow')
@TableIndex(name: 'idx_backup_time', columns: {#createdAt})
class BackupRecords extends Table {
  TextColumn get backupId => text()();
  TextColumn get fileName => text()();
  TextColumn get filePath => text().nullable()();
  TextColumn get createdAt => text()();
  IntColumn get messageCount => integer()();
  IntColumn get attachmentCount => integer()();
  IntColumn get totalSizeBytes => integer()();
  IntColumn get manifestVersion => integer()();
  IntColumn get schemaVersion => integer()();

  /// success / failed。
  TextColumn get result => text()();
  TextColumn get failReason => text().nullable()();

  @override
  Set<Column> get primaryKey => {backupId};

  @override
  String get tableName => 'backup_records';
}

/// 恢复记录（仅存设备端，不上云）。
///
/// 恢复可能把用户当前库覆盖掉，属于高风险操作。
/// 记录“从哪个文件、恢复到哪个目录、用了覆盖还是合并”，
/// 出问题时可以追溯到底执行过什么。
@DataClassName('RestoreRecordRow')
@TableIndex(name: 'idx_restore_time', columns: {#restoredAt})
class RestoreRecords extends Table {
  TextColumn get restoreId => text()();
  TextColumn get backupId => text().nullable()();
  TextColumn get sourcePath => text()();
  TextColumn get targetRoot => text()();

  /// overwrite / merge；空表示目标库原本为空，不需要冲突处理。
  TextColumn get conflictMode => text().nullable()();
  TextColumn get restoredAt => text()();
  TextColumn get result => text()();
  TextColumn get failReason => text().nullable()();

  @override
  Set<Column> get primaryKey => {restoreId};

  @override
  String get tableName => 'restore_records';
}

/// 资料库元信息，例如 schema_version、同步游标、离线决定队列。
@DataClassName('LibraryMetaRow')
class LibraryMeta extends Table {
  TextColumn get key => text()();
  TextColumn get value => text()();

  @override
  Set<Column> get primaryKey => {key};

  @override
  String get tableName => 'library_meta';
}

/// 本机数据库。
///
/// 为什么用 Drift：
/// - 它是一个类型安全的 SQLite 封装，查询写错字段编译期就能发现；
/// - 支持响应式查询（watch），新消息写入后列表自动刷新；
/// - 支持事务，新增消息与附件要么一起成功、要么一起失败。
///
/// 同类方案还有 sqflite（更底层，手写 SQL 字符串）、Isar / ObjectBox（对象数据库，
/// 但不是 SQL，迁移与面试展示不如 SQLite 通用）。公司里 Flutter 本地库最常见的是
/// sqflite 与 Drift；需要复杂查询和类型安全时 Drift 更合适。
@DriftDatabase(
  tables: [
    Messages,
    Attachments,
    Topics,
    LibraryMeta,
    BackupRecords,
    RestoreRecords,
  ],
)
class AppDatabase extends _$AppDatabase {
  /// 正式运行时使用全局资料库位置。
  ///
  /// 迁移资料库目录时传入新的路径创建临时连接，用于校验目标文件。
  AppDatabase({String? rootPath}) : super(_openConnection(rootPath));

  /// 测试时可以传入内存数据库，避免污染真实资料库。
  AppDatabase.forTesting(super.executor);

  /// 直接打开一个指定路径的数据库文件，用于读取备份包里的 library.db。
  AppDatabase.atFile(File file) : super(NativeDatabase(file));

  @override
  int get schemaVersion => 2;

  @override
  MigrationStrategy get migration => MigrationStrategy(
        onCreate: (m) async {
          await m.createAll();
          await _createIndexes();
        },
        onUpgrade: (m, from, to) async {
          // v1 → v2：M5 增加云端附件过期信息、备份记录、恢复记录。
          if (from < 2) {
            await m.addColumn(attachments, attachments.cloudExpiresAt);
            await m.addColumn(attachments, attachments.purgeState);
            await m.createTable(backupRecords);
            await m.createTable(restoreRecords);
            await _createIndexes();
          }
        },
        beforeOpen: (details) async {
          // SQLite 默认不强制外键；打开后删除消息时附件会自动级联删除。
          await customStatement('PRAGMA foreign_keys = ON');
        },
      );

  /// 创建设备端索引。
  ///
  /// 索引在 onCreate 与 onUpgrade 都会调用，所以统一用 IF NOT EXISTS，
  /// 保证重复执行不会报“索引已存在”。
  Future<void> _createIndexes() async {
    await customStatement(
      'CREATE INDEX IF NOT EXISTS idx_msg_review_open '
      'ON messages (sort_state, occurred_at) '
      "WHERE sort_state = 'review'",
    );
    await customStatement(
      'CREATE INDEX IF NOT EXISTS idx_msg_sync '
      'ON messages (occurred_at) WHERE source = \'wechat\'',
    );
    await customStatement(
      'CREATE UNIQUE INDEX IF NOT EXISTS uq_local_topic_name '
      'ON topics (lower(name))',
    );
    await customStatement(
      'CREATE UNIQUE INDEX IF NOT EXISTS uq_msg_wechat '
      'ON messages (wechat_msg_id) WHERE wechat_msg_id IS NOT NULL',
    );
    await customStatement(
      'CREATE INDEX IF NOT EXISTS idx_backup_time '
      'ON backup_records (created_at DESC)',
    );
    await customStatement(
      'CREATE INDEX IF NOT EXISTS idx_restore_time '
      'ON restore_records (restored_at DESC)',
    );
  }
}

/// 打开数据库文件。
///
/// Android 上默认位于 App 私有文档目录
/// （/data/user/0/<包名>/app_flutter/message_organizer）。
/// 用户可以在“本地存储”里把它迁移到应用专属外部目录。
LazyDatabase _openConnection([String? rootPath]) {
  return LazyDatabase(() async {
    final folder = Directory(rootPath ?? LibraryLocation.rootPath);
    await folder.create(recursive: true);
    final file = File('${folder.path}/${LibraryLocation.databaseFileName}');
    // createInBackground 把数据库读写放到后台线程，
    // 避免大查询阻塞界面动画。
    return NativeDatabase.createInBackground(file);
  });
}
