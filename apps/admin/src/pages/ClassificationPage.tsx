import { useCallback, useEffect, useState } from 'react';
import { App } from 'antd';
import { useNavigate } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';

// 分类治理：严格对照原型的 topics 页面。
// 结构：页面头（含归档空分类、调 AI 建类开关两个动作）→ 琥珀提示条 → 四张指标卡
// → 左 30 天增长柱状图、右合并建议 → 全部分类表。
// 数据来自真实接口：总览 / 增长 / 建议 / 列表分别独立请求，互不阻塞。

import { ApiError, downloadCsv } from '../api/http';
import {
  archiveOrphans,
  archiveTopic,
  fetchClassificationGrowth,
  fetchClassificationOverview,
  fetchClassificationSuggestions,
  fetchTopics,
  mergeTopics,
} from '../api/governance';
import type {
  ClassificationGrowth,
  ClassificationOverview,
  ClassificationSuggestions,
  TopicRow,
} from '../api/governance';

// 注意两者的口径不同，不能混用同一个格式化函数：
// - overview.ai_ratio 走后端 percent()，已经是 0–100 的百分数（32.4 表示 32.4%）。
// - 每一行的 correction_rate 是 0–1 的小数（0.112 表示 11.2%），需要乘 100。
function formatRatio(value: number | null): string {
  if (value === null || value === undefined) {
    return '—';
  }
  return `${(value * 100).toFixed(1)}%`;
}

export function ClassificationPage() {
  const { message, modal } = App.useApp();
  const navigate = useNavigate();
  const { admin } = useAuth();
  const canWrite = admin ? ['product', 'admin'].includes(admin.role) : false;

  const [overview, setOverview] = useState<ClassificationOverview | null>(null);
  const [growth, setGrowth] = useState<ClassificationGrowth | null>(null);
  const [suggestions, setSuggestions] = useState<ClassificationSuggestions | null>(null);
  const [topics, setTopics] = useState<TopicRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [keyword, setKeyword] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [o, g, s, t] = await Promise.all([
        fetchClassificationOverview(),
        fetchClassificationGrowth(30),
        fetchClassificationSuggestions(),
        fetchTopics({ status: 'active', limit: 50, offset: 0 }),
      ]);
      setOverview(o);
      setGrowth(g);
      setSuggestions(s);
      setTopics(t.items);
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '分类治理加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const series = growth?.series ?? [];
  const growthMax = Math.max(1, ...series.map((item) => item.created));
  // 后端返回的是“疑似合并”列表，字段名是 merge_suggestions，而不是带消息计数的结构。
  const merged = suggestions?.merge_suggestions ?? [];

  const handleMerge = (source: { topic_id: string; name: string }, target: { topic_id: string; name: string }) => {
    modal.confirm({
      title: '确认合并分类',
      content: `将「${source.name}」的全部消息并入「${target.name}」，源分类会归档。该操作会写审计。`,
      okText: '合并',
      cancelText: '取消',
      onOk: async () => {
        try {
          const result = await mergeTopics(source.topic_id, target.topic_id);
          message.success(`已合并 ${result.messages_moved} 条消息`);
          await load();
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '合并失败');
        }
      },
    });
  };

  const handleArchiveOrphans = () => {
    modal.confirm({
      title: '归档空分类',
      content: `当前识别到 ${suggestions?.orphans.length ?? 0} 个没有消息的分类，确认全部归档？历史记录仍保留。`,
      okText: '全部归档',
      cancelText: '取消',
      onOk: async () => {
        try {
          const result = await archiveOrphans();
          message.success(`已归档 ${result.archived_count} 个空分类`);
          await load();
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '批量归档失败');
        }
      },
    });
  };

  const handleArchiveOne = (row: TopicRow) => {
    modal.confirm({
      title: '归档该分类',
      content: `分类「${row.name}」没有任何消息，归档后默认列表不再展示。`,
      okText: '归档',
      cancelText: '取消',
      onOk: async () => {
        try {
          await archiveTopic(row.topic_id);
          message.success('已归档');
          await load();
        } catch (error) {
          message.error(error instanceof ApiError ? error.message : '归档失败');
        }
      },
    });
  };

  const filtered = topics.filter((item) =>
    keyword ? item.name.toLowerCase().includes(keyword.trim().toLowerCase()) : true,
  );

  const warnings = overview?.warnings ?? [];

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>分类治理</h1>
          <p>回答“现在有哪些分类”。含膨胀监控、命名质量、合并建议、孤儿分类。</p>
        </div>
        <div className="mo-page-actions">
          {canWrite && (
            <>
              <button type="button" className="mo-btn mo-btn-sm" onClick={handleArchiveOrphans}>
                归档空分类
              </button>
              <button
                type="button"
                className="mo-btn mo-btn-sm mo-btn-primary"
                onClick={() => navigate('/system/flags')}
              >
                调 AI 建类开关
              </button>
            </>
          )}
        </div>
      </div>

      {warnings.map((warning) => (
        <div
          className={`mo-banner ${warning.level === 'warning' ? '' : 'is-info'}`}
          key={warning.title}
        >
          <span>
            {warning.title}
            {warning.detail ? ` — ${warning.detail}` : ''}
          </span>
          {canWrite && (
            <button
              type="button"
              className="mo-btn mo-btn-sm"
              onClick={() => navigate('/system/flags')}
            >
              去关闭
            </button>
          )}
        </div>
      ))}

      <div className="mo-kpi-grid" style={{ marginBottom: 14 }}>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">分类总数</div>
          <div className="mo-kpi-value">{overview?.total ?? 0}</div>
          <div className="mo-kpi-delta is-flat">未归档分类</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">AI 建类占比</div>
          <div className="mo-kpi-value">
            {overview?.ai_ratio === null || overview?.ai_ratio === undefined
              ? '—'
              : `${overview.ai_ratio.toFixed(1)}%`}
          </div>
          <div className="mo-kpi-delta is-flat">
            {overview?.ai_count ?? 0} / {overview?.total ?? 0}
          </div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">空分类</div>
          <div className="mo-kpi-value">{overview?.empty_count ?? 0}</div>
          <div className="mo-kpi-delta is-flat">可批量归档</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">本周新增</div>
          <div className="mo-kpi-value">{overview?.new_this_week ?? 0}</div>
          <div className="mo-kpi-delta is-flat">告警阈值 {overview?.weekly_new_threshold ?? '—'}</div>
        </div>
      </div>

      <div className="mo-split-2" style={{ marginBottom: 14 }}>
        <div className="mo-card">
          <div className="mo-card-head">
            <h2>近 30 天分类数增长</h2>
            <span className="mo-sub">颜色标出 AI 自动建类带来的增长</span>
          </div>
          <div className="mo-card-body">
            <div className="mo-bars is-dense">
              {series.length === 0 ? (
                <div className="mo-empty" style={{ width: '100%' }}>
                  暂无增长数据
                </div>
              ) : (
                series.map((item, index) => (
                  <div className="mo-bar-col" key={item.date}>
                    <div
                      className={`mo-bar ${index >= series.length - 6 ? 'is-alt' : ''}`}
                      style={{ height: `${Math.max((item.created / growthMax) * 100, 4)}%` }}
                      title={`${item.date} 新增 ${item.created}，累计 ${item.total}`}
                    />
                    <div className="mo-bar-x">
                      {index % 7 === 0 || index === series.length - 1
                        ? item.date.slice(5)
                        : ''}
                    </div>
                  </div>
                ))
              )}
            </div>
          </div>
        </div>

        <div className="mo-card">
          <div className="mo-card-head">
            <h2>合并建议</h2>
            <span className="mo-sub">需人工确认后执行</span>
          </div>
          <div className="mo-card-body mo-stack" style={{ gap: 10 }}>
            {merged.length === 0 ? (
              <div className="mo-empty">暂无合并建议</div>
            ) : (
              merged.slice(0, 4).map((item) => (
                <div
                  className="mo-banner"
                  style={{ margin: 0, fontWeight: 600 }}
                  key={`${item.source_topic_id}-${item.target_topic_id}`}
                >
                  <span>
                    「{item.source_name}」建议合并到「{item.target_name}」 — {item.reason}
                  </span>
                  {canWrite && (
                    <button
                      type="button"
                      className="mo-btn mo-btn-sm"
                      onClick={() =>
                        handleMerge(
                          { topic_id: item.source_topic_id, name: item.source_name },
                          { topic_id: item.target_topic_id, name: item.target_name },
                        )
                      }
                    >
                      合并
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        </div>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>全部分类</h2>
          <span className="mo-sub">按消息数排序</span>
          <div className="mo-right">
            {canWrite && (
              <button
                type="button"
                className="mo-btn mo-btn-sm"
                onClick={() => {
                  // downloadCsv 失败会抛 ApiError，必须捕获后提示，否则用户点了没反应。
                  downloadCsv('/admin/v1/classification/export', '分类治理.csv').catch((error) => {
                    message.error(error instanceof ApiError ? error.message : '导出失败');
                  });
                }}
              >
                导出 CSV
              </button>
            )}
            <input
              className="mo-btn mo-btn-sm"
              placeholder="搜索分类名"
              value={keyword}
              onChange={(event) => setKeyword(event.target.value)}
              style={{ width: 180, fontWeight: 400 }}
            />
          </div>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th>分类名</th>
              <th>来源</th>
              <th className="is-num">消息数</th>
              <th className="is-num">7 天新增</th>
              <th className="is-num">改判率</th>
              <th className="is-num">平均置信度</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  正在加载…
                </td>
              </tr>
            ) : filtered.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  没有匹配的分类
                </td>
              </tr>
            ) : (
              filtered.map((row) => (
                <tr key={row.topic_id}>
                  <td>{row.name}</td>
                  <td>
                    <span
                      className={`mo-tag ${row.origin === 'ai' ? 'mo-tag-amber' : 'mo-tag-gray'}`}
                    >
                      {row.origin === 'ai' ? 'AI' : '人工'}
                    </span>
                  </td>
                  <td className="is-num">{row.message_count.toLocaleString()}</td>
                  <td className="is-num">+{row.new_7d}</td>
                  <td className="is-num">{formatRatio(row.correction_rate)}</td>
                  <td className="is-num">
                    {row.avg_confidence === null ? '—' : row.avg_confidence.toFixed(2)}
                  </td>
                  <td>
                    {canWrite && row.message_count === 0 ? (
                      <button
                        type="button"
                        className="mo-btn mo-btn-sm mo-btn-ghost"
                        onClick={() => handleArchiveOne(row)}
                      >
                        归档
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
    </>
  );
}
