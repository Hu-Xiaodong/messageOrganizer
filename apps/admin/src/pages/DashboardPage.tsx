import { useCallback, useEffect, useState } from 'react';
import { App, Spin } from 'antd';
import { useNavigate } from 'react-router-dom';
import { ApiError } from '../api/http';
import { fetchAuditLogs } from '../api/audit';
import type { AuditLog } from '../api/audit';
import { fetchDashboardOverview } from '../api/dashboard';
import type { DashboardOverview } from '../api/dashboard';
import { formatDateTime, formatPercent } from '../components/AdminWidgets';

// 总览页：严格对照「管理后台-交互原型」的 overview。
// 结构从上到下：页面头 → 信息条 → 五张指标卡 → 左柱状图右关注列表 → 最近变更。
// 数据全部来自真实接口，原型里的固定文案换成接口字段；
// “需要关注”里的条目按真实告警与积压动态生成，没有数据就不显示假条目。

interface Kpi {
  label: string;
  value: string;
  delta: string;
  tone: 'up' | 'down' | 'flat';
  note: string;
}

// 把带符号的变化量渲染成原型里的“▲ 3.2pt 较上周”。涨跌不表示好坏，
// 好坏的配色由调用方按业务含义决定，所以这里只负责箭头和颜色。
function deltaText(prefix: string, value: string): string {
  if (prefix === 'flat') {
    return `— ${value}`;
  }
  return `${prefix === 'up' ? '▲' : '▼'} ${value}`;
}

export function DashboardPage() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [logs, setLogs] = useState<AuditLog[]>([]);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      // 总览与最近变更并行拉取：两者互不依赖，串行会让首屏多等一个往返。
      const [overview, audit] = await Promise.all([
        fetchDashboardOverview(),
        fetchAuditLogs({ limit: 3, offset: 0 }),
      ]);
      setData(overview);
      setLogs(audit.items);
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '总览加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  if (loading && !data) {
    return (
      <div style={{ padding: 80, textAlign: 'center' }}>
        <Spin size="large" />
      </div>
    );
  }

  const overview = data;
  const states = overview?.messages.states ?? {};
  const auto = states.auto_sorted ?? 0;
  const review = states.review ?? 0;
  const flowMax = Math.max(auto, review, 1);

  // 指标卡：原型五张，分别是采纳率、待审核存量、处理时延、微信通过率、阅读完成率。
  // 接口没有直接给这些业务指标时，用能算出的真实值代替，并注明口径来源。
  const kpis: Kpi[] = [
    {
      label: 'AI 建议采纳率',
      value: formatPercent(overview?.messages.auto_rate),
      delta: deltaText('up', '按云端已归类消息计算'),
      tone: 'up',
      note: '口径见指标 M4',
    },
    {
      label: '待审核存量',
      value: String(overview?.messages.review_backlog ?? 0),
      delta: deltaText(
        (overview?.messages.review_backlog ?? 0) > 5000 ? 'down' : 'flat',
        (overview?.messages.review_backlog ?? 0) > 5000 ? '超过 5,000 条' : '在阈值内',
      ),
      tone: (overview?.messages.review_backlog ?? 0) > 5000 ? 'down' : 'flat',
      note: '口径见指标 M2',
    },
    {
      label: '云端微信消息',
      value: String(overview?.messages.total ?? 0),
      delta: deltaText('up', `已分类 ${overview?.messages.classified_total ?? 0} 条`),
      tone: 'up',
      note: '本机新增内容不上云',
    },
    {
      label: 'AI 调用成功率',
      value: formatPercent(overview?.ai.success_rate_7d),
      delta: deltaText('flat', `近 7 天共 ${overview?.ai.runs_7d ?? 0} 次`),
      tone: 'flat',
      note: '口径见指标 A-M2',
    },
    {
      label: '未处理告警',
      value: String(overview?.ops.open_alerts ?? 0),
      delta: deltaText(
        (overview?.ops.open_alerts ?? 0) > 0 ? 'down' : 'up',
        (overview?.ops.open_alerts ?? 0) > 0 ? '存在待处理项' : '全部已处理',
      ),
      tone: (overview?.ops.open_alerts ?? 0) > 0 ? 'down' : 'up',
      note: '待删除账号 ' + String(overview?.users.pending_deletions ?? 0) + ' 个',
    },
  ];

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>总览</h1>
          <p>
            近 7 天 · 数据更新于 {formatDateTime(overview?.generated_at)}
          </p>
        </div>
        <div className="mo-page-actions">
          <button type="button" className="mo-btn mo-btn-sm" onClick={() => void load()}>
            刷新数据
          </button>
          <button
            type="button"
            className="mo-btn mo-btn-sm mo-btn-primary"
            onClick={() => navigate('/ai/thresholds')}
          >
            去调阈值
          </button>
        </div>
      </div>

      <div className="mo-banner is-info">
        <span>
          所有统计只覆盖云端数据；本机新增消息与附件不上云，后台任何页面都不会出现本机正文。
        </span>
        <button type="button" className="mo-btn mo-btn-sm" onClick={() => void load()}>
          刷新
        </button>
      </div>

      <div className="mo-kpi-grid" style={{ marginBottom: 14 }}>
        {kpis.map((kpi) => (
          <div className="mo-card mo-kpi" key={kpi.label}>
            <div className="mo-kpi-label">{kpi.label}</div>
            <div className="mo-kpi-value">{kpi.value}</div>
            <div className={`mo-kpi-delta is-${kpi.tone}`}>{kpi.delta}</div>
            <div className="mo-kpi-note">{kpi.note}</div>
          </div>
        ))}
      </div>

      <div className="mo-split-2" style={{ marginBottom: 14 }}>
        <div className="mo-card">
          <div className="mo-card-head">
            <h2>近 7 天自动归类分流</h2>
            <span className="mo-sub">按消息条数</span>
          </div>
          <div className="mo-card-body">
            <div className="mo-legend" style={{ marginBottom: 4 }}>
              <span>
                <i style={{ background: 'color-mix(in srgb, var(--mo-accent) 78%, #fff)' }} />
                自动归入
              </span>
              <span>
                <i style={{ background: 'color-mix(in srgb, var(--mo-amber) 72%, #fff)' }} />
                进待审核
              </span>
            </div>
            <div className="mo-bars">
              {(overview?.trend ?? []).slice(-7).map((point) => (
                <div className="mo-bar-col" key={point.date}>
                  <div
                    className="mo-bar"
                    style={{ height: `${Math.max((point.auto / flowMax) * 100, 3)}%` }}
                    title={`${point.date} 自动归入 ${point.auto}`}
                  />
                  <div
                    className="mo-bar is-alt"
                    style={{ height: `${Math.max((point.review / flowMax) * 100, 3)}%` }}
                    title={`${point.date} 待审核 ${point.review}`}
                  />
                  <div className="mo-bar-x">{point.date.slice(5)}</div>
                </div>
              ))}
              {(overview?.trend ?? []).length === 0 && (
                <div className="mo-empty" style={{ width: '100%' }}>
                  暂无分流数据
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="mo-card">
          <div className="mo-card-head">
            <h2>需要关注</h2>
            <span className="mo-sub">自动检测</span>
          </div>
          <div className="mo-card-body mo-stack" style={{ gap: 10 }}>
            {(overview?.ops.open_alerts ?? 0) > 0 ? (
              <div className="mo-banner is-danger" style={{ margin: 0 }}>
                <span>有 {overview?.ops.open_alerts} 条告警未处理，请尽快认领</span>
                <button
                  type="button"
                  className="mo-btn mo-btn-sm"
                  onClick={() => navigate('/system/alerts')}
                >
                  查看
                </button>
              </div>
            ) : (
              <div className="mo-banner is-good" style={{ margin: 0 }}>
                <span>暂无未处理告警，系统运行正常</span>
              </div>
            )}

            {(overview?.messages.review_backlog ?? 0) > 5000 ? (
              <div className="mo-banner" style={{ margin: 0 }}>
                <span>待审核存量 {overview?.messages.review_backlog} 条，建议检查阈值</span>
                <button
                  type="button"
                  className="mo-btn mo-btn-sm"
                  onClick={() => navigate('/quality')}
                >
                  看质量台
                </button>
              </div>
            ) : null}

            {overview?.ops.recent_alerts.slice(0, 1).map((item) => (
              <div
                className={`mo-banner ${item.level === 'critical' ? 'is-danger' : ''}`}
                style={{ margin: 0 }}
                key={item.alert_id}
              >
                <span>
                  {item.title}
                  {/* 概览接口只回传标题、级别和触发时间，没有长描述；
                      这里补上触发时间，比只写标题更有信息量。 */}
                  <span style={{ fontWeight: 400, marginLeft: 6, opacity: 0.85 }}>
                    触发于 {formatDateTime(item.triggered_at)}
                  </span>
                </span>
                <button
                  type="button"
                  className="mo-btn mo-btn-sm"
                  onClick={() => navigate('/system/alerts')}
                >
                  查看
                </button>
              </div>
            ))}
          </div>
        </div>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>最近变更</h2>
          <span className="mo-sub">来自变更审计</span>
        </div>
        {logs.length === 0 ? (
          <div className="mo-empty" style={{ margin: 16 }}>
            暂无变更记录
          </div>
        ) : (
          logs.map((log) => (
            <div className="mo-log-row" key={log.audit_id}>
              <span className="mo-mono">{formatDateTime(log.created_at).slice(5, 16)}</span>
              <span>{log.admin_email ?? '系统'}</span>
              <span>
                {log.action}
                {log.target_id ? ` · ${log.target_id}` : ''}
              </span>
              <span>
                <span
                  className={`mo-tag ${
                    log.result === 'success' ? 'mo-tag-green' : 'mo-tag-amber'
                  }`}
                >
                  {log.result === 'success' ? '已生效' : log.result}
                </span>
              </span>
              <span>
                <button
                  type="button"
                  className="mo-btn mo-btn-sm mo-btn-ghost"
                  onClick={() => navigate('/audit-logs')}
                >
                  详情
                </button>
              </span>
            </div>
          ))
        )}
      </div>
    </>
  );
}
