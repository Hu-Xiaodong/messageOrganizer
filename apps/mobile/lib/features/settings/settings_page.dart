import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/theme/app_tokens.dart';
import '../auth/auth_controller.dart';
import '../auth/auth_models.dart';
import '../auth/login_page.dart';
import '../wechat/wechat_api.dart';
import '../wechat/wechat_binding_page.dart';
import '../wechat/wechat_models.dart';
import 'account_page.dart';
import 'local_storage_page.dart';

/// 设置页。
///
/// 视觉对照交互原型：这块页面是整屏的“浅蓝渐变标题区 + 一张白色分组卡片”。
/// - 左上角「‹ 消息」是返回入口，说明设置由消息页进入，不是底部导航的 Tab；
/// - 标题「设置」26px；
/// - 下面的白卡片把三个入口放在一起（本地存储 / 微信收件 / 登录），
///   条目左侧是 34×34 的圆角图标块，右侧是灰色箭头，中间用内缩细线分隔。
///
/// 业务说明：M1 起“登录”是真实功能；M2 起微信收件接入真实绑定状态；
/// M5 的本地存储包含资料库位置、附件下载、备份恢复与目录迁移。
class SettingsPage extends ConsumerWidget {
  const SettingsPage({super.key, this.onBack});

  /// 返回上一页。传了就用页面内的「‹ 消息」返回，不传则退回系统返回。
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final authState = ref.watch(authControllerProvider);
    final user = authState.valueOrNull?.user;
    final wechatStatus = ref.watch(wechatStatusProvider);
    final width = MediaQuery.sizeOf(context).width;
    final gutter = AppTokens.gutter(width);

    return ListView(
      padding: EdgeInsets.zero,
      children: [
        Container(
          padding: EdgeInsets.fromLTRB(gutter - 6, 8, gutter, 14),
          decoration: const BoxDecoration(
            gradient: LinearGradient(
              begin: Alignment.topLeft,
              end: Alignment.bottomRight,
              colors: [AppTokens.headerWash, AppTokens.paper],
              stops: [0, 0.88],
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              // 返回按钮：原型是「‹ 消息」，图标 + 文字，热区足够大。
              InkWell(
                onTap: onBack ?? () => Navigator.of(context).maybePop(),
                borderRadius: BorderRadius.circular(AppTokens.radiusControl),
                child: Padding(
                  padding: const EdgeInsets.symmetric(vertical: 6, horizontal: 6),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      const Icon(
                        Icons.chevron_left_rounded,
                        size: 18,
                        color: AppTokens.accent,
                      ),
                      Text(
                        '消息',
                        style: AppTokens.button.copyWith(color: AppTokens.accent),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 4),
              Padding(
                padding: const EdgeInsets.only(left: 6),
                child: Text('设置', style: AppTokens.pageTitle),
              ),
            ],
          ),
        ),
        Padding(
          padding: EdgeInsets.fromLTRB(gutter, 14, gutter, 24),
          child: _SettingsCard(
            children: [
              _SettingsTile(
                icon: Icons.folder_outlined,
                title: '本地存储',
                subtitle: 'App 默认目录',
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute(builder: (_) => const LocalStoragePage()),
                ),
              ),
              _SettingsTile(
                icon: Icons.chat_bubble_outline_rounded,
                title: '微信收件',
                subtitle: _wechatSubtitle(user, wechatStatus),
                tone: _TileTone.green,
                onTap: () async {
                  await Navigator.of(context).push(
                    MaterialPageRoute(builder: (_) => const WechatBindingPage()),
                  );
                  ref.invalidate(wechatStatusProvider);
                },
              ),
              _SettingsTile(
                icon: Icons.login_rounded,
                title: user == null ? '登录' : '个人信息',
                subtitle: user == null
                    ? '登录前可在本机使用'
                    : '${user.displayText} · ${_maskEmail(user.email)}',
                onTap: () => _handleAccount(context, user),
              ),
            ],
          ),
        ),
        Center(
          child: Text(
            '个人文档助手 0.1.0 · M5 本地存储与备份',
            style: AppTokens.caption.copyWith(color: const Color(0xFF9AA6B4)),
          ),
        ),
        const SizedBox(height: 16),
      ],
    );
  }

  String _maskEmail(String? email) {
    if (email == null || email.isEmpty) return '未绑定邮箱';
    final at = email.indexOf('@');
    if (at <= 0) return email;
    return '${email.substring(0, 1)}***${email.substring(at)}';
  }

  String _wechatSubtitle(UserProfile? user, AsyncValue<WechatBindingStatus?> status) {
    if (user == null) {
      return '登录后可绑定微信收件';
    }
    return status.when(
      data: (value) {
        switch (value?.status) {
          case 'qr_wait':
            return '等待在微信确认';
          case 'qr_expired':
            return '二维码已过期，点击重新获取';
          case 'pending_verify':
            return '已绑定 · 待验证';
          case 'active':
            return value?.isRateLimited == true ? '收件暂停（限流）' : '收件正常';
          case 'expired':
            return '需重新授权';
          default:
            return '未绑定';
        }
      },
      loading: () => '正在读取绑定状态…',
      error: (_, _) => '绑定后自动收取微信转发的消息',
    );
  }

  Future<void> _handleAccount(BuildContext context, UserProfile? user) async {
    if (user == null) {
      final loggedIn = await Navigator.of(context)
          .push<bool>(MaterialPageRoute(builder: (_) => const LoginPage()));
      if (loggedIn == true && context.mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('已登录，正在同步微信消息')));
      }
      return;
    }

    await Navigator.of(context)
        .push<void>(MaterialPageRoute(builder: (_) => const AccountPage()));
  }
}

/// 设置分组卡片：白底、16px 圆角，条目之间用内缩 62px 的细线分隔。
class _SettingsCard extends StatelessWidget {
  const _SettingsCard({required this.children});

  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: BoxDecoration(
        color: AppTokens.surface,
        borderRadius: BorderRadius.circular(AppTokens.radiusCard),
      ),
      clipBehavior: Clip.antiAlias,
      child: Column(
        children: [
          for (var i = 0; i < children.length; i++) ...[
            children[i],
            if (i != children.length - 1)
              const Divider(
                height: 1,
                thickness: 1,
                indent: 62,
                color: AppTokens.separator,
              ),
          ],
        ],
      ),
    );
  }
}

enum _TileTone { accent, green }

/// 单个设置条目。
///
/// 为什么不用 ListTile：ListTile 的左右内边距、图标尺寸、字重都固定，
/// 调成原型的“34px 圆角图标块 + 13px 标题 + 12px 副标题 + 16px 右箭头”要反复覆写。
class _SettingsTile extends StatelessWidget {
  const _SettingsTile({
    required this.icon,
    required this.title,
    required this.subtitle,
    required this.onTap,
    this.tone = _TileTone.accent,
  });

  final IconData icon;
  final String title;
  final String subtitle;
  final VoidCallback onTap;
  final _TileTone tone;

  @override
  Widget build(BuildContext context) {
    final (bg, fg) = switch (tone) {
      _TileTone.accent => (AppTokens.nested, AppTokens.accent),
      _TileTone.green => (AppTokens.greenSoft, AppTokens.green),
    };
    return InkWell(
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.fromLTRB(14, 13, 12, 13),
        child: Row(
          children: [
            Container(
              width: AppTokens.topicIconSize,
              height: AppTokens.topicIconSize,
              decoration: BoxDecoration(
                color: bg,
                borderRadius: BorderRadius.circular(AppTokens.radiusIcon),
              ),
              child: Icon(icon, size: 17, color: fg),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    title,
                    style: const TextStyle(
                      color: AppTokens.ink,
                      fontSize: 13,
                      fontWeight: FontWeight.w600,
                    ),
                  ),
                  const SizedBox(height: 2),
                  Text(
                    subtitle,
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: AppTokens.caption,
                  ),
                ],
              ),
            ),
            const Icon(Icons.chevron_right_rounded, size: 18, color: AppTokens.secondary),
          ],
        ),
      ),
    );
  }
}
