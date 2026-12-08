import 'package:flutter_test/flutter_test.dart';
import 'package:message_organizer/features/library/data/sync_models.dart';

/// 服务端同步响应解析测试。
///
/// 后端字段改名或时间格式变化时，这里会第一时间失败，
/// 而不是等到手机上同步完却什么都不显示。
void main() {
  test('解析一页同步消息与游标', () {
    final page = SyncPage.fromJson({
      'messages': [
        {
          'message_id': '11111111-1111-4111-8111-111111111111',
          'wechat_msg_id': 'wx-1',
          'msg_type': 1,
          'body': '27 英寸那款降了 200 元',
          'voice_transcript': null,
          'occurred_at': '2026-12-03T02:30:00+00:00',
          'created_at': '2026-12-03T02:30:01+00:00',
          'updated_at': '2026-12-03T02:30:02+00:00',
          'sort_state': 'review',
          'decision': null,
          'topic_id': null,
          'topic_name': null,
          'ai_confidence': 0.62,
          'suggested_topic_id': '22222222-2222-4222-8222-222222222222',
          'suggested_topic_name': '显示器选购',
          'suggestion_reason': '缺少型号',
          'review_entered_at': '2026-12-03T02:31:00+00:00',
          'review_resolved_at': null,
          'attachments': [
            {
              'attachment_id': '33333333-3333-4333-8333-333333333333',
              'file_name': '参数.pdf',
              'mime_type': 'application/pdf',
              'file_size': 2048,
              'attachment_type': 'document',
              'expires_at': '2026-12-17T02:30:00+00:00',
              'purge_state': 'active',
            },
          ],
        },
      ],
      'topics': [
        {
          'topic_id': '22222222-2222-4222-8222-222222222222',
          'name': '显示器选购',
          'origin': 'ai',
          'created_at': '2026-12-01T00:00:00+00:00',
        },
      ],
      'next_since': '2026-12-03T02:30:02+00:00',
      'next_after_id': '11111111-1111-4111-8111-111111111111',
      'has_more': false,
      'server_time': '2026-12-03T02:31:00+00:00',
    });

    expect(page.messages.length, 1);
    expect(page.messages.first.sortState, 'review');
    expect(page.messages.first.suggestedTopicName, '显示器选购');
    expect(page.messages.first.attachments.single.fileName, '参数.pdf');
    expect(page.messages.first.localType, 'file');
    expect(page.nextSince, DateTime.utc(2026, 12, 3, 2, 30, 2));
    expect(page.nextAfterId, '11111111-1111-4111-8111-111111111111');
    expect(page.hasMore, isFalse);
    expect(page.topics.single.origin, 'ai');
  });
}
