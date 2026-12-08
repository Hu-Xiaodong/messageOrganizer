import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:message_organizer/core/database/app_database.dart';
import 'package:message_organizer/features/auth/auth_controller.dart';
import 'package:message_organizer/features/auth/auth_models.dart';
import 'package:message_organizer/features/inbox/message_tile.dart';
import 'package:message_organizer/features/library/library_providers.dart';
import 'package:message_organizer/features/settings/account_page.dart';
import 'package:message_organizer/shared/utils/formatters.dart';

/// M4 移动端组件测试。
///
/// 不启动真实数据库、不访问网络：
/// 只构造一条消息视图，验证“未归类卡片”该显示什么、按钮是否可点。
/// 数据库同步逻辑由后端冒烟和仓库代码保证，组件测试专注 UI 契约。
void main() {
  const topic = TopicRow(
    topicId: 'topic-work',
    name: '工作',
    origin: 'manual',
    createdAt: '2026-12-01T00:00:00.000Z',
  );

  MessageView buildView({
    String sortState = 'review',
    String? suggestedTopicId = 'topic-work',
    String? topicId,
    String body = '27 英寸那款降了 200 元，但没写型号',
  }) {
    return MessageView(
      message: MessageRow(
        messageId: 'msg-1',
        seqNo: 1,
        source: 'wechat',
        type: 'text',
        body: body,
        occurredAt: '2026-12-03T02:30:00.000Z',
        createdAt: '2026-12-03T02:30:00.000Z',
        topicId: topicId,
        sortState: sortState,
        decision: null,
        aiConfidence: 0.62,
        suggestedTopicId: suggestedTopicId,
        suggestionReason: '尺寸符合选购条件，但消息没有型号',
        reviewEnteredAt: '2026-12-03T02:31:00.000Z',
        wechatMsgId: 'wx-msg-1',
        attachmentSaved: false,
      ),
      attachments: const [],
      topic: topicId == null ? null : topic,
      suggestedTopic: suggestedTopicId == null ? null : topic,
    );
  }

  testWidgets('待审核消息展示 AI 建议与三个动作', (tester) async {
    var accepted = false;
    var ignored = false;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: MessageTile(
            view: buildView(),
            topics: const [topic],
            showReviewActions: true,
            onAccept: () => accepted = true,
            onIgnore: () => ignored = true,
            onTogglePicker: () {},
          ),
        ),
      ),
    );

    expect(find.text('AI 建议归入  工作'), findsOneWidget);
    expect(find.text('确认归入'), findsOneWidget);
    expect(find.text('改选…'), findsOneWidget);

    await tester.tap(find.text('确认归入'));
    await tester.tap(find.text('不归类'));
    expect(accepted, isTrue);
    expect(ignored, isTrue);
  });

  testWidgets('没有 AI 建议时提供归入与不归类', (tester) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: MessageTile(
            view: buildView(suggestedTopicId: null, body: '这款也可以'),
            topics: const [topic],
            showReviewActions: true,
            onIgnore: () {},
            onTogglePicker: () {},
          ),
        ),
      ),
    );

    expect(find.text('确认归入'), findsNothing);
    expect(find.text('归入…'), findsOneWidget);
    expect(find.text('不归类'), findsOneWidget);
    expect(find.textContaining('线索不足'), findsOneWidget);
  });

  testWidgets('内联改选面板可以选择已有分类', (tester) async {
    TopicRow? chosen;
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: MessageTile(
            view: buildView(suggestedTopicId: null, body: '这款也可以'),
            topics: const [topic],
            showReviewActions: true,
            pickerOpen: true,
            onTogglePicker: () {},
            onIgnore: () {},
            onReselect: (value) => chosen = value,
          ),
        ),
      ),
    );

    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('工作').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('确认'));
    await tester.pumpAndSettle();

    expect(chosen?.topicId, topic.topicId);
  });

  testWidgets('本机待归类消息不出现审核动作', (tester) async {
    final view = MessageView(
      message: MessageRow(
        messageId: 'local-1',
        seqNo: 2,
        source: 'local',
        type: 'text',
        body: '随手记一条',
        occurredAt: '2026-12-03T03:00:00.000Z',
        createdAt: '2026-12-03T03:00:00.000Z',
        sortState: 'pending_ai',
        attachmentSaved: false,
      ),
      attachments: const [],
      topic: null,
      suggestedTopic: null,
    );

    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: MessageTile(
            view: view,
            topics: const [topic],
            showReviewActions: true,
          ),
        ),
      ),
    );

    expect(find.text('确认归入'), findsNothing);
    expect(find.text('不归类'), findsNothing);
    expect(find.textContaining('App 新增 · 文本 · 待归类'), findsOneWidget);
  });

  test('消息按本地自然日分组', () {
    final first = DateTime(2026, 12, 3, 9);
    final second = DateTime(2026, 12, 3, 18);
    final third = DateTime(2026, 12, 2, 23);
    final groups = groupByDay([first, second, third], (time) => time);

    expect(groups.length, 2);
    expect(groups.first.items.length, 2);
    expect(groups.last.items.length, 1);
  });

  testWidgets('个人信息页展示脱敏邮箱与退出确认', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          authControllerProvider.overrideWith(_FakeAuthController.new),
        ],
        child: const MaterialApp(home: AccountPage()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('林知夏'), findsOneWidget);
    expect(find.text('l***@example.com'), findsOneWidget);
    expect(find.text('退出登录'), findsOneWidget);

    await tester.tap(find.text('退出登录'));
    await tester.pumpAndSettle();
    expect(find.text('退出登录？'), findsOneWidget);

    await tester.tap(find.text('取消'));
    await tester.pumpAndSettle();
    expect(find.text('退出登录？'), findsNothing);
  });
}

class _FakeAuthController extends AuthController {
  @override
  Future<AuthState> build() async {
    return AuthState(
      user: UserProfile(
        userId: '00000000-0000-4000-8000-000000000001',
        email: 'lin@example.com',
        displayName: '林知夏',
        createdAt: DateTime(2026, 11, 1),
      ),
      expiresAt: DateTime(2027, 5, 1),
    );
  }

  @override
  Future<void> logout() async {
    state = const AsyncData(AuthState.anonymous());
  }
}
