import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';

import '../auth/auth_controller.dart';

/// 个人信息页。
///
/// 展示登录账号、注册时间与会话有效期，并承担“退出登录”。
/// 本机资料库不会因为退出登录被清空：退出只影响云端微信消息同步。
class AccountPage extends ConsumerWidget {
  const AccountPage({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider).valueOrNull;
    final user = auth?.user;
    final theme = Theme.of(context);

    if (user == null) {
      return Scaffold(
        appBar: AppBar(title: const Text('个人信息')),
        body: const Center(child: Text('当前未登录')),
      );
    }

    final name = user.displayText;
    final initial = name.isEmpty ? '我' : name.characters.first;

    return Scaffold(
      appBar: AppBar(
        title: const Text('个人信息'),
        leading: IconButton(
          tooltip: '返回',
          onPressed: () => Navigator.of(context).pop(),
          icon: const Icon(Icons.arrow_back_rounded),
        ),
      ),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 18, 16, 32),
        children: [
          Container(
            padding: const EdgeInsets.symmetric(vertical: 24, horizontal: 18),
            decoration: BoxDecoration(
              color: theme.colorScheme.surface,
              borderRadius: BorderRadius.circular(18),
              border: Border.all(color: const Color(0xFFE6ECF4)),
            ),
            child: Column(
              children: [
                CircleAvatar(
                  radius: 32,
                  backgroundColor: const Color(0xFFE1EAF8),
                  child: Text(
                    initial,
                    style: const TextStyle(
                      fontSize: 26,
                      fontWeight: FontWeight.w700,
                      color: Color(0xFF284578),
                    ),
                  ),
                ),
                const SizedBox(height: 12),
                Text(
                  name,
                  style: theme.textTheme.titleMedium?.copyWith(
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 4),
                Text(
                  _maskEmail(user.email),
                  style: theme.textTheme.bodySmall?.copyWith(
                    color: const Color(0xFF526172),
                  ),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          Container(
            decoration: BoxDecoration(
              color: theme.colorScheme.surface,
              borderRadius: BorderRadius.circular(16),
              border: Border.all(color: const Color(0xFFE6ECF4)),
            ),
            child: Column(
              children: [
                _InfoRow(
                  label: '邮箱',
                  value: user.email ?? '未绑定',
                ),
                const Divider(height: 1, indent: 16, endIndent: 16),
                _InfoRow(
                  label: '注册时间',
                  value: DateFormat('yyyy 年 M 月 d 日').format(user.createdAt.toLocal()),
                ),
                const Divider(height: 1, indent: 16, endIndent: 16),
                _InfoRow(
                  label: '会话有效期',
                  value: auth?.expiresAt == null
                      ? '180 天'
                      : DateFormat('yyyy 年 M 月 d 日').format(auth!.expiresAt!.toLocal()),
                ),
              ],
            ),
          ),
          const SizedBox(height: 16),
          Container(
            padding: const EdgeInsets.all(14),
            decoration: BoxDecoration(
              color: const Color(0xFFEEF3FA),
              borderRadius: BorderRadius.circular(12),
            ),
            child: Text(
              '登录只用于微信消息同步。本机新增的文字与附件不上云，退出登录也不会删除。',
              style: theme.textTheme.bodySmall?.copyWith(
                color: const Color(0xFF526172),
                height: 1.6,
              ),
            ),
          ),
          const SizedBox(height: 28),
          OutlinedButton(
            onPressed: () => _confirmLogout(context, ref),
            style: OutlinedButton.styleFrom(
              minimumSize: const Size.fromHeight(48),
              foregroundColor: const Color(0xFFB23B3B),
              side: const BorderSide(color: Color(0xFFE7C4C4)),
              shape: RoundedRectangleBorder(
                borderRadius: BorderRadius.circular(12),
              ),
            ),
            child: const Text('退出登录'),
          ),
        ],
      ),
    );
  }

  Future<void> _confirmLogout(BuildContext context, WidgetRef ref) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (dialogContext) => AlertDialog(
        title: const Text('退出登录？'),
        content: const Text('退出后将停止同步微信消息，本机已有内容会保留。'),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(dialogContext).pop(false),
            child: const Text('取消'),
          ),
          FilledButton(
            onPressed: () => Navigator.of(dialogContext).pop(true),
            child: const Text('退出'),
          ),
        ],
      ),
    );
    if (confirmed != true || !context.mounted) return;

    await ref.read(authControllerProvider.notifier).logout();
    if (!context.mounted) return;
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(content: Text('已退出登录，本机内容已保留')),
    );
    Navigator.of(context).pop();
  }

  String _maskEmail(String? email) {
    if (email == null || email.isEmpty) {
      return '未绑定邮箱';
    }
    final at = email.indexOf('@');
    if (at <= 0) return email;
    final visible = email.substring(0, 1);
    return '$visible***${email.substring(at)}';
  }
}

class _InfoRow extends StatelessWidget {
  const _InfoRow({required this.label, required this.value});

  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 15),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: 84,
            child: Text(
              label,
              style: theme.textTheme.bodySmall?.copyWith(
                color: const Color(0xFF526172),
              ),
            ),
          ),
          Expanded(
            child: Text(
              value,
              textAlign: TextAlign.right,
              style: theme.textTheme.bodySmall?.copyWith(
                color: const Color(0xFF192638),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
