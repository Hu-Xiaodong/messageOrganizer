import { useCallback, useEffect, useMemo, useState } from 'react';
import { App, Select, Spin } from 'antd';
import { ApiError, downloadCsv } from '../api/http';
import { fetchDashboardMetrics } from '../api/dashboard';
import type { MetricItem, MetricsResult } from '../api/dashboard';
import { useAuth } from '../auth/AuthContext';

// 指标看板：严格对照原型。
// 原型是一张单表（编号 / 指标 / 口径摘要 / 当前值 / 目标值 / 数据状态），
// 顶部只有标题和“近 7 天”下拉，没有多余的卡片和标签页。
// 业务指标与后台指标用分组标题区分，而不是用 Tab：
// Tab 会隐藏一半数据，而运营看指标时需要一眼扫完全部口径。

const STATUS_META: Record<MetricItem['status'], { cls: string; text: string }> = {
  ok: { cls: 'mo-tag-green', text: '已采集' },
  warn: { cls: 'mo-tag-amber', text: '需关注' },
  unknown: { cls: 'mo-tag-gray', text: '待采集' },
};

function formatValue(item: MetricItem): string {
  if (!item.collected) {
    return '待采集';
  }
  if (item.value === null) {
    return '—';
  }
  if (item.unit === '%') {
    return `${item.value.toFixed(1)}%`;
  }
  return `${String(item.value)}${item.unit ? ` ${item.unit}` : ''}`;
}

function formatTarget(item: MetricItem): string {
  if (item.target === null) {
    return '[待补]';
  }
  return item.unit === '%' ? `${item.target}%` : `${String(item.target)} ${item.unit}`;
}

function MetricRows({ items }: { items: MetricItem[] }) {
  return (
    <>
      {items.map((item) => (
        <tr key={item.key}>
          <td className="mo-mono">{item.key}</td>
          <td>{item.name}</td>
          <td style={{ color: 'var(--mo-secondary)' }}>{item.definition}</td>
          <td className="is-num">{formatValue(item)}</td>
          <td className="is-num" style={{ color: 'var(--mo-secondary)' }}>
            {formatTarget(item)}
          </td>
          <td>
            <span className={`mo-tag ${item.collected ? STATUS_META[item.status].cls : 'mo-tag-gray'}`}>
              {item.collected ? STATUS_META[item.status].text : '待采集'}
            </span>
          </td>
        </tr>
      ))}
    </>
  );
}

export function MetricsPage() {
  const { message } = App.useApp();
  const { admin } = useAuth();
  const [data, setData] = useState<MetricsResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [range, setRange] = useState('7');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchDashboardMetrics());
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '指标加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const collected = useMemo(() => {
    const all = [...(data?.business ?? []), ...(data?.admin ?? [])];
    return { done: all.filter((item) => item.collected).length, total: all.length };
  }, [data]);

  const canExport = admin && ['product', 'data', 'admin'].includes(admin.role);

  const handleExport = async () => {
    try {
      await downloadCsv('/admin/v1/dashboard/metrics/export', '指标看板.csv');
      message.success('导出已开始，导出动作已写入审计');
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '导出失败');
    }
  };

  if (loading && !data) {
    return (
      <div style={{ padding: 80, textAlign: 'center' }}>
        <Spin size="large" />
      </div>
    );
  }

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>指标看板</h1>
          <p>与 PRD 第 1 章 M1–M9、O-05 一一对应；后台指标 A-M1–A-M6 另行列出。</p>
        </div>
        <div className="mo-page-actions">
          {canExport && (
            <button type="button" className="mo-btn mo-btn-sm" onClick={() => void handleExport()}>
              导出 CSV
            </button>
          )}
          <Select
            size="small"
            value={range}
            onChange={setRange}
            style={{ width: 104 }}
            options={[
              { value: '7', label: '近 7 天' },
              { value: '30', label: '近 30 天' },
              { value: '90', label: '近 90 天' },
            ]}
          />
        </div>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>核心指标</h2>
          <span className="mo-sub">
            已采集 {collected.done} / {collected.total} 项；标记“待采集”表示数据源尚未接入，不代表数值为 0
          </span>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th style={{ width: 78 }}>编号</th>
              <th style={{ width: 210 }}>指标</th>
              <th>口径摘要</th>
              <th className="is-num" style={{ width: 100 }}>
                当前值
              </th>
              <th className="is-num" style={{ width: 88 }}>
                目标值
              </th>
              <th style={{ width: 96 }}>数据状态</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td colSpan={6} className="mo-nav-group" style={{ margin: 0, padding: '10px 12px' }}>
                业务指标 M1–M9
              </td>
            </tr>
            <MetricRows items={data?.business ?? []} />
            <tr>
              <td colSpan={6} className="mo-nav-group" style={{ margin: 0, padding: '10px 12px' }}>
                后台指标 A-M1–A-M6
              </td>
            </tr>
            <MetricRows items={data?.admin ?? []} />
          </tbody>
        </table>
      </div>
    </>
  );
}
