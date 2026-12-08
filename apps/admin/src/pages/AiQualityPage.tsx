import { useCallback, useEffect, useMemo, useState } from 'react';
import { App, Select, Spin } from 'antd';
import { useNavigate } from 'react-router-dom';
import { fetchQuality, type QualityData } from '../api/ai';
import { fetchQualityHeatmap, type QualityHeatmap } from '../api/dashboard';

// 判定质量台：严格对照原型的 quality 页面。
// 结构：页面头 → 信息条 → 四张指标卡 → 置信度 × 分类热力表 → 左分类健康表、右异常样本池。
//
// 数据边界（与原型文案一致）：本机来源只有判定标记，没有正文；
// 异常样本池里只展示微信来源的原文，所以这里不显示“本机来源”的样本。

function formatRate(value: number | null): string {
  if (value === null || value === undefined) {
    return '—';
  }
  return `${(value * 100).toFixed(1)}%`;
}

function formatTime(value: string | null): string {
  if (!value) {
    return '—';
  }
  return new Date(value).toLocaleString('zh-CN', { hour12: false });
}

// 热力色阶：改判率越低越绿，越高越红。原型用 <10% / 10%–25% / >25% 三档，
// 这里再加一档极高，避免 60% 和 26% 显示成同一个颜色。
function heatStyle(rate: number | null): { background: string; color: string } {
  if (rate === null) {
    return { background: 'transparent', color: 'var(--mo-secondary)' };
  }
  if (rate < 0.1) {
    return { background: 'rgba(36, 99, 78, 0.13)', color: 'var(--mo-green)' };
  }
  if (rate < 0.25) {
    return { background: 'rgba(128, 80, 43, 0.13)', color: 'var(--mo-amber)' };
  }
  if (rate < 0.4) {
    return { background: 'rgba(161, 43, 36, 0.16)', color: 'var(--mo-red)' };
  }
  return { background: 'rgba(161, 43, 36, 0.26)', color: 'var(--mo-red)' };
}

export function AiQualityPage() {
  const { message } = App.useApp();
  const navigate = useNavigate();
  const [data, setData] = useState<QualityData | null>(null);
  const [heatmap, setHeatmap] = useState<QualityHeatmap | null>(null);
  const [days, setDays] = useState(7);
  const [source, setSource] = useState('all');
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchQuality());
    } catch (error) {
      message.error(error instanceof Error ? error.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    // 热力图是增强信息，失败不阻塞质量台主数据。
    fetchQualityHeatmap(days)
      .then(setHeatmap)
      .catch(() => setHeatmap(null));
  }, [days]);

  const states = data?.states ?? {};
  const cellMap = useMemo(
    () => new Map((heatmap?.cells ?? []).map((cell) => [`${cell.bucket}|${cell.topic}`, cell])),
    [heatmap],
  );

  // 分类健康表：从热力图按分类汇总，避免再写一个专用接口。
  const topicRows = useMemo(() => {
    if (!heatmap?.cells?.length) {
      return [];
    }
    const totals = new Map<string, { count: number; corrected: number }>();
    heatmap.cells.forEach((cell) => {
      const current = totals.get(cell.topic) ?? { count: 0, corrected: 0 };
      current.count += cell.count;
      current.corrected += cell.corrected;
      totals.set(cell.topic, current);
    });
    return [...totals.entries()]
      .map(([topic, value]) => ({
        topic,
        count: value.count,
        rate: value.count ? value.corrected / value.count : null,
      }))
      .sort((a, b) => b.count - a.count);
  }, [heatmap]);

  const samples = data?.low_confidence_samples ?? [];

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
          <h1>判定质量台</h1>
          <p>
            运营侧看的是判定质量全景，不是某一条消息。用户自己的待审核由本人在 App 处理；
            本台没有“替用户归类”的权限。
          </p>
        </div>
        <div className="mo-page-actions">
          <Select
            size="small"
            value={source}
            onChange={setSource}
            style={{ width: 190 }}
            options={[
              { value: 'all', label: '全部来源' },
              { value: 'wechat', label: '微信来源（可见原文）' },
              { value: 'local', label: '本机来源（仅标记）' },
            ]}
          />
        </div>
      </div>

      <div className="mo-banner is-info">
        <span>本机来源内容不上云：列表只展示判定标记，无正文、无附件名、无文件名</span>
      </div>

      <div className="mo-kpi-grid" style={{ marginBottom: 14 }}>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">待审核</div>
          <div className="mo-kpi-value">{states.review ?? 0}</div>
          <div className="mo-kpi-delta is-flat">用户侧未归类队列</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">已自动归入</div>
          <div className="mo-kpi-value">{states.auto_sorted ?? 0}</div>
          <div className="mo-kpi-delta is-up">AI 直接判定</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">人工已处理</div>
          <div className="mo-kpi-value">{states.manual_sorted ?? 0}</div>
          <div className="mo-kpi-delta is-flat">含改选与新建分类</div>
        </div>
        <div className="mo-card mo-kpi">
          <div className="mo-kpi-label">近 7 天推理成功率</div>
          <div className="mo-kpi-value">{formatRate(data?.runs.success_rate ?? null)}</div>
          <div className="mo-kpi-delta is-flat">
            成功 {data?.runs.success ?? 0} / {data?.runs.total ?? 0}
          </div>
        </div>
      </div>

      <div className="mo-card" style={{ marginBottom: 14 }}>
        <div className="mo-card-head">
          <h2>置信度 × 分类热力表</h2>
          <span className="mo-sub">格子内为条数，颜色越深代表改判率越高</span>
          <div className="mo-right">
            <Select
              size="small"
              value={days}
              onChange={setDays}
              style={{ width: 96 }}
              options={[
                { value: 7, label: '近 7 天' },
                { value: 14, label: '近 14 天' },
                { value: 30, label: '近 30 天' },
              ]}
            />
          </div>
        </div>
        <div className="mo-card-body">
          {!heatmap || heatmap.total === 0 ? (
            <div className="mo-empty">所选时间范围内没有可用于热力表的推理记录</div>
          ) : (
            <>
              <div style={{ overflowX: 'auto' }}>
                <table className="mo-heat">
                  <thead>
                    <tr>
                      <th />
                      {heatmap.topics.map((topic) => (
                        <th key={topic} title={topic}>
                          {topic}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {heatmap.buckets.map((bucket) => (
                      <tr key={bucket}>
                        <td className="is-rowlabel">{bucket}</td>
                        {heatmap.topics.map((topic) => {
                          const cell = cellMap.get(`${bucket}|${topic}`);
                          const style = heatStyle(cell?.correction_rate ?? null);
                          return (
                            <td
                              key={`${bucket}-${topic}`}
                              className={cell ? undefined : 'is-empty'}
                              style={style}
                              title={
                                cell
                                  ? `${bucket} · ${topic}\n条数 ${cell.count}，改判率 ${formatRate(
                                      cell.correction_rate,
                                    )}`
                                  : '无数据'
                              }
                            >
                              {cell ? cell.count.toLocaleString() : '—'}
                            </td>
                          );
                        })}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <div className="mo-legend" style={{ marginTop: 12 }}>
                <span>
                  <i style={{ background: 'rgba(36, 99, 78, 0.13)' }} />
                  改判率 &lt; 10%
                </span>
                <span>
                  <i style={{ background: 'rgba(128, 80, 43, 0.13)' }} />
                  10% – 25%
                </span>
                <span>
                  <i style={{ background: 'rgba(161, 43, 36, 0.16)' }} />
                  25% – 40%
                </span>
                <span>
                  <i style={{ background: 'rgba(161, 43, 36, 0.26)' }} />
                  &gt; 40%（建议调阈值或改 Prompt）
                </span>
              </div>
            </>
          )}
        </div>
      </div>

      <div className="mo-split-2">
        <div className="mo-card">
          <div className="mo-card-head">
            <h2>分类健康度</h2>
            <span className="mo-sub">点分类名进入分类治理</span>
            <div className="mo-right">
              <button
                type="button"
                className="mo-btn mo-btn-sm mo-btn-ghost"
                onClick={() => navigate('/classification')}
              >
                全部分类
              </button>
            </div>
          </div>
          {topicRows.length === 0 ? (
            <div className="mo-empty" style={{ margin: 16 }}>
              暂无分类样本
            </div>
          ) : (
            <table className="mo-table">
              <thead>
                <tr>
                  <th>分类</th>
                  <th className="is-num">样本</th>
                  <th className="is-num">改判率</th>
                  <th>健康</th>
                </tr>
              </thead>
              <tbody>
                {topicRows.slice(0, 10).map((row) => (
                  <tr key={row.topic}>
                    <td
                      style={{ cursor: 'pointer', color: 'var(--mo-accent)' }}
                      onClick={() => navigate('/classification')}
                    >
                      {row.topic}
                    </td>
                    <td className="is-num">{row.count.toLocaleString()}</td>
                    <td className="is-num">{formatRate(row.rate)}</td>
                    <td>
                      <span
                        className={`mo-tag ${
                          (row.rate ?? 0) >= 0.25
                            ? 'mo-tag-red'
                            : (row.rate ?? 0) >= 0.1
                              ? 'mo-tag-amber'
                              : 'mo-tag-green'
                        }`}
                      >
                        {(row.rate ?? 0) >= 0.25
                          ? '需优化'
                          : (row.rate ?? 0) >= 0.1
                            ? '观察'
                            : '良好'}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>

        <div className="mo-card">
          <div className="mo-card-head">
            <h2>异常样本池</h2>
            <span className="mo-sub">置信度低于阈值，按进入原因聚合</span>
          </div>
          <div className="mo-card-body mo-stack" style={{ gap: 10 }}>
            {samples.length === 0 ? (
              <div className="mo-empty">近 7 天没有低置信样本</div>
            ) : (
              samples.slice(0, 5).map((item) => (
                <div
                  key={item.run_id}
                  style={{
                    padding: '10px 12px',
                    borderRadius: 10,
                    background: 'var(--mo-nested)',
                  }}
                >
                  <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                    <span className="mo-mono">{item.run_id.slice(0, 8)}</span>
                    <span className="mo-tag mo-tag-accent">微信来源</span>
                    <span className="mo-tag mo-tag-amber">
                      置信度 {item.confidence === null ? '--' : item.confidence.toFixed(3)}
                    </span>
                  </div>
                  <p style={{ margin: '6px 0 0', fontWeight: 650 }}>
                    {item.message || '（无正文）'}
                  </p>
                  <p style={{ margin: '4px 0 0', fontSize: 12, color: 'var(--mo-secondary)' }}>
                    {item.reason ?? '无理由'} · {formatTime(item.created_at)}
                  </p>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </>
  );
}
