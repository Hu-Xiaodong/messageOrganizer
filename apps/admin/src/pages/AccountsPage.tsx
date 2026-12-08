import { useCallback, useEffect, useState } from 'react';
import { App, Dropdown, Form, Input, Modal, Select } from 'antd';
import { ApiError } from '../api/http';
import {
  createAdmin,
  fetchAdmins,
  fetchAdminSessions,
  resetAdminPassword,
  resetAdminTotp,
  revokeAdminSession,
  updateAdmin,
} from '../api/system';
import type { AdminAccount, AdminSession } from '../api/system';
import { formatDateTime } from '../components/AdminWidgets';
import { useAuth } from '../auth/AuthContext';

// 账号与权限：严格对照原型的 accounts 页面。
// 结构：页面头（新建账号）→ 左账号列表、右角色权限矩阵 → 下方“我的会话”。
//
// 角色权限矩阵是原型里最有价值的一块：它把“每个角色能做什么”一次说清楚，
// 避免面试时只能口头描述。矩阵内容与后端 require_roles 的实际配置保持一致。

const ROLE_OPTIONS = [
  { value: 'product', label: '产品' },
  { value: 'algorithm', label: '算法' },
  { value: 'support', label: '客服/运营' },
  { value: 'data', label: '数据' },
  { value: 'admin', label: '管理员' },
];

const ROLE_LABEL: Record<string, string> = Object.fromEntries(
  ROLE_OPTIONS.map((item) => [item.value, item.label]),
);

// 权限矩阵：行是能力，列是五种角色。
// 单元格用符号表达授权程度：√ 有权限，— 无权限，“只读”表示可以看不能改。
type Cell = '✓' | '—' | '只读' | '草稿' | '确认' | '待激活';

interface MatrixRow {
  ability: string;
  product: Cell;
  algorithm: Cell;
  support: Cell;
  data: Cell;
  admin: Cell;
}

const MATRIX: MatrixRow[] = [
  { ability: '看指标', product: '✓', algorithm: '✓', support: '✓', data: '✓', admin: '✓' },
  { ability: '判定质量台', product: '✓', algorithm: '✓', support: '✓', data: '—', admin: '✓' },
  { ability: '调阈值 / 灰度', product: '✓', algorithm: '草稿', support: '—', data: '—', admin: '✓' },
  { ability: 'Prompt 发布', product: '确认', algorithm: '✓', support: '—', data: '—', admin: '✓' },
  { ability: '模型路由', product: '—', algorithm: '✓', support: '—', data: '—', admin: '✓' },
  { ability: '分类合并', product: '✓', algorithm: '—', support: '只读', data: '—', admin: '✓' },
  { ability: '角色 / 密钥', product: '—', algorithm: '—', support: '—', data: '—', admin: '✓' },
];

const ROLE_KEYS: Array<keyof Omit<MatrixRow, 'ability'>> = [
  'product',
  'algorithm',
  'support',
  'data',
  'admin',
];

function accountStatus(status: string): { cls: string; text: string } {
  switch (status) {
    case 'active':
      return { cls: 'mo-tag-green', text: '正常' };
    case 'disabled':
      return { cls: 'mo-tag-red', text: '已禁用' };
    default:
      return { cls: 'mo-tag-gray', text: status };
  }
}

export function AccountsPage() {
  const { message, modal } = App.useApp();
  const { admin: currentAdmin } = useAuth();
  const [accounts, setAccounts] = useState<AdminAccount[]>([]);
  const [sessions, setSessions] = useState<AdminSession[]>([]);
  const [loading, setLoading] = useState(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [form] = Form.useForm();
  const [roleTarget, setRoleTarget] = useState<AdminAccount | null>(null);
  const [roleValue, setRoleValue] = useState('product');
  const [tempPassword, setTempPassword] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [accountResult, sessionResult] = await Promise.all([
        fetchAdmins(),
        fetchAdminSessions(),
      ]);
      setAccounts(accountResult.items);
      setSessions(sessionResult.items);
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '账号数据加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleCreate = async () => {
    try {
      const values = await form.validateFields();
      setCreating(true);
      await createAdmin(values);
      message.success('账号已创建，请通知本人绑定验证器');
      setCreateOpen(false);
      form.resetFields();
      await load();
    } catch (error) {
      if (error instanceof ApiError) {
        message.error(error.message);
      }
    } finally {
      setCreating(false);
    }
  };

  const handleStatus = (account: AdminAccount) => {
    const disabling = account.status === 'active';
    modal.confirm({
      title: disabling ? '禁用后台账号' : '恢复后台账号',
      content: disabling
        ? '禁用后该账号全部会话立即失效，其创建的 API Key 也会被撤销。'
        : '恢复后该账号可以重新登录。',
      okText: disabling ? '确认禁用' : '确认恢复',
      okType: disabling ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        try {
          await updateAdmin(account.admin_id, { status: disabling ? 'disabled' : 'active' });
          message.success(disabling ? '已禁用' : '已恢复');
          await load();
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '操作失败');
        }
      },
    });
  };

  const handleRole = async () => {
    if (!roleTarget) return;
    try {
      await updateAdmin(roleTarget.admin_id, { role: roleValue });
      message.success('角色已更新');
      setRoleTarget(null);
      await load();
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '修改失败');
    }
  };

  const handleResetPassword = (account: AdminAccount) => {
    modal.confirm({
      title: '重置密码',
      content: `将为 ${account.email} 生成一次性临时密码，并撤销其全部会话。临时密码只显示一次。`,
      okText: '确认重置',
      cancelText: '取消',
      onOk: async () => {
        try {
          const result = await resetAdminPassword(account.admin_id);
          setTempPassword(result.temporary_password);
          await load();
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '重置失败');
        }
      },
    });
  };

  const handleResetTotp = (account: AdminAccount) => {
    modal.confirm({
      title: '重置验证器',
      content: `将清除 ${account.email} 的验证器绑定并撤销全部会话；下次登录需重新绑定。`,
      okText: '确认重置',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await resetAdminTotp(account.admin_id);
          message.success('验证器已重置');
          await load();
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '重置失败');
        }
      },
    });
  };

  const handleRevokeSession = (session: AdminSession) => {
    modal.confirm({
      title: '强制下线',
      content: `将立即撤销 ${session.admin_email} 当前会话。`,
      okText: '确认下线',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await revokeAdminSession(session.session_id);
          message.success('会话已撤销');
          await load();
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '操作失败');
        }
      },
    });
  };

  const cellStyle = (cell: Cell) => {
    if (cell === '✓') return { color: 'var(--mo-green)', fontWeight: 700 };
    if (cell === '—') return { color: 'var(--mo-secondary)' };
    return { color: 'var(--mo-amber)', fontWeight: 600, fontSize: 11 };
  };

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>账号与权限</h1>
          <p>不开放自助注册；禁用账号即撤销全部会话与密钥。</p>
        </div>
        <div className="mo-page-actions">
          <button
            type="button"
            className="mo-btn mo-btn-sm mo-btn-primary"
            onClick={() => setCreateOpen(true)}
          >
            新建账号
          </button>
        </div>
      </div>

      <div className="mo-split-2" style={{ marginBottom: 14, alignItems: 'start' }}>
        <div className="mo-card">
          <div className="mo-card-head">
            <h2>账号列表</h2>
            <span className="mo-sub">共 {accounts.length} 个</span>
          </div>
          <table className="mo-table">
            <thead>
              <tr>
                <th>账号</th>
                <th>角色</th>
                <th>TOTP</th>
                <th>最近登录</th>
                <th>状态</th>
                <th>操作</th>
              </tr>
            </thead>
            <tbody>
              {loading ? (
                <tr>
                  <td colSpan={6} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                    正在加载…
                  </td>
                </tr>
              ) : (
                accounts.map((account) => {
                  const isSelf = account.admin_id === currentAdmin?.admin_id;
                  const tag = accountStatus(account.status);
                  return (
                    <tr key={account.admin_id}>
                      <td>
                        <div>{account.display_name ?? account.email}</div>
                        {account.display_name && (
                          <div className="mo-mono" style={{ color: 'var(--mo-secondary)' }}>
                            {account.email}
                          </div>
                        )}
                        {isSelf && (
                          <span className="mo-tag mo-tag-accent" style={{ marginTop: 2 }}>
                            我
                          </span>
                        )}
                      </td>
                      <td style={{ whiteSpace: 'nowrap' }}>
                        <span className="mo-tag mo-tag-gray">
                          {ROLE_LABEL[account.role] ?? account.role}
                        </span>
                      </td>
                      <td>
                        <span
                          className={`mo-tag ${
                            account.totp_bound ? 'mo-tag-green' : 'mo-tag-amber'
                          }`}
                        >
                          {account.totp_bound ? '已绑定' : '未绑定'}
                        </span>
                      </td>
                      <td>{formatDateTime(account.last_login_at)}</td>
                      <td>
                        <span className={`mo-tag ${tag.cls}`}>{tag.text}</span>
                      </td>
                      <td>
                        {/* 操作列用「省略号 + 下拉」而不是四个并排按钮：
                            账号表本身列多，四个按钮会把操作列撑到两行，
                            而且四个动作都不常用，藏在菜单里更清爽。 */}
                        <Dropdown
                          menu={{
                            items: [
                              {
                                key: 'role',
                                label: '调整角色',
                                disabled: isSelf,
                              },
                              {
                                key: 'status',
                                label: account.status === 'active' ? '禁用账号' : '恢复账号',
                                disabled: isSelf,
                                danger: account.status === 'active',
                              },
                              { type: 'divider' as const },
                              { key: 'password', label: '重置密码' },
                              { key: 'totp', label: '重置验证器', danger: true },
                            ],
                            onClick: ({ key }) => {
                              if (key === 'role') {
                                setRoleTarget(account);
                                setRoleValue(account.role);
                              } else if (key === 'status') {
                                handleStatus(account);
                              } else if (key === 'password') {
                                handleResetPassword(account);
                              } else if (key === 'totp') {
                                handleResetTotp(account);
                              }
                            },
                          }}
                        >
                          <button type="button" className="mo-btn mo-btn-sm">
                            操作 ⋯
                          </button>
                        </Dropdown>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        <div className="mo-card">
          <div className="mo-card-head">
            <h2>角色权限矩阵</h2>
            <span className="mo-sub">最小权限原则</span>
          </div>
          <table className="mo-table">
            <thead>
              <tr>
                <th>能力</th>
                {ROLE_KEYS.map((key) => (
                  <th key={key} style={{ textAlign: 'center' }}>
                    {ROLE_LABEL[key]}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {MATRIX.map((row) => (
                <tr key={row.ability}>
                  <td>{row.ability}</td>
                  {ROLE_KEYS.map((key) => (
                    <td key={key} style={{ textAlign: 'center', ...cellStyle(row[key]) }}>
                      {row[key]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>在线会话</h2>
          <span className="mo-sub">可强制下线 · 共 {sessions.length} 个</span>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th>账号</th>
              <th>IP 哈希</th>
              <th>客户端</th>
              <th>登录时间</th>
              <th>过期时间</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {sessions.length === 0 ? (
              <tr>
                <td colSpan={6} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  没有在线会话
                </td>
              </tr>
            ) : (
              sessions.map((session) => (
                <tr key={session.session_id}>
                  <td>
                    <div>{session.admin_name ?? session.admin_email}</div>
                    <div className="mo-mono" style={{ color: 'var(--mo-secondary)' }}>
                      {session.admin_email}
                    </div>
                  </td>
                  <td className="mo-mono">{session.ip_hash ?? '—'}</td>
                  <td style={{ fontSize: 12, color: 'var(--mo-secondary)' }}>
                    {session.user_agent ?? '—'}
                  </td>
                  <td>{formatDateTime(session.created_at)}</td>
                  <td>{formatDateTime(session.expires_at)}</td>
                  <td>
                    <button
                      type="button"
                      className="mo-btn mo-btn-sm mo-btn-danger"
                      onClick={() => handleRevokeSession(session)}
                    >
                      下线
                    </button>
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <Modal
        title="新建后台账号"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void handleCreate()}
        confirmLoading={creating}
        okText="创建"
        cancelText="取消"
      >
        <Form form={form} layout="vertical">
          <Form.Item
            name="email"
            label="邮箱"
            rules={[{ required: true, type: 'email', message: '请输入合法邮箱' }]}
          >
            <Input placeholder="name@example.com" />
          </Form.Item>
          <Form.Item name="display_name" label="显示名">
            <Input placeholder="例如：林产品" />
          </Form.Item>
          <Form.Item name="role" label="角色" rules={[{ required: true, message: '请选择角色' }]}>
            <Select options={ROLE_OPTIONS} placeholder="选择角色" />
          </Form.Item>
          <Form.Item
            name="password"
            label="初始密码"
            rules={[
              { required: true, message: '请设置初始密码' },
              { min: 12, message: '至少 12 位' },
            ]}
          >
            <Input.Password placeholder="至少 12 位，建议包含大小写、数字和符号" />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="调整角色"
        open={Boolean(roleTarget)}
        onCancel={() => setRoleTarget(null)}
        onOk={() => void handleRole()}
        okText="保存"
        cancelText="取消"
      >
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <span>账号：{roleTarget?.email}</span>
          <Select
            style={{ width: '100%' }}
            value={roleValue}
            onChange={setRoleValue}
            options={ROLE_OPTIONS}
          />
        </div>
      </Modal>

      <Modal
        title="临时密码（只显示一次）"
        open={Boolean(tempPassword)}
        onCancel={() => setTempPassword(null)}
        footer={
          <button
            type="button"
            className="mo-btn mo-btn-primary"
            onClick={() => setTempPassword(null)}
          >
            我已保存
          </button>
        }
      >
        <div className="mo-banner" style={{ margin: 0 }}>
          关闭后无法再次查看。请通过安全渠道转交，并要求对方登录后立即修改与绑定验证器。
        </div>
        <pre
          className="mo-mono"
          style={{
            marginTop: 12,
            padding: 12,
            borderRadius: 8,
            background: 'var(--mo-nested)',
            fontSize: 16,
            wordBreak: 'break-all',
          }}
        >
          {tempPassword ?? ''}
        </pre>
      </Modal>
    </>
  );
}
