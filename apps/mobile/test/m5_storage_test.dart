import 'dart:convert';
import 'dart:io';

import 'package:archive/archive.dart';
import 'package:crypto/crypto.dart';
import 'package:drift/drift.dart';
import 'package:drift/native.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:message_organizer/core/database/app_database.dart';
import 'package:message_organizer/features/library/data/backup_service.dart';
import 'package:message_organizer/features/library/data/message_repository.dart';
import 'package:message_organizer/features/library/data/restore_service.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('M5 附件字段与设置', () {
    late AppDatabase db;

    setUp(() {
      db = AppDatabase.forTesting(NativeDatabase.memory());
    });

    tearDown(() async {
      await db.close();
    });

    test('自动下载默认开启，关闭后读取为 false', () async {
      final repository = MessageRepository(db);
      expect(await repository.isAutoDownloadEnabled(), isTrue);
      await repository.setAutoDownload(false);
      expect(await repository.isAutoDownloadEnabled(), isFalse);
    });

    test('软删除附件仍算待下载，已清理附件不再下载', () async {
      final repository = MessageRepository(db);
      await db.into(db.messages).insert(
            MessagesCompanion.insert(
              messageId: 'm1',
              seqNo: 1,
              source: 'wechat',
              type: 'file',
              occurredAt: DateTime.now().toUtc().toIso8601String(),
              createdAt: DateTime.now().toUtc().toIso8601String(),
            ),
          );
      await db.into(db.attachments).insert(
            AttachmentsCompanion.insert(
              attachmentId: 'a1',
              messageId: 'm1',
              fileName: 'report.pdf',
              mimeType: 'application/pdf',
              fileSize: 10,
              localPath: '',
              checksum: 'x' * 64,
              attachmentType: 'document',
              cloudExpiresAt: Value(
                DateTime.now()
                    .add(const Duration(days: 2))
                    .toUtc()
                    .toIso8601String(),
              ),
              purgeState: const Value('soft_deleted'),
              createdAt: DateTime.now().toUtc().toIso8601String(),
            ),
          );

      expect(await repository.pendingAttachments(), hasLength(1));
      await repository.markAttachmentPurged('a1');
      expect(await repository.pendingAttachments(), isEmpty);
      final row = await repository.getAttachment('a1');
      expect(row?.purgeState, 'purged');
    });
  });

  test('备份清单 JSON 能完整往返', () {
    final manifest = BackupManifest(
      formatVersion: 1,
      schemaVersion: 2,
      libraryId: 'lib-1',
      createdAt: '2026-12-05T10:00:00Z',
      appVersion: '0.1.0',
      messageCount: 8,
      attachmentCount: 2,
      totalSizeBytes: 4096,
      checksums: const {'library.db': 'abc'},
    );
    final restored = BackupManifest.fromJson(manifest.toJson());
    expect(restored.libraryId, 'lib-1');
    expect(restored.messageCount, 8);
    expect(restored.checksums['library.db'], 'abc');
  });

  group('备份文件校验', () {
    const service = RestoreService();
    final databaseBytes = <int>[
      ...utf8.encode('SQLite format 3'),
      0,
      ...List<int>.filled(32, 1),
    ];

    List<int> buildZip(Map<String, List<int>> files) {
      final archive = Archive();
      for (final entry in files.entries) {
        archive.addFile(
          ArchiveFile(entry.key, entry.value.length, entry.value),
        );
      }
      return ZipEncoder().encode(archive)!;
    }

    Map<String, List<int>> validFiles() {
      final files = <String, List<int>>{
        'library.db': databaseBytes,
        'attachments/a1_report.pdf': utf8.encode('pdf'),
      };
      final checksums = <String, String>{
        'library.db': sha256.convert(databaseBytes).toString(),
        'attachments/a1_report.pdf':
            sha256.convert(utf8.encode('pdf')).toString(),
      };
      files['manifest.json'] = utf8.encode(
        jsonEncode(
          BackupManifest(
            formatVersion: 1,
            schemaVersion: 2,
            libraryId: 'lib-1',
            createdAt: '2026-12-05T10:00:00Z',
            appVersion: '0.1.0',
            messageCount: 1,
            attachmentCount: 1,
            totalSizeBytes: 64,
            checksums: checksums,
          ).toJson(),
        ),
      );
      return files;
    }

    test('校验通过并提取附件', () async {
      final dir = await Directory.systemTemp.createTemp('mo_backup_test_');
      final file = File('${dir.path}/ok.mobak');
      await file.writeAsBytes(buildZip(validFiles()));

      final bundle = await service.inspect(file.path);
      expect(bundle.manifest.libraryId, 'lib-1');
      expect(bundle.attachments, hasLength(1));
      await dir.delete(recursive: true);
    });

    test('文件被篡改时拒绝恢复', () async {
      final files = validFiles();
      files['attachments/a1_report.pdf'] = utf8.encode('hacked');
      final dir = await Directory.systemTemp.createTemp('mo_backup_test_');
      final file = File('${dir.path}/bad.mobak');
      await file.writeAsBytes(buildZip(files));

      // 先断言异常，再清理临时目录。
      //
      // 注意：expect(() => future, throwsA(...)) 只把同步调用包进了 matcher，
      // 返回的 Future 并没有被 await，目录删除时压缩包仍被读取流占用，
      // Windows 会报“另一个程序正在使用此文件”。这里改成显式 await，
      // 保证异常抛出、文件句柄释放之后再删除。
      // 平台差异：同样的用例在 Linux 上能通过，因为 Linux 允许删除正在读的文件。
      await expectLater(
        service.inspect(file.path),
        throwsA(isA<BackupException>()),
      );
      await dir.delete(recursive: true);
    });
  });
}
