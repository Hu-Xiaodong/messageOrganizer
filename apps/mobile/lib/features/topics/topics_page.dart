import 'dart:math' as math;

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/database/app_database.dart';
import '../../core/theme/app_tokens.dart';
import '../../shared/widgets/empty_state.dart';
import '../library/library_providers.dart';
import 'topic_detail_page.dart';

/// 归类页：本机所有分类的入口。
///
/// 设计说明：
/// - 不再放大标题。主内容本身就是一屏文件夹，标题只会占掉首屏空间；
/// - 卡片做成“文件夹”造型：顶部一个带标签页的凸起，下面一张卡片，
///   用形状本身传达“这是一个分类”，不需要额外的小图标；
/// - 两列网格，比例与 M5 版本一致，保证信息密度不变。
///
/// 分类来源有两种：
/// - AI 在服务端自动创建，随消息同步下来；
/// - 用户在未归类卡片里手动新建。
/// 两者都落在本机 topics 表，页面不区分来源，展示上保持统一。
class TopicsPage extends ConsumerWidget {
  const TopicsPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final viewsAsync = ref.watch(messageViewsProvider);
    final topicsAsync = ref.watch(localTopicsProvider);
    final width = MediaQuery.sizeOf(context).width;
    final gutter = AppTokens.gutter(width);

    if (topicsAsync.hasError) {
      return Center(
        child: TextButton(
          onPressed: () => ref.invalidate(localTopicsProvider),
          child: const Text('归类读取失败，点此重试'),
        ),
      );
    }
    if (!topicsAsync.hasValue || !viewsAsync.hasValue) {
      return const Center(child: CircularProgressIndicator());
    }

    final topics = topicsAsync.requireValue;
    final views = viewsAsync.requireValue;

    return ListView(
      padding: EdgeInsets.zero,
      children: [
        // 标题已移除，顶部不再保留装饰带，文件夹直接从首屏顶部开始。
        Padding(
          padding: EdgeInsets.fromLTRB(gutter, 8, gutter, 24),
          child: topics.isEmpty
              ? const Padding(
                  padding: EdgeInsets.only(top: 40),
                  child: EmptyState(
                    icon: Icons.category_outlined,
                    title: '还没有分类',
                    description: '在消息页的「未归类」里\n确认、改选或新建一个分类。',
                  ),
                )
              : GridView.builder(
                  shrinkWrap: true,
                  physics: const NeverScrollableScrollPhysics(),
                  padding: EdgeInsets.zero,
                  itemCount: topics.length,
                  gridDelegate: const SliverGridDelegateWithFixedCrossAxisCount(
                    crossAxisCount: 2,
                    mainAxisSpacing: 16,
                    crossAxisSpacing: 10,
                    // 文件夹造型比普通卡片高（标签占 26），
                    // 比例从 1.22 调到 1.10，保证摘要仍有三行空间、不被挤扁。
                    childAspectRatio: 1.10,
                  ),
                  itemBuilder: (context, index) {
                    final topic = topics[index];
                    final topicMessages =
                        views
                            .where((view) => view.message.topicId == topic.topicId)
                            .toList()
                          ..sort((a, b) => b.occurredLocal.compareTo(a.occurredLocal));
                    final latest = topicMessages.isEmpty ? null : topicMessages.first;
                    return _FolderCard(
                      topic: topic,
                      count: topicMessages.length,
                      preview: latest?.previewText,
                      onTap: () {
                        Navigator.of(context).push(
                          MaterialPageRoute(
                            builder: (_) => TopicDetailPage(topic: topic),
                          ),
                        );
                      },
                    );
                  },
                ),
        ),
      ],
    );
  }
}

/// 文件夹造型的分类卡片。
///
/// 形状来源：整个卡片是一条**闭合轮廓**，用 CustomPainter 一次画完，
/// 而不是“标签色块 + 白色卡片”两个分开的形状拼起来。
/// 轮廓依次是：
///
/// ```
///  ╭──────────╮          ← 标签页左上圆角
///  │          ╰───────╮   ← 斜边 + 内凹小圆角
///  │                  │
///  │                   │  ← 主体
///  ╰───────────────────╯
/// ```
///
/// 关键在斜边与内凹圆角：
/// - 斜边：标签页右侧从上往下斜切一段，模拟文件夹标签的梯形；
/// - 内凹圆角：斜边落到主体顶边时用一个反方向的小圆角过渡，
///   这是让形状“像实体文件夹”而不是“两块矩形叠在一起”的关键。
///
/// 之前那版之所以难看，是因为标签和主体之间留了一条页面底色的缝，
/// 看起来像两个独立色块。这里改成一条连续轮廓 + 一条描边，整体感就有了。
class _FolderCard extends StatelessWidget {
  const _FolderCard({
    required this.topic,
    required this.count,
    required this.preview,
    required this.onTap,
  });

  final TopicRow topic;
  final int count;
  final String? preview;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    // 标签宽度随分类名长度变化：短名窄标签、长名宽标签，
    // 一排看过去有长短起伏，才像真实的文件夹，而不是千篇一律的方块。
    // 基准 0.46 起步（参考图里标签约占半个卡片宽），
    // 分类名越长标签越宽，上限 0.62，避免长名把标签拉满整张卡。
    final tabRatio = (0.46 + topic.name.length * 0.015).clamp(0.46, 0.62);

    return CustomPaint(
      // foregroundPainter 负责描边，画在内容之上，
      // 这样内容即使贴边也不会把轮廓线盖住。
      foregroundPainter: _FolderOutlinePainter(tabRatio: tabRatio),
      child: Material(
        // 透明材质：填充色交给下面的 Container，圆角由轮廓裁剪。
        color: Colors.transparent,
        child: ClipPath(
          clipper: _FolderClipper(tabRatio: tabRatio),
          child: InkWell(
            onTap: onTap,
            child: Container(
              decoration: const BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topLeft,
                  end: Alignment.bottomRight,
                  colors: [AppTokens.surface, AppTokens.folderBody],
                ),
              ),
              // 顶部内边距 = 标签高度 + 6：内容必须从标签下方开始，
              // 否则标题会被压进标签页那块深色区域里，看起来像被裁掉一截。
              padding: const EdgeInsets.fromLTRB(
                12,
                _FolderShape.tabHeight + 6,
                12,
                11,
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    topic.name,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: AppTokens.topicTitle,
                  ),
                  const SizedBox(height: 4),
                  Expanded(
                    child: Text(
                      (preview?.trim().isNotEmpty ?? false) ? preview! : '还没有内容',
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
        ),
      ),
    );
  }
}

/// 文件夹轮廓的几何计算，供裁剪与描边共用，保证两者完全重合。
///
/// 抽成一个类的原因：如果裁剪和描边各自算一遍路径，
/// 任何一处改了参数而漏改另一处，就会出现“填充和描边错位”的缝隙。
class _FolderShape {
  const _FolderShape({required this.size, required this.tabRatio});

  final Size size;
  final double tabRatio;

  /// 主体圆角。
  static const double bodyRadius = 14;

  /// 标签页左上角圆角。
  static const double tabRadius = 10;

  /// 标签页高度，也就是主体顶边所在的位置。
  /// 取 26 而不是 16：标签太矮时斜边只有几个像素，看起来就像一条毛边，
  /// 完全读不出“文件夹”的形状。
  static const double tabHeight = 26;

  /// 斜边宽度：从标签顶部往右下斜切的水平距离。
  static const double slant = 12;

  /// 斜边上端的圆润半径。
  /// 斜边与标签顶边原本是一个尖角，放大后看起来像被剪了一刀；
  /// 这里加一段曲线过渡，让转折处有“折纸边缘被压圆”的手感。
  static const double slantCorner = 8;

  /// 内凹圆角半径（斜边与主体顶边之间的过渡）。
  static const double notchRadius = 8;

  /// 标签页宽度（含斜边）。
  double get tabWidth =>
      (size.width * tabRatio).clamp(52.0, size.width - slant - 20);

  /// 斜边的长度。用来把圆角终点精确放回斜边上，
  /// 保证曲线和斜边在接点处方向一致，不会出现一个小折角。
  double get _slantLength => math.sqrt(slant * slant + tabHeight * tabHeight);

  /// 斜边方向的单位向量。
  double get _slantUx => slant / _slantLength;
  double get _slantUy => tabHeight / _slantLength;

  /// 完整的闭合路径。
  ///
  /// 从左上角出发顺时针画一圈，中途经过“标签顶边 → 斜边 → 内凹 → 主体顶边”，
  /// 全程只有一条线，所以描边是一条连续的轮廓，不会出现分段缝隙。
  Path build() {
    final width = size.width;
    final height = size.height;
    final tabRight = tabWidth;
    final slantStart = tabRight - slant;

    return Path()
      // ① 标签页左上圆角
      ..moveTo(0, tabRadius)
      ..quadraticBezierTo(0, 0, tabRadius, 0)
      // ② 标签顶边，提前一个圆角半径停下
      ..lineTo(slantStart - slantCorner, 0)
      // ③ 圆润转折：控制点就是原来的尖角位置，终点落在斜边上。
      //    曲线在起点处切线水平、在终点处切线沿斜边方向，
      //    因此两侧都是平滑衔接，读起来是一个被磨圆的角而不是两段直线相接。
      ..quadraticBezierTo(
        slantStart,
        0,
        slantStart + _slantUx * slantCorner,
        _slantUy * slantCorner,
      )
      // ④ 斜边剩余部分：往右下切到主体顶边
      ..lineTo(tabRight, tabHeight)
      // ⑤ 内凹折角：从斜边落点向右，先向上拱起一点（像纸张折痕），
      //    再平滑落回主体顶边。控制点放在落点右上方，
      //    曲线因此是先凸后凹的 S 形，比单纯的圆弧更像真实折痕。
      ..quadraticBezierTo(
        tabRight + notchRadius * 0.35,
        tabHeight - notchRadius * 1.1,
        tabRight + notchRadius * 1.6,
        tabHeight - notchRadius * 0.55,
      )
      // ⑥ 主体顶边
      ..lineTo(width - bodyRadius, tabHeight - notchRadius * 0.55)
      // ⑦ 主体右上圆角
      ..quadraticBezierTo(
        width,
        tabHeight - notchRadius * 0.55,
        width,
        tabHeight - notchRadius * 0.55 + bodyRadius,
      )
      // ⑧ 右边
      ..lineTo(width, height - bodyRadius)
      // ⑨⑩⑪ 右下、底部、左下、左上，全是普通圆角
      ..quadraticBezierTo(width, height, width - bodyRadius, height)
      ..lineTo(bodyRadius, height)
      ..quadraticBezierTo(0, height, 0, height - bodyRadius)
      ..close();
  }

  /// 标签页区域（用于单独填色）。
  ///
  /// 必须与 build() 的斜边圆润处理保持一致：
  /// 填充的边界和描边差一个像素，就会在圆角处露出一条白缝。
  Path buildTabArea() {
    final tabRight = tabWidth;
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

/// 按文件夹轮廓裁剪内容。
class _FolderClipper extends CustomClipper<Path> {
  const _FolderClipper({required this.tabRatio});

  final double tabRatio;

  @override
  Path getClip(Size size) => _FolderShape(size: size, tabRatio: tabRatio).build();

  @override
  bool shouldReclip(_FolderClipper oldClipper) =>
      oldClipper.tabRatio != tabRatio;
}

/// 沿文件夹轮廓描一条线，并把标签页区域填得比主体略深一点，
/// 形成“标签是折过来的一层纸”的层次。
class _FolderOutlinePainter extends CustomPainter {
  const _FolderOutlinePainter({required this.tabRatio});

  final double tabRatio;

  @override
  void paint(Canvas canvas, Size size) {
    final shape = _FolderShape(size: size, tabRatio: tabRatio);

    // 先填标签页：同一条轮廓内的一块区域，用略深的蓝做出“折过来的那一层”。
    // 因为标签高度（26）大于内容上边距之外的部分，
    // 内容从 26 以下开始，不会压在标签上。
    canvas.drawPath(
      shape.buildTabArea(),
      Paint()..color = AppTokens.folderTab,
    );

    // 再描一条完整的轮廓线，粗细 1。
    canvas.drawPath(
      shape.build(),
      Paint()
        ..style = PaintingStyle.stroke
        ..strokeWidth = 1
        ..color = AppTokens.folderBorder,
    );
  }

  @override
  bool shouldRepaint(_FolderOutlinePainter oldDelegate) =>
      oldDelegate.tabRatio != tabRatio;
}
