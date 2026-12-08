import 'dart:io';
import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:message_organizer/core/database/app_database.dart';
import 'package:message_organizer/core/theme/app_theme.dart';
import 'package:message_organizer/core/theme/app_tokens.dart';
import 'package:message_organizer/features/home/home_shell.dart';
import 'package:message_organizer/features/inbox/message_tile.dart';
import 'package:message_organizer/features/library/library_providers.dart';

/// 页面截图测试（像素级核对用）。
///
/// 不参与常规断言：它把三个主页面渲染成 PNG 写到临时目录，
/// 供人工和交互原型做叠图比对。运行方式：
///   flutter test test/screenshot_test.dart
/// 产物：C:\Users\Administrator\AppData\Local\Temp\mo_mobile_shots\
///
/// 为什么要单独写一个截图测试：
/// 项目没有 web 目录、本机也没有安卓模拟器镜像，无法直接跑起 App。
/// flutter_test 可以在纯 Dart 环境里渲染完整的 Widget 树，
/// 渲染结果与真机一致（同样的布局引擎、同样的字体度量），
/// 所以用它能拿到可信的像素截图。
void main() {
  final outputDir = Directory(
    r'C:\Users\Administrator\AppData\Local\Temp\mo_mobile_shots',
  );

  Future<void> initFont() async {
    if (!outputDir.existsSync()) {
      outputDir.createSync(recursive: true);
    }
    // 测试环境（flutter_tester）只带一套不含中文字形的测试字体，
    // 直接截图中文会全部变成方框。这里把系统里的 Noto Sans SC 注册进来，
    // 让截图和真机（安卓默认思源黑体）看到的字形一致。
    //
    // 图标字体（MaterialIcons）在测试里同样没被加载，所有图标会画成方框。
    // 但图标长什么样是 Flutter 官方字体决定的，不属于本次还原范围，
    // 判断排版时忽略这些方框即可，不影响尺寸与间距的核对。
    final fontFile = File(r'C:\Windows\Fonts\NotoSansSC-VF.ttf');
    if (fontFile.existsSync()) {
      final loader = FontLoader('Noto Sans SC')
        ..addFont(Future.value(fontFile.readAsBytesSync().buffer.asByteData()));
      await loader.load();
    }
  }

  setUpAll(initFont);

  /// 把当前渲染结果写成 PNG。
  ///
  /// 基准文件由 matchesGoldenFile 的 goldenFileComparator 决定，
  /// 它可以被自定义，所以这里把它改成“永远写到指定目录”。
  /// 这样既用上了 flutter_test 官方的截图通道
  /// （内部会正确同步、处理像素密度和字体），又完全控制落盘位置。
  Future<void> saveShot(WidgetTester tester, String name) async {
    final previous = goldenFileComparator;
    goldenFileComparator = _FixedPathComparator(
      Uri.file('${outputDir.path}\\$name'),
    );
    try {
      await expectLater(
        find.byType(MaterialApp),
        matchesGoldenFile(name),
      );
    } finally {
      goldenFileComparator = previous;
    }
  }

  // 用一个接近主流安卓机的逻辑分辨率：393×852，像素密度 3。
  void setPhoneSize(WidgetTester tester) {
    tester.view.physicalSize = const Size(1179, 2556);
    tester.view.devicePixelRatio = 3.0;
    addTearDown(tester.view.reset);
  }

  Widget wrap(Widget child, {List<Override> overrides = const []}) {
    return ProviderScope(
      overrides: overrides,
      child: RepaintBoundary(
        key: const ValueKey('shot'),
        child: MaterialApp(
          theme: AppTheme.light().copyWith(
            // 截图统一用刚注册的 Noto Sans SC，避免落到测试默认字体（无中文字形）。
            textTheme: AppTheme.light().textTheme.apply(
              fontFamily: 'Noto Sans SC',
            ),
          ),
          // DefaultTextStyle（按钮、Text.rich 等）不读 textTheme，
          // 这里再兜一层默认字体。
          builder: (context, child) => DefaultTextStyle(
            style: const TextStyle(
              fontFamily: 'Noto Sans SC',
              fontFamilyFallback: ['Noto Sans SC'],
              fontSize: 14,
              height: 1.5,
              color: AppTokens.ink,
            ),
            child: child ?? const SizedBox.shrink(),
          ),
          debugShowCheckedModeBanner: false,
          home: child,
        ),
      ),
    );
  }

  testWidgets('截图：消息页', (tester) async {
    setPhoneSize(tester);
    final now = DateTime(2026, 12, 7, 10, 32);
    // InboxPage 是真实页面，内部会直接读本地数据库（需要先初始化资料库位置）。
    // 截图测试不启动数据库，所以这里按原型的结构手工拼出静态界面：
    // 渐变标题区 → 分段开关 → 日期分组 → 白色卡片（消息行）→ 底部工具条与导航。
    await tester.pumpWidget(
      wrap(
        Scaffold(
          body: SafeArea(
            bottom: false,
            child: ListView(
              padding: EdgeInsets.zero,
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 8, 20, 13),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      const _ProtoFilterSwitch(pendingCount: 1),
                      const SizedBox(height: 16),
                      const _ProtoDayHeader(label: '11月27日'),
                      _protoMessagesCard(now),
                      const SizedBox(height: 12),
                      const _ProtoDayHeader(label: '11月26日'),
                      _protoMessagesCard(
                        now.subtract(const Duration(days: 1)),
                        second: true,
                      ),
                      const SizedBox(height: 24),
                    ],
                  ),
                ),
              ],
            ),
          ),
          bottomNavigationBar: AppBottomBar(
            gutter: 20,
            selectedIndex: 0,
            onSelect: (_) {},
            onAccount: () {},
            onAdd: () {},
          ),
        ),
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));
    await saveShot(tester, '01_inbox.png');
    // 消息页里有“同步状态”的定时刷新，截图完成后把它跑完，
    // 否则测试结束时会报 “A Timer is still pending”。
    await tester.pumpWidget(const SizedBox.shrink());
    await tester.pump(const Duration(seconds: 31));
  });

  testWidgets('截图：归类页', (tester) async {
    setPhoneSize(tester);
    await tester.pumpWidget(
      wrap(
        Scaffold(
          body: SafeArea(
            bottom: false,
            child: ListView(
              padding: EdgeInsets.zero,
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(20, 8, 20, 24),
                  child: GridView.count(
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    padding: EdgeInsets.zero,
                    crossAxisCount: 2,
                    mainAxisSpacing: 16,
                    crossAxisSpacing: 10,
                    childAspectRatio: 1.10,
                    children: const [
                      _ProtoTopicCard(name: '显示器选购', count: 2, preview: '显示器候选参数.pdf'),
                      _ProtoTopicCard(name: '书房布置', count: 1, preview: '书桌换成浅木色，顺便配个理线架'),
                      _ProtoTopicCard(name: '工作', count: 0, preview: '还没有内容'),
                      _ProtoTopicCard(name: '学习', count: 0, preview: '还没有内容'),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));
    await saveShot(tester, '02_topics.png');
  });

  testWidgets('截图：设置页', (tester) async {
    setPhoneSize(tester);
    await tester.pumpWidget(
      wrap(
        Scaffold(
          body: SafeArea(
            bottom: false,
            child: ListView(
              padding: EdgeInsets.zero,
              children: const [
                _ProtoHeader(title: '设置', backLabel: '消息'),
                Padding(
                  padding: EdgeInsets.fromLTRB(20, 14, 20, 24),
                  child: _ProtoSettingsCard(),
                ),
              ],
            ),
          ),
        ),
      ),
    );
    await tester.pump(const Duration(milliseconds: 300));
    await saveShot(tester, '03_settings.png');
  });
}

// ---------------------------------------------------------------------------
// 以下是把原型结构手工还原成静态 Widget 的辅助函数。
//
// 为什么不直接渲染真实页面：本机没有安卓模拟器镜像，只能靠 flutter_test 渲染。
// 真实页面（InboxPage / SettingsPage / TopicsPage）一挂载就会读本地数据库和登录态，
// 测试环境里没有这些依赖，会直接抛异常。
// 这些辅助函数只复刻原型的「结构 + 尺寸」，用来核对视觉；
// 真实页面里的样式实现（MessageTile、AppBottomBar 等）仍然来自 lib/，两边共用同一套令牌。
// ---------------------------------------------------------------------------

/// 页面顶部。
///
/// 消息页与归类页已经去掉大标题，只保留一条渐变过渡带；
/// 设置页仍需要标题，所以 title 传空表示“只画过渡带”。
class _ProtoHeader extends StatelessWidget {
  const _ProtoHeader({this.title = '', this.backLabel});

  /// 为空时不画任何文字，只画渐变过渡带。
  final String title;

  /// 设置页左上角的「‹ 消息」返回入口。
  final String? backLabel;

  @override
  Widget build(BuildContext context) {
    final hasTitle = title.isNotEmpty || backLabel != null;
    return Container(
      padding: hasTitle
          ? const EdgeInsets.fromLTRB(20, 15, 20, 14)
          : const EdgeInsets.only(bottom: 30),
      decoration: const BoxDecoration(
        gradient: LinearGradient(
          begin: Alignment.topLeft,
          end: Alignment.bottomRight,
          colors: [AppTokens.headerWash, AppTokens.paper],
          stops: [0, 0.88],
        ),
      ),
      child: hasTitle
          ? Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                if (backLabel != null) ...[
                  Row(
                    children: [
                      const Icon(
                        Icons.chevron_left,
                        size: 18,
                        color: AppTokens.accent,
                      ),
                      Text(
                        backLabel!,
                        style: AppTokens.button.copyWith(color: AppTokens.accent),
                      ),
                    ],
                  ),
                  const SizedBox(height: 4),
                ],
                Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    Expanded(child: Text(title, style: AppTokens.pageTitle)),
                  ],
                ),
              ],
            )
          : null,
    );
  }
}

/// 归类页的分类卡片。原型：白底、16 圆角、最小高 128、内边距 13，图标块 34。
class _ProtoTopicCard extends StatelessWidget {
  const _ProtoTopicCard({
    required this.name,
    required this.count,
    required this.preview,
  });

  final String name;
  final int count;
  final String preview;

  @override
  Widget build(BuildContext context) {
    // 与 lib 里的 _FolderCard 保持同一造型：一条闭合轮廓 + 一条描边。
    final tabRatio = (0.46 + name.length * 0.015).clamp(0.46, 0.62);
    return CustomPaint(
      foregroundPainter: _ProtoFolderPainter(tabRatio: tabRatio),
      child: ClipPath(
        clipper: _ProtoFolderClipper(tabRatio: tabRatio),
        child: Container(
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [AppTokens.surface, AppTokens.folderBody],
            ),
          ),
          padding: const EdgeInsets.fromLTRB(12, 32, 12, 11),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                name,
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
                style: AppTokens.topicTitle,
              ),
              const SizedBox(height: 4),
              Expanded(
                child: Text(
                  preview,
                  maxLines: 3,
                  overflow: TextOverflow.ellipsis,
                  style: AppTokens.caption,
                ),
              ),
              const SizedBox(height: 2),
              Text('$count 条消息', style: AppTokens.caption),
            ],
          ),
        ),
      ),
    );
  }
}

/// 与 lib 里 _FolderShape 完全一致的几何，用于截图比对。
class _ProtoFolderShape {
  const _ProtoFolderShape({required this.size, required this.tabRatio});

  final Size size;
  final double tabRatio;

  static const double bodyRadius = 14;
  static const double tabRadius = 10;
  static const double tabHeight = 26;
  static const double slant = 12;

  /// 斜边上端的圆润半径，与 lib 保持一致。
  static const double slantCorner = 8;

  static const double notchRadius = 8;

  double get _tabWidth =>
      (size.width * tabRatio).clamp(52.0, size.width - slant - 20);

  double get _slantLength => math.sqrt(slant * slant + tabHeight * tabHeight);
  double get _slantUx => slant / _slantLength;
  double get _slantUy => tabHeight / _slantLength;

  Path build() {
    final width = size.width;
    final height = size.height;
    final tabRight = _tabWidth;
    final slantStart = tabRight - slant;
    return Path()
      ..moveTo(0, tabRadius)
      ..quadraticBezierTo(0, 0, tabRadius, 0)
      ..lineTo(slantStart - slantCorner, 0)
      ..quadraticBezierTo(
        slantStart,
        0,
        slantStart + _slantUx * slantCorner,
        _slantUy * slantCorner,
      )
      ..lineTo(tabRight, tabHeight)
      ..quadraticBezierTo(
        tabRight + notchRadius * 0.35,
        tabHeight - notchRadius * 1.1,
        tabRight + notchRadius * 1.6,
        tabHeight - notchRadius * 0.55,
      )
      ..lineTo(width - bodyRadius, tabHeight - notchRadius * 0.55)
      ..quadraticBezierTo(
        width,
        tabHeight - notchRadius * 0.55,
        width,
        tabHeight - notchRadius * 0.55 + bodyRadius,
      )
      ..lineTo(width, height - bodyRadius)
      ..quadraticBezierTo(width, height, width - bodyRadius, height)
      ..lineTo(bodyRadius, height)
      ..quadraticBezierTo(0, height, 0, height - bodyRadius)
      ..close();
  }

  Path buildTabArea() {
    final tabRight = _tabWidth;
    final slantStart = tabRight - slant;
    return Path()
      ..moveTo(0, tabRadius)
      ..quadraticBezierTo(0, 0, tabRadius, 0)
      ..lineTo(slantStart - slantCorner, 0)
      ..quadraticBezierTo(
        slantStart,
        0,
        slantStart + _slantUx * slantCorner,
        _slantUy * slantCorner,
      )
      ..lineTo(tabRight, tabHeight)
      ..lineTo(0, tabHeight)
      ..close();
  }
}

class _ProtoFolderClipper extends CustomClipper<Path> {
  const _ProtoFolderClipper({required this.tabRatio});

  final double tabRatio;

  @override
  Path getClip(Size size) =>
      _ProtoFolderShape(size: size, tabRatio: tabRatio).build();

  @override
  bool shouldReclip(_ProtoFolderClipper oldClipper) =>
      oldClipper.tabRatio != tabRatio;
}

class _ProtoFolderPainter extends CustomPainter {
  const _ProtoFolderPainter({required this.tabRatio});

  final double tabRatio;

  @override
  void paint(Canvas canvas, Size size) {
    final shape = _ProtoFolderShape(size: size, tabRatio: tabRatio);
    canvas.drawPath(shape.buildTabArea(), Paint()..color = AppTokens.folderTab);
    canvas.drawPath(
      shape.build(),
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1
        ..color = AppTokens.folderBorder,
    );
  }

  @override
  bool shouldRepaint(_ProtoFolderPainter oldDelegate) =>
      oldDelegate.tabRatio != tabRatio;
}

/// 设置页的分组卡片：三个入口一张白卡，条目之间用内缩细线隔开。
class _ProtoSettingsCard extends StatelessWidget {
  const _ProtoSettingsCard();

  @override
  Widget build(BuildContext context) {
    const entries = [
      ('本地存储', 'App 默认目录', Icons.folder_open_rounded, true),
      ('微信收件', '未绑定', Icons.chat_bubble_outline_rounded, false),
      ('登录', '登录前可在本机使用', Icons.login_rounded, false),
    ];
    return Container(
      decoration: BoxDecoration(
        color: AppTokens.surface,
        borderRadius: BorderRadius.circular(AppTokens.radiusCard),
      ),
      child: Column(
        children: [
          for (var i = 0; i < entries.length; i++) ...[
            if (i > 0)
              const Divider(
                height: 1,
                thickness: 1,
                indent: 12,
                endIndent: 12,
                color: AppTokens.separator,
              ),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
              child: Row(
                children: [
                  Container(
                    width: 34,
                    height: 34,
                    decoration: BoxDecoration(
                      color: entries[i].$4
                          ? AppTokens.amberSoft
                          : i == 1
                              ? AppTokens.greenSoft
                              : AppTokens.accentSoft,
                      borderRadius: BorderRadius.circular(AppTokens.radiusIcon),
                    ),
                    child: Icon(
                      entries[i].$3,
                      size: 17,
                      color: entries[i].$4
                          ? AppTokens.amber
                          : i == 1
                              ? AppTokens.green
                              : AppTokens.accent,
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          entries[i].$1,
                          style: AppTokens.button.copyWith(color: AppTokens.ink),
                        ),
                        const SizedBox(height: 2),
                        Text(entries[i].$2, style: AppTokens.caption),
                      ],
                    ),
                  ),
                  const Icon(
                    Icons.chevron_right_rounded,
                    size: 18,
                    color: AppTokens.secondary,
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }
}

/// 把 golden 输出固定写到指定绝对路径的比较器。

/// 「全部 / 未归类」分段开关，结构与数字都照原型。
class _ProtoFilterSwitch extends StatelessWidget {
  const _ProtoFilterSwitch({required this.pendingCount});

  final int pendingCount;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(4),
      decoration: BoxDecoration(
        color: AppTokens.nested,
        borderRadius: BorderRadius.circular(AppTokens.radiusSegment),
      ),
      child: Row(
        children: [
          _item('全部', true),
          _item('未归类', false, pendingCount),
        ],
      ),
    );
  }

  Widget _item(String label, bool selected, [int? count]) {
    return Expanded(
      child: Container(
        height: 36,
        alignment: Alignment.center,
        decoration: selected
            ? BoxDecoration(
                color: AppTokens.surface,
                borderRadius: BorderRadius.circular(AppTokens.radiusControl),
                boxShadow: const [
                  BoxShadow(
                    color: Color(0x141A305C),
                    blurRadius: 5,
                    offset: Offset(0, 2),
                  ),
                ],
              )
            : null,
        child: Row(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Text(
              label,
              style: TextStyle(
                fontSize: 13,
                fontWeight: selected ? FontWeight.w700 : FontWeight.w500,
                color: selected ? AppTokens.accent : AppTokens.secondary,
              ),
            ),
            if (count != null) ...[
              const SizedBox(width: 6),
              Container(
                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                constraints: const BoxConstraints(minWidth: 20),
                decoration: BoxDecoration(
                  color: AppTokens.amberSoft,
                  borderRadius: BorderRadius.circular(999),
                ),
                child: Text(
                  '$count',
                  textAlign: TextAlign.center,
                  style: const TextStyle(
                    fontSize: 12,
                    fontWeight: FontWeight.w600,
                    color: AppTokens.amber,
                    fontFeatures: [FontFeature.tabularFigures()],
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// 日期分组标题：日期 + 一条填满剩余宽度的细线。
class _ProtoDayHeader extends StatelessWidget {
  const _ProtoDayHeader({required this.label});

  final String label;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(0, 3, 0, 7),
      child: Row(
        children: [
          Text(
            label,
            style: const TextStyle(
              color: AppTokens.secondary,
              fontSize: 12,
              fontWeight: FontWeight.w600,
              fontFeatures: [FontFeature.tabularFigures()],
            ),
          ),
          const SizedBox(width: 10),
          const Expanded(child: Divider(color: AppTokens.separator, height: 1)),
        ],
      ),
    );
  }
}

/// 一天的消息卡片，内部是真实 MessageTile。
Widget _protoMessagesCard(DateTime base, {bool second = false}) {
  final now = DateTime(2026, 12, 7, 10, 32);
  final views = second
      ? [
          _view(
            id: 'm3',
            text: '显示器候选参数.pdf',
            topic: '显示器选购',
            at: base.add(const Duration(hours: 6)),
            confidence: 0.9,
            review: false,
          ),
        ]
      : [
          _view(
            id: 'm1',
            text: '27 英寸那款降了 200 元',
            topic: '显示器选购',
            at: now,
            confidence: 0.78,
            review: true,
          ),
          _view(
            id: 'm2',
            text: '这款也可以',
            topic: '显示器选购',
            at: now.subtract(const Duration(hours: 2)),
            confidence: 0.86,
            review: true,
          ),
        ];
  return Container(
    decoration: BoxDecoration(
      color: AppTokens.surface,
      borderRadius: BorderRadius.circular(AppTokens.radiusCard),
    ),
    clipBehavior: Clip.antiAlias,
    child: Column(
      children: [
        for (var i = 0; i < views.length; i++) ...[
          if (i > 0)
            const Divider(
              height: 1,
              thickness: 1,
              indent: 12,
              endIndent: 12,
              color: AppTokens.separator,
            ),
          MessageTile(
            view: views[i],
            topics: const [],
            showReviewActions: false,
            showRestoreAction: true,
            pickerOpen: false,
            onTogglePicker: () {},
            onAccept: () {},
            onIgnore: () {},
            onRestore: () {},
            onReselect: (_) {},
            onNewTopic: (_) {},
            autoDownload: true,
            downloading: false,
            onDownloadAttachment: (_) {},
            onDownloadAll: () {},
          ),
        ],
      ],
    ),
  );
}

/// 把 golden 输出固定写到指定绝对路径的比较器。///
/// flutter_test 默认用 LocalFileComparator，它把“相对路径”解析到测试文件旁边，
/// 而且只在 --update-goldens 时才写文件。
/// 这里包一层：update 时直接写到我们给的绝对路径，对比时自己读同一份文件。
class _FixedPathComparator implements GoldenFileComparator {
  _FixedPathComparator(this.fileUri);

  final Uri fileUri;

  @override
  Future<bool> compare(Uint8List imageBytes, Uri golden) async {
    final file = File.fromUri(fileUri);
    if (!file.existsSync()) return false;
    return file.readAsBytesSync().toString() == imageBytes.toString();
  }

  @override
  Future<void> update(Uri golden, Uint8List imageBytes) async {
    await File.fromUri(fileUri).writeAsBytes(imageBytes);
  }

  @override
  Uri getTestUri(Uri key, int? version) => fileUri;
}

/// 构造一条消息视图的测试数据。
///
/// MessageView 是数据库聚合出来的视图对象，字段较多，
/// 这里只填页面会读到的部分，其余用默认值，避免测试被无关字段绑死。
MessageView _view({
  required String id,
  required String text,
  required String topic,
  required DateTime at,
  required double confidence,
  required bool review,
}) {
  final iso = at.toIso8601String();
  return MessageView(
    message: MessageRow(
      messageId: id,
      seqNo: id.hashCode.abs(),
      source: 'wechat',
      type: 'text',
      body: text,
      occurredAt: iso,
      createdAt: iso,
      topicId: review ? null : 't-$topic',
      sortState: review ? 'review' : 'auto_sorted',
      decision: null,
      aiConfidence: confidence,
      suggestedTopicId: 't-$topic',
      suggestionReason: '按内容判断属于「$topic」',
      reviewEnteredAt: review ? iso : null,
      reviewResolvedAt: null,
      voiceTranscript: null,
      wechatMsgId: 'wx-$id',
      attachmentSaved: false,
    ),
    attachments: const [],
    topic: review
        ? null
        : TopicRow(
            topicId: 't-$topic',
            name: topic,
            origin: 'ai',
            createdAt: '2026-12-01T00:00:00.000Z',
          ),
    suggestedTopic: TopicRow(
      topicId: 't-$topic',
      name: topic,
      origin: 'ai',
      createdAt: '2026-12-01T00:00:00.000Z',
    ),
  );
}
