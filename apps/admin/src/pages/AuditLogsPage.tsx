import { useCallback, useEffect, useState } from 'react';
import { App, DatePicker, Drawer, Select } from 'antd';
import { ApiError, downloadCsv } from '../api/http';
import { fetchAuditLogs } from '../api/audit';
import type { AuditFilters, AuditLog } from '../api/audit';
import { formatDateTime } from '../components/AdminWidgets';

// 变更审计：严格对照原型的 audit 页面。
// 结构：页面头（导出 CSV）→ 一行式筛选 → 紧凑的变更日志表 → 右侧抽屉看前后值。
// 原型的日志行是“时间 / 模块 / 摘要 / 操作人 / 回滚 / 详情”六段，
// 这里保留同样的信息密度：模块单独成列，摘要由动作、对象拼出来。
// 审计只追加不修改，所以没有“编辑”和“删除”；详情里的前后值用于人工核对与回滚依据。

const ACTION_GROUPS = [
  { value: 'ai.threshold', label: '阈值变更' },
  { value: 'ai.prompt', label: 'Prompt 变更' },
  { value: 'ai.model', label: '模型变更' },
  { value: 'ai.eval', label: '评测执行' },
  { value: 'classification', label: '分类治理' },
  { value: 'user', label: '用户管理' },
  { value: 'feature_flag', label: '开关灰度' },
  { value: 'alert', label: '告警处理' },
  { value: 'admin', label: '后台账号' },
  { value: 'api_key', label: '接口密钥' },
  { value: 'job', label: '定时任务' },
  { value: 'dashboard', label: '数据导出' },
];

const TARGET_TYPES = [
  { value: 'config_threshold', label: '阈值' },
  { value: 'config_prompt', label: 'Prompt' },
  { value: 'model_registry', label: '模型' },
  { value: 'user', label: '用户' },
  { value: 'topic', label: '分类' },
  { value: 'feature_flag', label: '开关' },
  { value: 'admin_user', label: '后台账号' },
  { value: 'api_key', label: '接口密钥' },
  { value: 'scheduled_job', label: '定时任务' },
];

const RESULT_META: Record<string, { cls: string; text: string }> = {
  success: { cls: 'mo-tag-green', text: '成功' },
  failure: { cls: 'mo-tag-red', text: '失败' },
  denied: { cls: 'mo-tag-amber', text: '越权' },
};

const PAGE_SIZE = 20;

export function AuditLogsPage() {
  const { message } = App.useApp();
  const [items, setItems] = useState<AuditLog[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [filters, setFilters] = useState<AuditFilters>({});
  const [loading, setLoading] = useState(true);
  const [detail, setDetail] = useState<AuditLog | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const result = await fetchAuditLogs({
        ...filters,
        limit: PAGE_SIZE,
        offset: (page - 1) * PAGE_SIZE,
      });
      setItems(result.items);
      setTotal(result.total);
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '审计日志加载失败');
    } finally {
      setLoading(false);
    }
  }, [filters, message, page]);

  useEffect(() => {
    void load();
  }, [load]);

  const query = new URLSearchParams(
    Object.entries(filters)
      .filter(([, value]) => value !== undefined && value !== '')
      .map(([key, value]) => [key, String(value)]),
  ).toString();

  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>变更审计</h1>
          <p>只看不改。谁在什么时候动了什么、改前改后是什么，都在这里。</p>
        </div>
        <div className="mo-page-actions">
          <button
            type="button"
            className="mo-btn mo-btn-sm"
            onClick={() => {
              // downloadCsv 失败会抛 ApiError，必须捕获后提示，否则用户点了没反应。
              downloadCsv(`/admin/v1/audit-logs/export?${query}`, '变更审计.csv').catch((error) => {
                message.error(error instanceof ApiError ? error.message : '导出失败');
              });
            }}
          >
            导出 CSV
          </button>
        </div>
      </div>

      <div className="mo-card" style={{ marginBottom: 14 }}>
        <div className="mo-card-head">
          <h2>筛选</h2>
          <span className="mo-sub">组合条件同时生效</span>
        </div>
        <div className="mo-card-body">
          <div className="mo-form-grid">
            <div className="mo-form-field">
              <label>模块</label>
              <Select
                allowClear
                size="small"
                placeholder="全部模块"
                style={{ width: '100%' }}
                options={ACTION_GROUPS}
                onChange={(value) => {
                  setPage(1);
                  setFilters((prev) => ({ ...prev, action_prefix: value }));
                }}
              />
            </div>
            <div className="mo-form-field">
              <label>精确动作</label>
              <input
                placeholder="例如 admin.login"
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    setPage(1);
                    const value = (event.target as HTMLInputElement).value.trim();
                    setFilters((prev) => ({ ...prev, action: value || undefined }));
                  }
                }}
              />
            </div>
            <div className="mo-form-field">
              <label>对象类型</label>
              <Select
                allowClear
                size="small"
                placeholder="全部"
                style={{ width: '100%' }}
                options={TARGET_TYPES}
                onChange={(value) => {
                  setPage(1);
                  setFilters((prev) => ({ ...prev, target_type: value }));
                }}
              />
            </div>
            <div className="mo-form-field">
              <label>结果</label>
              <Select
                allowClear
                size="small"
                placeholder="全部"
                style={{ width: '100%' }}
                options={[
                  { value: 'success', label: '成功' },
                  { value: 'failure', label: '失败' },
                  { value: 'denied', label: '越权' },
                ]}
                onChange={(value) => {
                  setPage(1);
                  setFilters((prev) => ({ ...prev, result: value }));
                }}
              />
            </div>
            <div className="mo-form-field" style={{ gridColumn: 'span 2' }}>
              <label>时间范围</label>
              <DatePicker.RangePicker
                showTime
                size="small"
                style={{ width: '100%' }}
                onChange={(values) => {
                  setPage(1);
                  setFilters((prev) => ({
                    ...prev,
                    created_from: values?.[0]?.toISOString(),
                    created_to: values?.[1]?.toISOString(),
                  }));
                }}
              />
            </div>
          </div>
        </div>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>变更日志</h2>
          <span className="mo-sub">共 {total} 条 · 只追加不修改</span>
          <div className="mo-right">
            <button type="button" className="mo-btn mo-btn-sm" onClick={() => void load()}>
              刷新
            </button>
          </div>
        </div>
        <div className="mo-log-row is-head">
          <span>时间</span>
          <span>模块</span>
          <span>摘要</span>
          <span>操作人</span>
          <span>结果</span>
        </div>
        {loading ? (
          <div className="mo-empty" style={{ margin: 16 }}>
            正在加载…
          </div>
        ) : items.length === 0 ? (
          <div className="mo-empty" style={{ margin: 16 }}>
            没有符合条件的审计记录
          </div>
        ) : (
          items.map((item) => {
            const meta = RESULT_META[item.result] ?? { cls: 'mo-tag-gray', text: item.result };
            const module = item.action.split('.').slice(0, 2).join('.');
            return (
              <div
                className="mo-log-row"
                key={item.audit_id}
                onClick={() => setDetail(item)}
                style={{ cursor: 'pointer' }}
              >
                <span className="mo-mono">{formatDateTime(item.created_at).slice(5, 16)}</span>
                <span>
                  <span className="mo-tag mo-tag-gray">{module}</span>
                </span>
                <span>
                  {item.action}
                  {item.target_id ? ` · ${item.target_id}` : ''}
                </span>
                <span>{item.admin_email ?? '系统任务'}</span>
                <span>
                  <span className={`mo-tag ${meta.cls}`}>{meta.text}</span>
                </span>
              </div>
            );
          })
        )}
        <div
          style={{
            display: 'flex',
            alignItems: 'center',
            gap: 8,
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

      <Drawer width={620} title="审计详情" open={Boolean(detail)} onClose={() => setDetail(null)}>
        {detail && (
          <div className="mo-stack" style={{ gap: 14 }}>
            <table className="mo-table">
              <tbody>
                <tr>
                  <td style={{ width: 98, color: 'var(--mo-secondary)' }}>动作</td>
                  <td className="mo-mono">{detail.action}</td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>操作人</td>
                  <td>{detail.admin_email ?? detail.admin_id ?? '系统任务'}</td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>对象</td>
                  <td>
                    {detail.target_type ?? '—'} / {detail.target_id ?? '—'}
                  </td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>时间</td>
                  <td>{formatDateTime(detail.created_at)}</td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>IP 哈希</td>
                  <td className="mo-mono">{detail.ip_hash ?? '—'}</td>
                </tr>
                <tr>
                  <td style={{ color: 'var(--mo-secondary)' }}>请求 ID</td>
                  <td className="mo-mono">{detail.request_id ?? '—'}</td>
                </tr>
              </tbody>
            </table>
            <div className="mo-split-2" style={{ gridTemplateColumns: '1fr 1fr' }}>
              <div className="mo-card">
                <div className="mo-card-head">
                  <h2>变更前</h2>
                </div>
                <pre
                  className="mo-mono"
                  style={{
                    margin: 0,
                    padding: 12,
                    maxHeight: 280,
                    overflow: 'auto',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-all',
                  }}
                >
                  {detail.before_value ? JSON.stringify(detail.before_value, null, 2) : '—'}
                </pre>
              </div>
              <div className="mo-card">
                <div className="mo-card-head">
                  <h2>变更后</h2>
                </div>
                <pre
                  className="mo-mono"
                  style={{
                    margin: 0,
                    padding: 12,
                    maxHeight: 280,
                    overflow: 'auto',
                    whiteSpace: 'pre-wrap',
                    wordBreak: 'break-all',
                  }}
                >
                  {detail.after_value ? JSON.stringify(detail.after_value, null, 2) : '—'}
                </pre>
              </div>
            </div>
          </div>
        )}
      </Drawer>
    </>
  );
}
