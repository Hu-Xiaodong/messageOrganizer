import { useCallback, useEffect, useState } from 'react';
import { App, Checkbox, Form, Input, InputNumber, Modal } from 'antd';
import { ApiError } from '../api/http';
import { createApiKey, fetchApiKeys, revokeApiKey } from '../api/system';
import type { ApiKeyList, ApiKeyRow } from '../api/system';
import { formatDateTime } from '../components/AdminWidgets';

// 鉴权与密钥：严格对照原型的 keys 页面。
// 结构：页面头（生成 API Key）→ API Key 表（名称 / Key 掩码 / 权限范围 / IP 白名单 / 过期 / 今日调用 / 状态）
// → 登录策略（只读展示实际配置）。
//
// 原型强调的一句话必须在界面上保留：明文只在创建时展示一次，数据库只存哈希。
// 缺失的“今日调用”字段用累计调用代替，并在列名里写清楚，避免误导。

export function ApiKeysPage() {
  const { message, modal } = App.useApp();
  const [data, setData] = useState<ApiKeyList | null>(null);
  const [loading, setLoading] = useState(true);
  const [createOpen, setCreateOpen] = useState(false);
  const [creating, setCreating] = useState(false);
  const [form] = Form.useForm();
  const [plaintext, setPlaintext] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchApiKeys());
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '密钥加载失败');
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
      const result = await createApiKey({
        name: values.name,
        scopes: values.scopes,
        expires_days: values.expires_days,
        ip_whitelist: String(values.ip_whitelist ?? '')
          .split('\n')
          .map((item) => item.trim())
          .filter(Boolean),
      });
      setCreateOpen(false);
      form.resetFields();
      setPlaintext(result.plaintext);
      await load();
    } catch (error) {
      if (error instanceof ApiError) {
        message.error(error.message);
      }
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = (row: ApiKeyRow) => {
    modal.confirm({
      title: '撤销 API Key',
      content: `撤销后「${row.name}」立即失效，使用该密钥的脚本会收到 401。该操作会写审计。`,
      okText: '确认撤销',
      okType: 'danger',
      cancelText: '取消',
      onOk: async () => {
        try {
          await revokeApiKey(row.key_id);
          message.success('已撤销');
          await load();
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '撤销失败');
        }
      },
    });
  };

  const items = data?.items ?? [];

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>鉴权与密钥</h1>
          <p>API Key 供算法与数据脚本调用；明文只在创建时展示一次，数据库只存哈希。</p>
        </div>
        <div className="mo-page-actions">
          <button
            type="button"
            className="mo-btn mo-btn-sm mo-btn-primary"
            onClick={() => setCreateOpen(true)}
          >
            生成 API Key
          </button>
        </div>
      </div>

      <div className="mo-card" style={{ marginBottom: 14 }}>
        <div className="mo-card-head">
          <h2>API Key</h2>
          <span className="mo-sub">
            有效 {data?.usage.active_keys ?? 0} 个 · 累计调用 {data?.usage.total_calls ?? 0} 次
            {data && data.usage.total_failures > 0
              ? ` · 失败 ${data.usage.total_failures} 次`
              : ''}
          </span>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th style={{ width: 170 }}>名称</th>
              <th>Key</th>
              <th>权限范围</th>
              <th>IP 白名单</th>
              <th>过期</th>
              <th className="is-num">调用次数</th>
              <th>最近使用</th>
              <th>状态</th>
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
                  还没有创建过密钥
                </td>
              </tr>
            ) : (
              items.map((row) => (
                <tr key={row.key_id}>
                  <td>
                    <div style={{ fontWeight: 600 }}>{row.name}</div>
                    <div style={{ fontSize: 11, color: 'var(--mo-secondary)' }}>
                      创建人 {row.created_by}
                    </div>
                  </td>
                  <td className="mo-mono">{row.key_masked}</td>
                  <td>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 4 }}>
                      {row.scopes.map((scope) => (
                        <span className="mo-tag mo-tag-accent" key={scope}>
                          {scope}
                        </span>
                      ))}
                    </div>
                  </td>
                  <td className="mo-mono" style={{ color: 'var(--mo-secondary)' }}>
                    {row.ip_whitelist.length > 0 ? row.ip_whitelist.join(', ') : '不限'}
                  </td>
                  <td>{row.expires_at ? formatDateTime(row.expires_at) : '永不过期'}</td>
                  <td className="is-num">
                    {row.call_count.toLocaleString()}
                    {row.failure_count > 0 && (
                      <div style={{ fontSize: 11, color: 'var(--mo-red)' }}>
                        失败 {row.failure_count}
                      </div>
                    )}
                  </td>
                  <td>{formatDateTime(row.last_used_at)}</td>
                  <td>
                    <span
                      className={`mo-tag ${
                        row.status === 'active'
                          ? 'mo-tag-green'
                          : row.status === 'expired'
                            ? 'mo-tag-red'
                            : 'mo-tag-gray'
                      }`}
                    >
                      {row.status === 'active'
                        ? '启用'
                        : row.status === 'expired'
                          ? '已过期'
                          : '已撤销'}
                    </span>
                  </td>
                  <td>
                    {row.status === 'active' ? (
                      <button
                        type="button"
                        className="mo-btn mo-btn-sm mo-btn-danger"
                        onClick={() => handleRevoke(row)}
                      >
                        撤销
                      </button>
                    ) : (
                      <span style={{ color: 'var(--mo-secondary)' }}>—</span>
                    )}
                  </td>
                </tr>
              ))
            )}
          </tbody>
        </table>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>登录策略</h2>
          <span className="mo-sub">后端强制，不提供页面修改；改配置需重新发布</span>
        </div>
        <div className="mo-card-body">
          <div className="mo-form-grid">
            <div>
              <div className="mo-kpi-label">密码最小长度</div>
              <div
                style={{
                  marginTop: 5,
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'var(--mo-nested)',
                  fontSize: 13,
                }}
              >
                12 位（含大小写、数字、符号）
              </div>
            </div>
            <div>
              <div className="mo-kpi-label">失败锁定</div>
              <div
                style={{
                  marginTop: 5,
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'var(--mo-nested)',
                  fontSize: 13,
                }}
              >
                连续 5 次失败锁定 15 分钟
              </div>
            </div>
            <div>
              <div className="mo-kpi-label">会话有效期</div>
              <div
                style={{
                  marginTop: 5,
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'var(--mo-nested)',
                  fontSize: 13,
                }}
              >
                8 小时（每个请求校验一次）
              </div>
            </div>
            <div>
              <div className="mo-kpi-label">二次验证</div>
              <div
                style={{
                  marginTop: 5,
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'var(--mo-nested)',
                  fontSize: 13,
                }}
              >
                强制 TOTP，未绑定不允许进入业务页
              </div>
            </div>
          </div>
        </div>
      </div>

      <Modal
        title="新建 API Key"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void handleCreate()}
        confirmLoading={creating}
        okText="创建"
        cancelText="取消"
      >
        <Form form={form} layout="vertical">
          <Form.Item name="name" label="名称" rules={[{ required: true, message: '请输入名称' }]}>
            <Input placeholder="例如：算法每日评测脚本" />
          </Form.Item>
          <Form.Item
            name="scopes"
            label="权限范围"
            rules={[{ required: true, message: '至少选择一个权限' }]}
          >
            <Checkbox.Group
              options={(data?.scopes ?? []).map((item) => ({
                value: item.key,
                label: `${item.key}（${item.description}）`,
              }))}
            />
          </Form.Item>
          <Form.Item name="expires_days" label="有效天数（留空表示永久）">
            <InputNumber min={1} max={365} style={{ width: '100%' }} placeholder="例如 90" />
          </Form.Item>
          <Form.Item name="ip_whitelist" label="IP 白名单（每行一个，可填网段）">
            <Input.TextArea rows={3} placeholder={'10.0.0.0/8\n192.168.1.10'} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title="API Key（只显示一次）"
        open={Boolean(plaintext)}
        onCancel={() => setPlaintext(null)}
        footer={
          <button
            type="button"
            className="mo-btn mo-btn-primary"
            onClick={() => setPlaintext(null)}
          >
            我已保存
          </button>
        }
      >
        <div className="mo-banner" style={{ margin: 0 }}>
          关闭后无法再次查看。请立即复制到脚本的安全配置中，不要提交到代码仓库。
        </div>
        <pre
          className="mo-mono"
          style={{
            marginTop: 12,
            padding: 12,
            borderRadius: 8,
            background: 'var(--mo-nested)',
            fontSize: 13,
            wordBreak: 'break-all',
            whiteSpace: 'pre-wrap',
          }}
        >
          {plaintext ?? ''}
        </pre>
        <div style={{ fontSize: 12, color: 'var(--mo-secondary)' }}>
          调用示例：请求头 X-API-Key: {plaintext ?? ''}
        </div>
      </Modal>
    </>
  );
}
