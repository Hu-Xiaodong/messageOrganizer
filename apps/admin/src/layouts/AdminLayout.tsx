import { useEffect, useMemo, useState } from 'react';
import { Dropdown } from 'antd';
import {
  AlertOutlined,
  AuditOutlined,
  BarChartOutlined,
  ControlOutlined,
  DashboardOutlined,
  DownOutlined,
  ExperimentOutlined,
  FileTextOutlined,
  HeartOutlined,
  KeyOutlined,
  LogoutOutlined,
  MessageOutlined,
  QuestionCircleOutlined,
  RobotOutlined,
  SafetyCertificateOutlined,
  ScheduleOutlined,
  SlidersOutlined,
  TagsOutlined,
  TeamOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { Outlet, useLocation, useNavigate } from 'react-router-dom';
import type { ReactNode } from 'react';
import { useAuth } from '../auth/AuthContext';
import type { AdminRole } from '../api/auth';

const ROLE_LABEL: Record<AdminRole, string> = {
  product: '产品',
  algorithm: '算法',
  support: '客服',
  data: '数据',
  admin: '管理员',
};

interface NavItem {
  key: string;
  label: string;
  icon: ReactNode;
  badge?: number;
}

interface NavGroup {
  label: string;
  children: NavItem[];
}

// 菜单分组与「管理后台-交互原型」保持一致：数据 / AI 管理 / 业务运营 / 系统。
// 这里用自定义导航而不是 Ant Design Menu：
// 原型侧栏是 214px 宽的浅色列表、悬停浅蓝底、当前项浅蓝底加粗，
// Antd 的 Menu 组件自带深色主题和内边距，覆写成本高于直接画。
// 交互能力（点击跳转、当前项高亮、分组标题）用普通 DOM 就能实现，无障碍属性也照写。
function buildMenu(role: AdminRole): NavGroup[] {
  const canSeeAi = ['product', 'algorithm', 'admin'].includes(role);
  const canSeeUsers = ['support', 'admin'].includes(role);
  const canSeeBusiness = role !== 'data';
  const isAdmin = role === 'admin';

  const groups: NavGroup[] = [
    {
      label: '数据',
      children: [
        { key: '/', label: '总览', icon: <DashboardOutlined /> },
        { key: '/metrics', label: '指标看板', icon: <BarChartOutlined /> },
        { key: '/quality', label: '判定质量台', icon: <SafetyCertificateOutlined /> },
      ],
    },
  ];

  if (canSeeAi) {
    groups.push({
      label: 'AI 管理',
      children: [
        { key: '/ai/thresholds', label: '归类阈值调试台', icon: <SlidersOutlined /> },
        { key: '/ai/models', label: '模型管理', icon: <RobotOutlined /> },
        { key: '/ai/prompts', label: 'Prompt 管理', icon: <FileTextOutlined /> },
        { key: '/ai/evals', label: '评测集与回归', icon: <ExperimentOutlined /> },
      ],
    });
  }

  if (canSeeBusiness) {
    const children: NavItem[] = [];
    if (canSeeUsers) {
      children.push({ key: '/users', label: '用户管理', icon: <TeamOutlined /> });
    }
    children.push({ key: '/classification', label: '分类治理', icon: <TagsOutlined /> });
    children.push({ key: '/wechat', label: '微信收件监控', icon: <MessageOutlined /> });
    if (isAdmin) {
      children.push({ key: '/audit-logs', label: '变更审计', icon: <AuditOutlined /> });
    }
    groups.push({ label: '业务运营', children });
  }

  const system: NavItem[] = [
    { key: '/system/flags', label: '开关与灰度', icon: <ControlOutlined /> },
    { key: '/system/alerts', label: '告警与值班', icon: <AlertOutlined /> },
  ];
  if (isAdmin) {
    system.push(
      { key: '/system/accounts', label: '账号与权限', icon: <UserOutlined /> },
      { key: '/system/api-keys', label: '鉴权与密钥', icon: <KeyOutlined /> },
      { key: '/system/jobs', label: '定时任务', icon: <ScheduleOutlined /> },
    );
  }
  system.push(
    { key: '/system/health', label: '系统健康', icon: <HeartOutlined /> },
    { key: '/help', label: '帮助与支持', icon: <QuestionCircleOutlined /> },
  );
  groups.push({ label: '系统', children: system });

  return groups;
}

// 数字时钟：原型顶栏显示“当前时间”，让人一眼知道数据页是活的。
// 每 30 秒刷新一次即可：原型只显示到分钟，不需要秒级更新。
function useClock(): string {
  const [now, setNow] = useState(() => new Date());
  useEffect(() => {
    const timer = window.setInterval(() => setNow(new Date()), 30_000);
    // 组件卸载时清掉定时器，避免切换页面后还在后台跑。
    return () => window.clearInterval(timer);
  }, []);
  return now.toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit',
    hour12: false,
  });
}

export function AdminLayout() {
  const navigate = useNavigate();
  const location = useLocation();
  const { admin, logout } = useAuth();
  const clock = useClock();

  const role = admin?.role ?? 'support';
  const groups = useMemo(() => buildMenu(role), [role]);
  const allKeys = groups.flatMap((group) => group.children.map((item) => item.key));

  // 当前项：先精确匹配，再按前缀匹配（例如详情页 /users/xxx 仍高亮用户管理）。
  const selectedKey =
    allKeys.find((key) => key === location.pathname) ??
    allKeys.find((key) => key !== '/' && location.pathname.startsWith(key)) ??
    '/';

  const displayName = admin?.display_name ?? admin?.email ?? '';
  const avatarText = displayName ? displayName.slice(0, 1).toUpperCase() : '管';

  const handleLogout = async () => {
    await logout();
    navigate('/login', { replace: true });
  };

  return (
    <div className="mo-shell">
      <header className="mo-topbar">
        <div className="mo-brand">
          <span className="mo-brand-mark">记</span>
          个人文档助手 · 管理后台
        </div>
        <span className="mo-env-tag">灰度环境</span>
        <div className="mo-topbar-spacer" />
        <div className="mo-topbar-meta">
          <span className="mo-live-dot">自动归类在线</span>
          <span className="mo-role-chip">{ROLE_LABEL[role]}</span>
          <span className="mo-mono" style={{ color: 'inherit' }}>
            {clock}
          </span>
          <Dropdown
            menu={{
              items: [
                {
                  key: 'logout',
                  icon: <LogoutOutlined />,
                  label: '退出登录',
                  danger: true,
                },
              ],
              onClick: ({ key }) => {
                if (key === 'logout') {
                  void handleLogout();
                }
              },
            }}
          >
            <button type="button" className="mo-btn mo-btn-ghost mo-btn-sm">
              退出 <DownOutlined style={{ fontSize: 10 }} />
            </button>
          </Dropdown>
          <span className="mo-avatar-chip" title={displayName}>
            {avatarText}
          </span>
        </div>
      </header>

      <div className="mo-body">
        <nav className="mo-sidebar" aria-label="后台导航">
          {groups.map((group) => (
            <div key={group.label}>
              <div className="mo-nav-group">{group.label}</div>
              {group.children.map((item) => (
                <button
                  key={item.key}
                  type="button"
                  className="mo-nav-item"
                  aria-current={item.key === selectedKey ? 'page' : undefined}
                  onClick={() => navigate(item.key)}
                >
                  <span className="mo-nav-glyph">{item.icon}</span>
                  {item.label}
                  {item.badge ? (
                    <span className="mo-nav-badge is-red">{item.badge}</span>
                  ) : null}
                </button>
              ))}
            </div>
          ))}
        </nav>

        <main className="mo-main">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
