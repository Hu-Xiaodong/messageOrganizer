import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/theme/app_tokens.dart';
import '../entry/entry_composer_page.dart';
import '../inbox/inbox_page.dart';
import '../library/library_providers.dart';
import '../settings/settings_page.dart';
import '../topics/topics_page.dart';

/// 应用主框架。
///
/// 与交互原型保持一致的一处关键差异：原型没有传统 AppBar。
/// 每个页面自带一块“浅蓝渐变标题区”（消息 / 归类 / 设置），标题大字直接写在页面里。
/// 所以这里 Scaffold 不挂 appBar，让页面自己画头部；
/// 底部则是“浮动工具条 + 两格底部导航”，而不是 Material 的三格 NavigationBar。
///
/// 结构：
///   body = 当前页面（IndexedStack 保留滚动位置）
///   bottom = 悬浮胶囊按钮组（账户 / 新增） + 消息 / 归类 两格导航
class HomeShell extends ConsumerStatefulWidget {
  const HomeShell({super.key});

  @override
  ConsumerState<HomeShell> createState() => _HomeShellState();
}

class _HomeShellState extends ConsumerState<HomeShell> {
  /// 当前主页面：0 消息，1 归类。
  int _currentIndex = 0;

  /// 设置页是叠在主页面上的一层，不是底部导航里的 Tab。
  /// 原型里设置页左上角有「‹ 消息」返回，说明它由消息页进入。
  bool _showSettings = false;

  Future<void> _openComposer() async {
    final saved = await Navigator.of(context).push<bool>(
      MaterialPageRoute(builder: (_) => const EntryComposerPage()),
    );
    if (saved == true && mounted) {
      ScaffoldMessenger.of(context)
        ..hideCurrentSnackBar()
        ..showSnackBar(const SnackBar(content: Text('已保存到本机')));
    }
  }

  @override
  Widget build(BuildContext context) {
    final sync = ref.watch(syncControllerProvider);
    final width = MediaQuery.sizeOf(context).width;
    final gutter = AppTokens.gutter(width);

    if (_showSettings) {
      return Scaffold(
        backgroundColor: AppTokens.paper,
        body: SafeArea(
          bottom: false,
          child: SettingsPage(
            onBack: () => setState(() => _showSettings = false),
          ),
        ),
      );
    }

    return Scaffold(
      backgroundColor: AppTokens.paper,
      body: SafeArea(
        bottom: false,
        child: Column(
          children: [
            if (sync.isSyncing) const LinearProgressIndicator(minHeight: 2),
            Expanded(
              child: IndexedStack(
                index: _currentIndex,
                children: [
                  InboxPage(onOpenSettings: () => setState(() => _showSettings = true)),
                  const TopicsPage(),
                ],
              ),
            ),
          ],
        ),
      ),
      bottomNavigationBar: AppBottomBar(
        gutter: gutter,
        selectedIndex: _currentIndex,
        onSelect: (index) => setState(() => _currentIndex = index),
        onAccount: () => setState(() => _showSettings = true),
        onAdd: _openComposer,
      ),
    );
  }
}

/// 底部区域：上面一条悬浮胶囊工具条，下面是两格导航。
///
/// 为什么自绘而不是用 NavigationBar：
/// 原型里工具条是悬浮在内容之上的胶囊（白底、描边、大圆角、投影），
/// 下面是“选中的图标包在浅蓝胶囊里”的两格导航。Material 的 NavigationBar
/// 固定三格且指示器样式不同，覆写成本高于直接画。
///
/// 公开给测试使用：组件测试里没法渲染整个 HomeShell（它会订阅数据库），
/// 但可以直接渲染这一块来验证“两格导航 + 新增按钮”的结构没有再被改回去。
class AppBottomBar extends StatelessWidget {
  const AppBottomBar({
    super.key,
    required this.gutter,
    required this.selectedIndex,
    required this.onSelect,
    required this.onAccount,
    required this.onAdd,
  });

  final double gutter;
  final int selectedIndex;
  final ValueChanged<int> onSelect;
  final VoidCallback onAccount;
  final VoidCallback onAdd;

  @override
  Widget build(BuildContext context) {
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        // 悬浮工具条：原型宽 min(190px, 100%)，居中，白色胶囊。
        Padding(
          padding: EdgeInsets.only(bottom: 9, left: gutter, right: gutter),
          child: Container(
            width: 190,
            padding: const EdgeInsets.symmetric(horizontal: 5, vertical: 3),
            decoration: BoxDecoration(
              color: AppTokens.surface,
              border: Border.all(color: AppTokens.separator),
              borderRadius: BorderRadius.circular(999),
              boxShadow: AppTokens.cardShadow,
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Expanded(
                  child: _ToolButton(
                    icon: Icons.person_outline_rounded,
                    filled: false,
                    tooltip: '账户与设置',
                    onTap: onAccount,
                  ),
                ),
                Expanded(
                  child: _ToolButton(
                    icon: Icons.add_rounded,
                    filled: true,
                    tooltip: '新增内容',
                    onTap: onAdd,
                  ),
                ),
              ],
            ),
          ),
        ),
        Container(
          color: AppTokens.surface,
          child: SafeArea(
            top: false,
            child: SizedBox(
              height: 56,
              child: Row(
                children: [
                  Expanded(
                    child: _NavItem(
                      label: '消息',
                      icon: Icons.inbox_outlined,
                      selectedIcon: Icons.inbox_rounded,
                      selected: selectedIndex == 0,
                      onTap: () => onSelect(0),
                    ),
                  ),
                  Expanded(
                    child: _NavItem(
                      label: '归类',
                      icon: Icons.folder_outlined,
                      selectedIcon: Icons.folder_rounded,
                      selected: selectedIndex == 1,
                      onTap: () => onSelect(1),
                    ),
                  ),
                ],
              ),
            ),
          ),
        ),
      ],
    );
  }
}

class _ToolButton extends StatelessWidget {
  const _ToolButton({
    required this.icon,
    required this.filled,
    required this.tooltip,
    required this.onTap,
  });

  final IconData icon;
  final bool filled;
  final String tooltip;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    return Tooltip(
      message: tooltip,
      child: InkResponse(
        onTap: onTap,
        radius: 26,
        child: SizedBox(
          height: AppTokens.floatingToolHeight,
          child: Center(
            child: Container(
              width: 30,
              height: 30,
              decoration: BoxDecoration(
                color: filled ? AppTokens.accent : AppTokens.accentSoft,
                shape: BoxShape.circle,
              ),
              child: Icon(
                icon,
                size: 18,
                color: filled ? AppTokens.onAccent : AppTokens.accent,
              ),
            ),
          ),
        ),
      ),
    );
  }
}

class _NavItem extends StatelessWidget {
  const _NavItem({
    required this.label,
    required this.icon,
    required this.selectedIcon,
    required this.selected,
    required this.onTap,
  });

  final String label;
  final IconData icon;
  final IconData selectedIcon;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final color = selected ? AppTokens.accent : AppTokens.secondary;
    return InkWell(
      onTap: onTap,
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          // 原型选中态是“图标外面包一层 46×25 的浅蓝胶囊”。
          Container(
            width: 46,
            height: 25,
            decoration: BoxDecoration(
              color: selected ? AppTokens.accentSoft : Colors.transparent,
              borderRadius: BorderRadius.circular(999),
            ),
            child: Icon(selected ? selectedIcon : icon, size: 17, color: color),
          ),
          const SizedBox(height: 2),
          Text(
            label,
            style: TextStyle(
              fontSize: 12,
              height: 1.2,
              color: color,
              fontWeight: selected ? FontWeight.w600 : FontWeight.w400,
            ),
          ),
        ],
      ),
    );
  }
}
