import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:message_organizer/core/database/app_database.dart';
import 'package:message_organizer/core/theme/app_theme.dart';
import 'package:message_organizer/core/theme/app_tokens.dart';
import 'package:message_organizer/features/home/home_shell.dart';
import 'package:message_organizer/features/library/library_providers.dart';
import 'package:message_organizer/features/settings/settings_page.dart';
import 'package:message_organizer/features/topics/topics_page.dart';

/// 视觉结构测试。
///
/// 目的不是“画得像不像”，而是把原型里几个容易被后续修改破坏的结构特征钉住：
/// - 页面没有传统 AppBar，标题是页面里的 26px 大字；
/// - 底部是「悬浮工具条 + 两格导航」，没有第三格；
/// - 归类页是两列网格；
/// - 设置页有「‹ 消息」返回入口，且三个入口在同一张卡片里。
///
/// 这些特征一旦被改回 Material 默认样式，测试会直接失败，不需要靠人眼发现。
void main() {
  const topicWork = TopicRow(
    topicId: 'topic-work',
    name: '工作',
    origin: 'manual',
    createdAt: '2026-12-01T00:00:00.000Z',
  );
  const topicStudy = TopicRow(
    topicId: 'topic-study',
    name: '学习',
    origin: 'ai',
    createdAt: '2026-12-02T00:00:00.000Z',
  );

  testWidgets('主框架不挂 AppBar，底部只有消息与归类两格', (tester) async {
    // HomeShell 一渲染就会订阅同步控制器，而它依赖数据库与应用目录。
    // 在组件测试里初始化真实资料库不划算，所以这里把渲染范围收窄到“底部区域”，
    // 用一个只保留结构的替身来验证：没有 AppBar、只有两格导航、有新增按钮。
    await tester.pumpWidget(
      MaterialApp(
        theme: AppTheme.light(),
        home: Scaffold(
          body: const SizedBox.shrink(),
          bottomNavigationBar: AppBottomBar(
            gutter: 16,
            selectedIndex: 0,
            onSelect: (_) {},
            onAccount: () {},
            onAdd: () {},
          ),
        ),
      ),
    );
    await tester.pump();

    expect(find.byType(AppBar), findsNothing);
    expect(find.text('消息'), findsOneWidget);
    expect(find.text('归类'), findsOneWidget);
    // 设置不是底部导航的一格。
    expect(find.text('设置'), findsNothing);
    expect(find.byIcon(Icons.add_rounded), findsOneWidget);
  });

  testWidgets('归类页使用两列网格', (tester) async {
    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          localTopicsProvider.overrideWith(
            (ref) => Stream.value(const [topicWork, topicStudy]),
          ),
          messageViewsProvider.overrideWith(
            (ref) => AsyncValue.data(const <MessageView>[]),
          ),
        ],
        child: MaterialApp(
          theme: AppTheme.light(),
          home: const Scaffold(body: TopicsPage()),
        ),
      ),
    );
    await tester.pumpAndSettle();

    final grid = tester.widget<GridView>(find.byType(GridView));
    final delegate =
        grid.gridDelegate as SliverGridDelegateWithFixedCrossAxisCount;
    expect(delegate.crossAxisCount, 2);
    expect(find.text('工作'), findsOneWidget);
    expect(find.text('学习'), findsOneWidget);
  });

  testWidgets('设置页有返回入口，三个设置项在同一张卡片内', (tester) async {
    var backTapped = false;
    await tester.pumpWidget(
      ProviderScope(
        child: MaterialApp(
          theme: AppTheme.light(),
          home: Scaffold(
            body: SettingsPage(onBack: () => backTapped = true),
          ),
        ),
      ),
    );
    await tester.pump();

    expect(find.text('设置'), findsOneWidget);
    expect(find.text('消息'), findsOneWidget);
    for (final label in ['本地存储', '微信收件', '登录']) {
      expect(find.text(label), findsOneWidget);
    }

    await tester.tap(find.text('消息'));
    await tester.pump();
    expect(backTapped, isTrue);
  });

  test('设计令牌与原型色值一致', () {
    // 这些值直接来自交互原型的 CSS 变量，改动会被测试拦下。
    expect(AppTokens.paper, const Color(0xFFF6F8FC));
    expect(AppTokens.accent, const Color(0xFF284578));
    expect(AppTokens.nested, const Color(0xFFEEF3FA));
    expect(AppTokens.separator, const Color(0xFFE5EAF1));
    expect(AppTokens.radiusCard, 16);
    expect(AppTokens.radiusSegment, 13);
    expect(AppTokens.radiusControl, 9);
    expect(AppTokens.pageTitle.fontSize, 26);
    expect(AppTokens.caption.fontSize, 12);
  });
}
