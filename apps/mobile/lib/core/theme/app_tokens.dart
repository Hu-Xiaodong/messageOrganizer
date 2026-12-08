import 'package:flutter/material.dart';

/// 移动端设计令牌。
///
/// 为什么单独定义一组常量而不是直接用 Material 的 ColorScheme：
/// 移动端交互原型使用了一套固定的浅色色板（页面底色 #F6F8FC、卡片白、深靛蓝主色 #284578、
/// 琥珀色提示、绿色成功），Material 3 由种子色推导出来的色板会让次级文字、容器色产生偏差。
/// 把原型里用到的颜色、圆角、间距、字号集中在这里，页面只引用这些名字，
/// 后面调整设计或做深色模式时只改这一处。
///
/// 命名与后台样式变量保持一致（paper / surface / ink / accent …），方便两端对照维护。
class AppTokens {
  const AppTokens._();

  // ---------- 颜色 ----------

  /// 页面底色。比纯白略偏蓝，卡片浮在上面才有层次。
  static const Color paper = Color(0xFFF6F8FC);

  /// 卡片、列表容器底色。
  static const Color surface = Color(0xFFFFFFFF);

  /// 顶部标题区的渐变起始色，原型用“从浅蓝过渡到底色”的横向渐变。
  static const Color headerWash = Color(0xFFE6EEF9);

  /// 次级容器底色：分段开关的轨道、图标块、内嵌卡片。
  static const Color nested = Color(0xFFEEF3FA);

  /// 分割线与卡片描边。
  static const Color separator = Color(0xFFE5EAF1);

  /// 主文字色。
  static const Color ink = Color(0xFF192638);

  /// 次要文字：时间、来源、说明。
  static const Color secondary = Color(0xFF526172);

  /// 主色：深靛蓝。主按钮、选中态、可点击文字。
  static const Color accent = Color(0xFF284578);

  /// 主色上的文字色。
  static const Color onAccent = Color(0xFFFFFFFF);

  /// 主色浅底：选中背景、图标块底色。
  static const Color accentSoft = Color(0xFFE1EAF8);

  /// 文件夹卡片主体渐变的落点色。
  /// 从纯白过渡到这一档极浅蓝，让卡片有轻微的“纸面起伏”，
  /// 而不是死板的一块纯白。
  static const Color folderBody = Color(0xFFF7FAFF);

  /// 文件夹标签页填充色。
  /// 比主体深一档，用来区分“折过来的那一层”。
  /// 选主色的浅调而不是灰蓝，是因为白卡片配一点颜色才读得出“文件夹”，
  /// 纯灰会让整排卡片看起来像一排表单。
  static const Color folderTab = Color(0xFFBBCEE9);

  /// 文件夹轮廓描边色。
  /// 与标签同色系但更深一点，让轮廓在浅蓝背景上清晰可见，
  /// 同时不抢主色（主色留给按钮与选中态）。
  static const Color folderBorder = Color(0xFFB9CCE6);

  /// 琥珀色：待审核、文件类图标、需要注意的提示。
  static const Color amber = Color(0xFF80502B);

  /// 琥珀浅底。
  static const Color amberSoft = Color(0xFFF8EEE4);

  /// 绿色：微信来源、成功状态。
  static const Color green = Color(0xFF24634E);

  /// 绿色浅底。
  static const Color greenSoft = Color(0xFFE4F3EC);

  /// 危险色：删除、错误提示。
  static const Color danger = Color(0xFFA12B24);

  /// 危险浅底。
  static const Color dangerSoft = Color(0xFFFBECEA);

  /// 卡片阴影。原型是很淡的一层，只用大模糊半径、低透明度，避免“发灰”。
  static const List<BoxShadow> cardShadow = [
    BoxShadow(color: Color(0x141A305C), blurRadius: 20, offset: Offset(0, 5)),
  ];

  // ---------- 圆角 ----------

  /// 卡片圆角。原型是 16px。
  static const double radiusCard = 16;

  /// 分段开关轨道圆角。原型 13px。
  static const double radiusSegment = 13;

  /// 小控件圆角：按钮、输入框。原型 9px。
  static const double radiusControl = 9;

  /// 图标块圆角。原型 10px。
  static const double radiusIcon = 10;

  // ---------- 尺寸 ----------

  /// 条目图标块宽。原型 33×34。
  static const double entryIconWidth = 33;

  /// 条目图标块高。
  static const double entryIconHeight = 34;

  /// 分类卡片图标块边长。原型 34。
  static const double topicIconSize = 34;

  /// 分类卡片最小高度。原型 128。
  static const double topicCardMinHeight = 128;

  /// 浮动工具条高度。原型内按钮 44，外层内边距 3。
  static const double floatingToolHeight = 44;

  /// 底部导航按钮最小高度。原型 49。
  static const double navItemMinHeight = 49;

  /// 页面左右内边距。原型用 clamp(14px, 5vw, 24px)。
  static double gutter(double width) => (width * 0.05).clamp(14.0, 24.0);

  // ---------- 字号 ----------

  /// 页面大标题。原型 26px、字重 720、字距 -0.035em。
  static const TextStyle pageTitle = TextStyle(
    color: ink,
    fontSize: 26,
    height: 1.15,
    fontWeight: FontWeight.w700,
    letterSpacing: -0.9,
  );

  /// 消息标题。原型 14px、字重 650。
  static const TextStyle messageTitle = TextStyle(
    color: ink,
    fontSize: 14,
    height: 1.45,
    fontWeight: FontWeight.w600,
  );

  /// 分类名。原型 15px。
  static const TextStyle topicTitle = TextStyle(
    color: ink,
    fontSize: 15,
    height: 1.4,
    fontWeight: FontWeight.w600,
  );

  /// 说明文字、时间、来源。原型 12px。
  static const TextStyle caption = TextStyle(
    color: secondary,
    fontSize: 12,
    height: 1.45,
  );

  /// 按钮文字。原型 13px。
  static const TextStyle button = TextStyle(
    fontSize: 13,
    fontWeight: FontWeight.w600,
  );
}
