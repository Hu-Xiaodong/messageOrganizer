import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:message_organizer/core/database/app_database.dart';
import 'package:message_organizer/features/inbox/message_detail_page.dart';
import 'package:message_organizer/features/inbox/message_tile.dart';
import 'package:message_organizer/features/library/library_providers.dart';

/// 长消息折叠与详情页的测试。
///
/// 需求：列表里超长消息只显示两行，点进去看全文。
/// 这里把两条规则钉住：
/// 1. 折叠判断的阈值（短消息不折叠、长消息折叠）；
/// 2. 折叠时出现“全文”入口，点击能进入详情页看到完整正文。
void main() {
  const topic = TopicRow(
    topicId: 'topic-work',
    name: '工作',
    origin: 'manual',
    createdAt: '2026-12-01T00:00:00.000Z',
  );

  MessageView viewWith(String body, {String? transcript}) {
    return MessageView(
      message: MessageRow(
        messageId: 'm-${body.hashCode}',
        seqNo: 1,
        source: 'wechat',
        type: 'wechat_text',
        body: body,
        voiceTranscript: transcript,
        occurredAt: '2026-12-07T02:32:00.000Z',
        createdAt: '2026-12-07T02:32:00.000Z',
        topicId: 'topic-work',
        sortState: 'sorted',
        decision: 'auto',
        aiConfidence: 0.9,
        suggestedTopicId: null,
        suggestionReason: null,
        reviewEnteredAt: null,
        reviewResolvedAt: null,
        wechatMsgId: 'wx-1',
        attachmentSaved: true,
      ),
      attachments: const [],
      topic: topic,
      suggestedTopic: null,
    );
  }

  group('折叠判断', () {
    test('短消息不折叠', () {
      expect(viewWith('明天开周会').hasMoreThanTwoLines, isFalse);
    });

    test('字符数超过阈值要折叠', () {
      final long = '这是一条很长的消息' * 8; // 80 个字符
      expect(viewWith(long).hasMoreThanTwoLines, isTrue);
    });

    test('三行以上显式换行要折叠', () {
      expect(viewWith('第一行\n第二行\n第三行').hasMoreThanTwoLines, isTrue);
    });

    test('两行短句不折叠', () {
      expect(viewWith('好的\n收到').hasMoreThanTwoLines, isFalse);
    });

    test('空正文不折叠', () {
      expect(viewWith('').hasMoreThanTwoLines, isFalse);
    });

    test('语音只有转写文本时，按转写文本判断', () {
      final long = '这是一段很长的语音转写内容' * 6;
      expect(
        viewWith('', transcript: long).hasMoreThanTwoLines,
        isTrue,
      );
    });
  });

  testWidgets('超长消息只显示两行，并提供“全文”入口', (tester) async {
    final long = '这是很长的一条消息内容，用来验证列表里不会把整段文字都摊开显示。' * 6;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: MessageTile(
            view: viewWith(long),
            topics: const [topic],
            onOpenDetail: () {},
          ),
        ),
      ),
    );

    final text = tester.widget<Text>(find.text(long));
    expect(text.maxLines, 2);
    expect(find.text('全文'), findsOneWidget);
  });

  testWidgets('点击“全文”进入详情页，能看到完整正文', (tester) async {
    final long = '这是很长的一条消息内容，用来验证详情页里能读完。' * 8;
    var opened = false;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: MessageTile(
            view: viewWith(long),
            topics: const [topic],
            onOpenDetail: () => opened = true,
          ),
        ),
      ),
    );

    await tester.tap(find.text('全文'));
    await tester.pump();

    // 列表里的回调被触发（真实页面会用它在导航栈上推入详情页）。
    expect(opened, isTrue);
  });

  testWidgets('详情页展示完整正文，且正文可选中复制', (tester) async {
    final long = '这是很长的一条消息内容，用来验证详情页里能读完。' * 8;
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(home: MessageDetailPage(view: viewWith(long))),
      ),
    );
    await tester.pump();

    // 详情页的正文用 SelectableText，不做任何行数限制。
    final selectable = tester.widget<SelectableText>(
      find.byType(SelectableText),
    );
    expect(selectable.data, long);
    expect(find.text('消息详情'), findsOneWidget);
    // 元信息里应该能看到完整日期与归类名称。
    expect(find.textContaining('2026 年 12 月 7 日'), findsOneWidget);
    expect(find.text('工作'), findsWidgets);
  });
}
