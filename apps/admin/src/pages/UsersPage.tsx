import { useCallback, useEffect, useState } from 'react';
import { App, DatePicker, Drawer, Input, InputNumber, Modal, Select } from 'antd';
import { ApiError, downloadCsv } from '../api/http';
import {
  changeUserStatus,
  deleteUser,
  fetchUserDetail,
  fetchUsers,
  fetchUsersOverview,
  revealUserEmail,
} from '../api/governance';
import type { UserDetail, UserOverview, UserRow } from '../api/governance';
import { formatBytes, formatDateTime, formatDuration } from '../components/AdminWidgets';
import { useAuth } from '../auth/AuthContext';

// 用户管理：严格对照原型的 users 页面。
// 结构：页面头 → 五张指标卡 → 一行式筛选 → 用户表 → 右侧抽屉看详情。
// 原型的重要约定：
// - 邮箱列默认脱敏，副行显示昵称；
// - “查看完整邮箱”只有管理员能看到，点击后写审计；
// - 删除必须先输入完整邮箱，服务端比对一致才受理，然后异步清理；
// - 本机新增内容不上云，所以消息数只统计云端微信来源，页面上要写明。

const WECHAT_LABEL: Record<string, string> = {
  active: '已连接',
  pending_verify: '待验证',
  unbound: '未绑定',
  expired: '已过期',
};

// 状态标签配色沿用原型：正常绿、禁用红、删除中琥珀、已删除灰。
function statusTag(status: string): { cls: string; text: string } {
  switch (status) {
    case 'active':
      return { cls: 'mo-tag-green', text: '正常' };
    case 'disabled':
      return { cls: 'mo-tag-red', text: '已禁用' };
    case 'deleting':
      return { cls: 'mo-tag-amber', text: '删除中' };
    case 'deleted':
      return { cls: 'mo-tag-gray', text: '已删除' };
    default:
      return { cls: 'mo-tag-gray', text: status };
  }
}

export function UsersPage() {
  const { message, modal } = App.useApp();
  const { admin } = useAuth();
  const isAdmin = admin?.role === 'admin';

  const [overview, setOverview] = useState<UserOverview | null>(null);
  const [items, setItems] = useState<UserRow[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [keyword, setKeyword] = useState('');
  const [status, setStatus] = useState<string | undefined>();
  const [wechatStatus, setWechatStatus] = useState<string | undefined>();
  const [createdFrom, setCreatedFrom] = useState<string | undefined>();
  const [createdTo, setCreatedTo] = useState<string | undefined>();
  const [loginMin, setLoginMin] = useState<number | undefined>();

  const [detail, setDetail] = useState<UserDetail | null>(null);
  const [detailOpen, setDetailOpen] = useState(false);
  const [revealedEmail, setRevealedEmail] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<UserRow | null>(null);
  const [deleteEmail, setDeleteEmail] = useState('');
  const [deleteSubmitting, setDeleteSubmitting] = useState(false);

  const loadUsers = useCallback(async () => {
    setLoading(true);
    try {
      const result = await fetchUsers({
        q: keyword.trim() || undefined,
        status,
        wechat_status: wechatStatus,
        created_from: createdFrom,
        created_to: createdTo,
        login_min: loginMin,
        limit: pageSize,
        offset: (page - 1) * pageSize,
      });
      setItems(result.items);
      setTotal(result.total);
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '用户列表加载失败');
    } finally {
      setLoading(false);
    }
  }, [createdFrom, createdTo, keyword, loginMin, message, page, status, wechatStatus]);

  const loadOverview = useCallback(async () => {
    try {
      setOverview(await fetchUsersOverview());
    } catch {
      // 顶部指标失败不阻塞列表。
    }
  }, []);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  useEffect(() => {
    void loadOverview();
  }, [loadOverview]);

  const openDetail = async (user: UserRow) => {
    setDetailOpen(true);
    setRevealedEmail(null);
    setDetail(null);
    try {
      setDetail(await fetchUserDetail(user.user_id));
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '用户详情加载失败');
    }
  };

  const handleReveal = () => {
    if (!detail) return;
    modal.confirm({
      title: '查看完整邮箱',
      content: '该操作会记录审计（操作人、时间、目标用户），确认继续？',
      okText: '确认查看',
      cancelText: '取消',
      onOk: async () => {
        try {
          const result = await revealUserEmail(detail.user_id);
          setRevealedEmail(result.email);
          message.success('已记录审计');
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '查看失败');
        }
      },
    });
  };

  const handleToggleStatus = (user: UserRow) => {
    const disabling = user.status === 'active';
    modal.confirm({
      title: disabling ? '禁用用户' : '恢复用户',
      content: disabling
        ? '禁用后该用户全部移动端会话会立即失效，数据保留，可随时恢复。'
        : '恢复后用户可以重新登录，历史数据不受影响。',
      okText: disabling ? '确认禁用' : '确认恢复',
      okType: disabling ? 'danger' : 'primary',
      cancelText: '取消',
      onOk: async () => {
        try {
          await changeUserStatus(user.user_id, disabling ? 'disable' : 'enable');
          message.success(disabling ? '已禁用并撤销会话' : '已恢复');
          await Promise.all([loadUsers(), loadOverview()]);
          if (detail?.user_id === user.user_id) {
            setDetail(await fetchUserDetail(user.user_id));
          }
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '操作失败');
        }
      },
    });
  };

  const handleDelete = async () => {
    if (!deleteTarget) return;
    setDeleteSubmitting(true);
    try {
      const result = await deleteUser(deleteTarget.user_id, deleteEmail);
      message.success(
        `已受理删除：将清理 ${result.impact.message_count} 条消息、${result.impact.attachment_count} 个附件`,
      );
      setDeleteTarget(null);
      setDeleteEmail('');
      setDetailOpen(false);
      await Promise.all([loadUsers(), loadOverview()]);
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '删除申请失败');
    } finally {
      setDeleteSubmitting(false);
    }
  };

  const totalPages = Math.max(1, Math.ceil(total / pageSize));

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>用户管理</h1>
          <p>邮箱默认脱敏；查看完整邮箱、禁用、删除都会写审计。删除需输入完整邮箱，受理后异步清理。</p>
        </div>
        <div className="mo-page-actions">
          {isAdmin && (
            <button
              type="button"
              className="mo-btn mo-btn-sm"
              onClick={() => {
                // downloadCsv 失败会抛 ApiError，必须捕获后提示，否则用户点了没反应。
                downloadCsv('/admin/v1/users/export', '用户列表.csv').catch((error) => {
                  message.error(error instanceof ApiError ? error.message : '导出失败');
                });
              }}
            >
              导出 CSV
            </button>
          )}
          <button
            type="button"
            className="mo-btn mo-btn-sm"
            onClick={() => {
              void loadUsers();
              void loadOverview();
            }}
          >
            刷新
          </button>
        </div>
      </div>

      <div className="mo-kpi-grid" style={{ marginBottom: 14 }}>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">用户总数</div>
          <div className="mo-kpi-value">{overview?.total ?? 0}</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">7 日活跃</div>
          <div className="mo-kpi-value">{overview?.active_7d ?? 0}</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">30 日活跃</div>
          <div className="mo-kpi-value">{overview?.active_30d ?? 0}</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">微信已绑定</div>
          <div className="mo-kpi-value">{overview?.wechat_bound ?? 0}</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">待删除账号</div>
          <div
            className="mo-kpi-value"
            style={{ color: (overview?.pending_delete ?? 0) > 0 ? 'var(--mo-amber)' : undefined }}
          >
            {overview?.pending_delete ?? 0}
          </div>
        </div>
      </div>

      <div className="mo-card" style={{ marginBottom: 14 }}>
        <div className="mo-card-body">
          <div className="mo-form-grid">
            <div className="mo-form-field">
              <label>关键词</label>
              <Input.Search
                allowClear
                placeholder="邮箱或昵称"
                onSearch={(value) => {
                  setPage(1);
                  setKeyword(value);
                }}
              />
            </div>
            <div className="mo-form-field">
              <label>账号状态</label>
              <Select
                allowClear
                placeholder="全部"
                style={{ width: '100%' }}
                onChange={(value) => {
                  setPage(1);
                  setStatus(value);
                }}
                options={[
                  { value: 'active', label: '正常' },
                  { value: 'disabled', label: '已禁用' },
                  { value: 'deleting', label: '删除中' },
                  { value: 'deleted', label: '已删除' },
                ]}
              />
            </div>
            <div className="mo-form-field">
              <label>微信状态</label>
              <Select
                allowClear
                placeholder="全部"
                style={{ width: '100%' }}
                onChange={(value) => {
                  setPage(1);
                  setWechatStatus(value);
                }}
                options={[
                  { value: 'active', label: '已连接' },
                  { value: 'pending_verify', label: '待验证' },
                  { value: 'none', label: '未绑定' },
                ]}
              />
            </div>
            <div className="mo-form-field">
              <label>注册时间</label>
              <DatePicker.RangePicker
                style={{ width: '100%' }}
                onChange={(values) => {
                  setPage(1);
                  setCreatedFrom(values?.[0]?.startOf('day').toISOString());
                  setCreatedTo(values?.[1]?.endOf('day').toISOString());
                }}
              />
            </div>
            <div className="mo-form-field">
              <label>最少登录次数</label>
              <InputNumber
                min={0}
                placeholder="不限"
                style={{ width: '100%' }}
                onChange={(value) => {
                  setPage(1);
                  setLoginMin(value ?? undefined);
                }}
              />
            </div>
          </div>
        </div>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>用户列表</h2>
          <span className="mo-sub">共 {total} 个用户</span>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th>邮箱</th>
              <th>状态</th>
              <th>微信</th>
              <th className="is-num">云端消息</th>
              <th className="is-num">分类</th>
              <th className="is-num">待审核</th>
              <th className="is-num">登录</th>
              <th>上次登录</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={9} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  正在加载…
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={9} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  没有符合条件的用户
                </td>
              </tr>
            ) : (
              items.map((row) => {
                const tag = statusTag(row.status);
                return (
                  <tr key={row.user_id}>
                    <td>
                      <div>{row.email_masked ?? '—'}</div>
                      <div style={{ fontSize: 12, color: 'var(--mo-secondary)' }}>
                        {row.display_name ?? '未设置昵称'}
                      </div>
                    </td>
                    <td>
                      <span className={`mo-tag ${tag.cls}`}>{tag.text}</span>
                    </td>
                    <td>
                      <span
                        className={`mo-tag ${
                          row.wechat_status === 'active' ? 'mo-tag-green' : 'mo-tag-gray'
                        }`}
                      >
                        {row.wechat_status
                          ? (WECHAT_LABEL[row.wechat_status] ?? row.wechat_status)
                          : '未绑定'}
                      </span>
                    </td>
                    <td className="is-num">{row.message_count}</td>
                    <td className="is-num">{row.topic_count}</td>
                    <td className="is-num">
                      {row.review_count > 0 ? (
                        <span className="mo-tag mo-tag-amber">{row.review_count}</span>
                      ) : (
                        0
                      )}
                    </td>
                    <td className="is-num">{row.login_count}</td>
                    <td>{formatDateTime(row.last_login_at)}</td>
                    <td>
                      <button
                        type="button"
                        className="mo-btn mo-btn-sm mo-btn-ghost"
                        onClick={() => void openDetail(row)}
                      >
                        详情
                      </button>
                      {['active', 'disabled'].includes(row.status) && (
                        <button
                          type="button"
                          className="mo-btn mo-btn-sm mo-btn-ghost"
                          style={{ color: row.status === 'active' ? 'var(--mo-red)' : undefined }}
                          onClick={() => handleToggleStatus(row)}
                        >
                          {row.status === 'active' ? '禁用' : '恢复'}
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            padding: '10px 12px',
            color: 'var(--mo-secondary)',
            fontSize: 12,
          }}
        >
          <span>
            第 {page} / {totalPages} 页
          </span>
          <div style={{ marginLeft: 'auto', display: 'flex', gap: 6 }}>
            <button
              type="button"
              className="mo-btn mo-btn-sm"
              disabled={page <= 1}
              onClick={() => setPage((prev) => Math.max(1, prev - 1))}
            >
              上一页
            </button>
            <button
              type="button"
              className="mo-btn mo-btn-sm"
              disabled={page >= totalPages}
              onClick={() => setPage((prev) => Math.min(totalPages, prev + 1))}
            >
              下一页
            </button>
          </div>
        </div>
      </div>

      <Drawer
        width={680}
        open={detailOpen}
        onClose={() => setDetailOpen(false)}
        title="用户详情"
        extra={
          detail && (
            <div style={{ display: 'flex', gap: 8 }}>
              {detail.status === 'active' && (
                <button
                  type="button"
                  className="mo-btn mo-btn-sm mo-btn-danger"
                  onClick={() => handleToggleStatus({ ...detail })}
                >
                  禁用
                </button>
              )}
              {detail.status === 'disabled' && (
                <button
                  type="button"
                  className="mo-btn mo-btn-sm"
                  onClick={() => handleToggleStatus({ ...detail })}
                >
                  恢复
                </button>
              )}
              {['active', 'disabled'].includes(detail.status) && (
                <button
                  type="button"
                  className="mo-btn mo-btn-sm mo-btn-danger"
                  onClick={() => {
                    setDeleteTarget({
                      user_id: detail.user_id,
                      email_masked: detail.email_masked,
                      display_name: detail.display_name,
                      status: detail.status,
                      created_at: detail.created_at,
                      last_login_at: detail.last_login_at,
                      previous_login_at: detail.previous_login_at,
                      login_interval_seconds: detail.login_interval_seconds,
                      login_count: detail.login_count,
                      message_count: detail.stats.message_count,
                      topic_count: detail.stats.topic_count,
                      review_count: detail.stats.review_count,
                      wechat_status: detail.wechat?.status ?? null,
                    });
                    setDeleteEmail('');
                  }}
                >
                  删除
                </button>
              )}
            </div>
          )
        }
      >
        {!detail ? (
          <div className="mo-empty">正在加载…</div>
        ) : (
          <div className="mo-stack" style={{ gap: 14 }}>
            <table className="mo-table">
              <tbody>
                <tr>
                  <td style={{ width: 108, color: 'var(--mo-secondary)' }}>邮箱</td>
                  <td>
                    {revealedEmail ?? detail.email_masked ?? '—'}
                    {!revealedEmail && detail.email_masked && isAdmin && (
                      <button
                        type="button"
                        className="mo-btn mo-btn-sm mo-btn-ghost"
                        style={{ marginLeft: 8 }}
                        onClick={handleReveal}
                      >
                        查看完整邮箱
                      </button>
                    )}
                  </td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>状态</td>
                  <td>
                    <span className={`mo-tag ${statusTag(detail.status).cls}`}>
                      {statusTag(detail.status).text}
                    </span>
                  </td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>注册时间</td>
                  <td>{formatDateTime(detail.created_at)}</td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>上次登录</td>
                  <td>{formatDateTime(detail.last_login_at)}</td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>登录间隔</td>
                  <td>{formatDuration(detail.login_interval_seconds)}</td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>近 30 天活跃</td>
                  <td>{detail.active_days_30} 天</td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>微信连接</td>
                  <td>
                    {detail.wechat ? (
                      <>
                        <span
                          className={`mo-tag ${
                            detail.wechat.status === 'active' ? 'mo-tag-green' : 'mo-tag-gray'
                          }`}
                        >
                          {WECHAT_LABEL[detail.wechat.status] ?? detail.wechat.status}
                        </span>
                        <span
                          style={{ marginLeft: 8, fontSize: 12, color: 'var(--mo-secondary)' }}
                        >
                          最近轮询 {formatDateTime(detail.wechat.last_poll_at)}
                        </span>
                      </>
                    ) : (
                      '未绑定'
                    )}
                  </td>
                </tr>
              </tbody>
            </table>

            {revealedEmail && (
              <div className="mo-banner" style={{ margin: 0 }}>
                完整邮箱仅用于本次核验，查看动作已写审计。
              </div>
            )}

            <div className="mo-kpi-grid" style={{ gridTemplateColumns: 'repeat(3, 1fr)' }}>
              <div className="mo-card mo-kpi">
                <div className="mo-kpi-label">云端消息</div>
                <div className="mo-kpi-value">{detail.stats.message_count}</div>
              </div>
              <div className="mo-card mo-kpi">
                <div className="mo-kpi-label">附件数</div>
                <div className="mo-kpi-value">{detail.stats.attachment_count}</div>
                <div className="mo-kpi-note">{formatBytes(detail.stats.attachment_bytes)}</div>
              </div>
              <div className="mo-card mo-kpi">
                <div className="mo-kpi-label">分类数</div>
                <div className="mo-kpi-value">{detail.stats.topic_count}</div>
              </div>
            </div>

            <div className="mo-banner is-info" style={{ margin: 0 }}>
              {detail.stats.note}
            </div>

            <div className="mo-card">
              <div className="mo-card-head">
                <h2>设备</h2>
              </div>
              <table className="mo-table">
                <thead>
                  <tr>
                    <th>平台</th>
                    <th>版本</th>
                    <th>首次出现</th>
                    <th>最近出现</th>
                  </tr>
                </thead>
                <tbody>
                  {detail.devices.length === 0 ? (
                    <tr>
                      <td
                        colSpan={4}
                        style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}
                      >
                        没有设备记录
                      </td>
                    </tr>
                  ) : (
                    detail.devices.map((device) => (
                      <tr key={device.device_id}>
                        <td>{device.platform}</td>
                        <td>{device.app_version}</td>
                        <td>{formatDateTime(device.first_seen_at)}</td>
                        <td>{formatDateTime(device.last_seen_at)}</td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        )}
      </Drawer>

      <Modal
        title="删除用户"
        open={Boolean(deleteTarget)}
        onCancel={() => setDeleteTarget(null)}
        onOk={() => void handleDelete()}
        okText="确认删除"
        okButtonProps={{ danger: true, loading: deleteSubmitting }}
        cancelText="取消"
      >
        <p>
          删除会清空该用户的云端消息、附件、分类、微信绑定、会话与设备记录，
          邮箱与昵称会被匿名化。请先与用户确认。
        </p>
        <p style={{ color: 'var(--mo-secondary)', fontSize: 12 }}>
          请输入该用户的完整邮箱以确认：{deleteTarget?.email_masked}
        </p>
        <Input
          value={deleteEmail}
          onChange={(event) => setDeleteEmail(event.target.value)}
          placeholder="输入完整邮箱"
        />
      </Modal>
    </>
  );
}
