// 归类阈值调试台。
// 对照《管理后台-交互原型》的“归类阈值调试台”：
// 左侧双阈值滑块与三区间示意，右侧 7 天真实推理回放；
// 下方灰度发布、阈值-自动归入比例曲线与版本历史。
//
// 说明：原型里的“阈值-准确率曲线”需要为每个阈值单独跑一遍评测。
// 当前后端只保存“当前生产 Prompt”的一次评测结果，无法诚实地画出每个阈值的准确率，
// 因此这里改为“阈值-自动归入比例曲线”，数据仍来自同一批推理回放，界面结构保持一致。

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Col,
  Divider,
  Empty,
  InputNumber,
  Row,
  Slider,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  CloudDownloadOutlined,
  ReloadOutlined,
  RollbackOutlined,
  SaveOutlined,
} from '@ant-design/icons';
import {
  createThreshold,
  fetchEvals,
  fetchThresholds,
  replayThresholds,
  rollbackThreshold,
  type EvalRun,
  type ThresholdConfig,
  type ThresholdReplay,
} from '../api/ai';
import { useAuth } from '../auth/AuthContext';

const LABEL_TEXT: Record<string, string> = {
  production: '生产',
  canary: '灰度',
  draft: '草稿',
  archived: '归档',
};

const LABEL_COLOR: Record<string, string> = {
  production: 'green',
  canary: 'gold',
  draft: 'blue',
  archived: 'default',
};

function formatPercent(value: number | null): string {
  if (value === null || value === undefined) return '--';
  return `${(value * 100).toFixed(1)}%`;
}

function formatTime(value: string | null): string {
  if (!value) return '—';
  return new Date(value).toLocaleString('zh-CN', { hour12: false });
}

export function AiThresholdPage() {
  const { admin } = useAuth();
  const canWrite =
    admin !== null && ['product', 'algorithm', 'admin'].includes(admin.role);

  const [data, setData] = useState<Awaited<ReturnType<typeof fetchThresholds>> | null>(
    null,
  );
  const [latestEval, setLatestEval] = useState<EvalRun | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [autoSort, setAutoSort] = useState(0.78);
  const [autoNew, setAutoNew] = useState(0.85);
  const [maxSuggestions, setMaxSuggestions] = useState(1);
  const [rollout, setRollout] = useState(20);
  const [replay, setReplay] = useState<ThresholdReplay | null>(null);
  const [curve, setCurve] = useState<
    Array<{ threshold: number; autoRatio: number | null }>
  >([]);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [thresholds, evals] = await Promise.all([
        fetchThresholds(),
        fetchEvals().catch(() => ({ items: [] as EvalRun[] })),
      ]);
      setData(thresholds);
      setLatestEval(evals.items[0] ?? null);

      if (thresholds.production) {
        setAutoSort(thresholds.production.auto_sort_threshold);
        setAutoNew(thresholds.production.auto_new_topic_threshold);
        setMaxSuggestions(thresholds.production.max_suggestions);
      }
      if (thresholds.replay) {
        setReplay(thresholds.replay);
      }
      setError(null);

      // 曲线：对 0.50 到 0.95 的 10 个阈值各回放一次。
      // 这些请求只读 ai_runs，不调用模型，可以接受。
      const candidates = Array.from({ length: 10 }, (_, index) =>
        Number((0.5 + index * 0.05).toFixed(2)),
      );
      const points = await Promise.all(
        candidates.map(async (threshold) => {
          try {
            const item = await replayThresholds(
              threshold,
              Math.max(threshold, 0.6),
            );
            return { threshold, autoRatio: item.auto_ratio };
          } catch {
            return { threshold, autoRatio: null };
          }
        }),
      );
      setCurve(points);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // 滑块变化后，等 350 毫秒再请求回放，避免拖动过程中发出十几条请求。
  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(() => {
      void replayThresholds(autoSort, autoNew)
        .then((result) => {
          if (!cancelled) setReplay(result);
        })
        .catch(() => {
          // 回放失败不影响页面其他部分，保留上一次结果。
        });
    }, 350);
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [autoSort, autoNew]);

  const production = data?.production ?? null;
  const canary = data?.canary ?? null;
  const changed =
    production !== null &&
    (Math.abs(autoSort - production.auto_sort_threshold) > 0.0001 ||
      Math.abs(autoNew - production.auto_new_topic_threshold) > 0.0001 ||
      maxSuggestions !== production.max_suggestions);

  const applyProduction = () => {
    if (!production) return;
    setAutoSort(production.auto_sort_threshold);
    setAutoNew(production.auto_new_topic_threshold);
    setMaxSuggestions(production.max_suggestions);
  };

  const save = async (percent: number) => {
    if (autoNew < autoSort) {
      message.warning('自动建类阈值不能低于自动归类阈值');
      return;
    }
    setSaving(true);
    try {
      const row = await createThreshold({
        auto_sort_threshold: autoSort,
        auto_new_topic_threshold: autoNew,
        max_suggestions: maxSuggestions,
        rollout_percent: percent,
        publish: true,
      });
      message.success(
        percent >= 100
          ? `已全量发布 ${row.config_version}`
          : `已灰度发布 ${row.config_version}（${percent}%）`,
      );
      await load();
    } catch (err) {
      message.error(err instanceof Error ? err.message : '保存失败');
    } finally {
      setSaving(false);
    }
  };

  const handleRollback = () => {
    if (!production) return;
    void (async () => {
      setSaving(true);
      try {
        const row = await rollbackThreshold();
        message.success(`已回滚到 ${row.config_version}`);
        await load();
      } catch (err) {
        message.error(err instanceof Error ? err.message : '回滚失败');
      } finally {
        setSaving(false);
      }
    })();
  };

  const handleExport = async () => {
    const payload = {
      auto_sort_threshold: autoSort,
      auto_new_topic_threshold: autoNew,
      max_suggestions: maxSuggestions,
      rollout_percent: rollout,
      production: production?.config_version ?? null,
    };
    try {
      await navigator.clipboard.writeText(JSON.stringify(payload, null, 2));
      message.success('当前配置已复制到剪贴板');
    } catch {
      message.warning('浏览器不允许访问剪贴板，请手动复制');
    }
  };

  const historyColumns: ColumnsType<ThresholdConfig> = useMemo(
    () => [
      {
        title: '版本',
        dataIndex: 'config_version',
        render: (value: string) => <Typography.Text code>{value}</Typography.Text>,
      },
      {
        title: '标签',
        dataIndex: 'label',
        render: (label: string) => (
          <Tag color={LABEL_COLOR[label] ?? 'default'}>
            {LABEL_TEXT[label] ?? label}
          </Tag>
        ),
      },
      {
        title: '自动归类',
        dataIndex: 'auto_sort_threshold',
        align: 'right',
        render: (value: number) => value.toFixed(2),
      },
      {
        title: '自动建类',
        dataIndex: 'auto_new_topic_threshold',
        align: 'right',
        render: (value: number) => value.toFixed(2),
      },
      {
        title: '候选上限',
        dataIndex: 'max_suggestions',
        align: 'right',
      },
      {
        title: '灰度比例',
        dataIndex: 'rollout_percent',
        align: 'right',
        render: (value: number) => `${value}%`,
      },
      {
        title: '操作人',
        dataIndex: 'operator',
        render: (value: string | null) => value ?? '—',
      },
      {
        title: '发布时间',
        dataIndex: 'published_at',
        render: (value: string | null) => (
          <Typography.Text type="secondary">{formatTime(value)}</Typography.Text>
        ),
      },
    ],
    [],
  );

  if (loading && !data) {
    return (
      <div style={{ padding: 80, textAlign: 'center' }}>
        <Spin size="large" />
        <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
          正在加载阈值配置…
        </Typography.Paragraph>
      </div>
    );
  }

  const total = replay?.total ?? 0;
  const autoPercent = total ? (replay?.auto_sorted ?? 0) / total : 0;
  const reviewPercent = total ? (replay?.review ?? 0) / total : 0;
  const evalAccuracy = latestEval?.accuracy ?? null;

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 4 }}>
        <Col>
          <Typography.Title level={3} style={{ marginBottom: 4 }}>
            归类阈值调试台
          </Typography.Title>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
            改阈值不需要发版。先看分流模拟，再灰度，最后全量。
          </Typography.Paragraph>
        </Col>
        <Col>
          <Space wrap>
            <Button icon={<CloudDownloadOutlined />} onClick={() => void handleExport()}>
              导出配置
            </Button>
            <Button
              icon={<RollbackOutlined />}
              onClick={handleRollback}
              disabled={!canWrite || saving || !production}
            >
              回滚到上一版
            </Button>
            <Button
              icon={<ReloadOutlined />}
              onClick={() => void load()}
              loading={loading}
            >
              刷新
            </Button>
            <Tooltip title={canWrite ? '' : '当前角色只能查看'}>
              <Button
                type="primary"
                icon={<SaveOutlined />}
                loading={saving}
                disabled={!canWrite}
                onClick={() => void save(rollout)}
              >
                保存并灰度 {rollout}%
              </Button>
            </Tooltip>
          </Space>
        </Col>
      </Row>

      {error && (
        <Alert
          type="error"
          showIcon
          message="阈值配置加载失败"
          description={error}
          style={{ margin: '16px 0' }}
        />
      )}

      <Alert
        type="info"
        showIcon
        style={{ marginTop: 16 }}
        message={
          production
            ? `当前线上：自动归类阈值 ${production.auto_sort_threshold.toFixed(
                2,
              )} · 自动建类阈值 ${production.auto_new_topic_threshold.toFixed(
                2,
              )} · 候选上限 ${production.max_suggestions} 个`
            : '当前没有生产阈值，请先保存一个版本'
        }
        action={
          <Button size="small" onClick={applyProduction} disabled={!production}>
            回到线上值
          </Button>
        }
        description={
          canary
            ? `灰度中：${canary.config_version} · ${canary.rollout_percent}% 用户命中新阈值`
            : undefined
        }
      />

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} xl={10}>
          <Card title="阈值设置" extra={<Typography.Text type="secondary">双阈值三区间</Typography.Text>}>
            <Typography.Text strong>自动归类阈值</Typography.Text>
            <Slider
              min={0.5}
              max={0.95}
              step={0.01}
              value={autoSort}
              onChange={(value) => {
                setAutoSort(value);
                if (autoNew < value) setAutoNew(value);
              }}
              tooltip={{ formatter: (value) => Number(value).toFixed(2) }}
            />
            <Row justify="space-between">
              <Typography.Text type="secondary">0.50 宽进</Typography.Text>
              <Typography.Text code>{autoSort.toFixed(2)}</Typography.Text>
              <Typography.Text type="secondary">0.95 严进</Typography.Text>
            </Row>

            <div
              style={{
                display: 'flex',
                height: 34,
                marginTop: 12,
                borderRadius: 6,
                overflow: 'hidden',
                color: '#fff',
                fontSize: 12,
                lineHeight: '34px',
                textAlign: 'center',
              }}
            >
              <div
                style={{
                  flexGrow: Math.max(0.001, reviewPercent),
                  background: '#faad14',
                }}
              >
                进待审核 {(reviewPercent * 100).toFixed(0)}%
              </div>
              <div
                style={{
                  flexGrow: Math.max(0.001, autoPercent),
                  background: '#52c41a',
                }}
              >
                自动归入 {(autoPercent * 100).toFixed(0)}%
              </div>
            </div>

            <Divider />

            <Typography.Text strong>自动建类阈值</Typography.Text>
            <Typography.Paragraph type="secondary" style={{ margin: '4px 0 0' }}>
              置信度达标且没有匹配分类时，才可能新建分类。
            </Typography.Paragraph>
            <Slider
              min={0.6}
              max={0.99}
              step={0.01}
              value={autoNew}
              onChange={(value) => setAutoNew(Math.max(value, autoSort))}
              tooltip={{ formatter: (value) => Number(value).toFixed(2) }}
            />
            <Row justify="space-between">
              <Typography.Text type="secondary">0.60</Typography.Text>
              <Typography.Text code>{autoNew.toFixed(2)}</Typography.Text>
              <Typography.Text type="secondary">0.99</Typography.Text>
            </Row>

            <Divider />

            <Space>
              <Typography.Text>候选分类上限</Typography.Text>
              <InputNumber
                min={1}
                max={3}
                value={maxSuggestions}
                onChange={(value) => setMaxSuggestions(value ?? 1)}
                disabled={!canWrite}
              />
              <Typography.Text type="secondary">低置信时展示给用户的候选数量</Typography.Text>
            </Space>
          </Card>
        </Col>

        <Col xs={24} xl={14}>
          <Card
            title="分流模拟"
            extra={
              <Typography.Text type="secondary">
                近 {replay?.days ?? 7} 天 {total.toLocaleString()} 条推理回放
              </Typography.Text>
            }
          >
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
                gap: 16,
              }}
            >
              <Card size="small">
                <Statistic
                  title="自动归入"
                  value={replay?.auto_sorted ?? 0}
                  suffix="条"
                  valueStyle={{ color: '#52c41a' }}
                />
                <Typography.Text type="secondary">
                  {formatPercent(replay?.auto_ratio ?? null)}
                </Typography.Text>
              </Card>
              <Card size="small">
                <Statistic
                  title="进待审核"
                  value={replay?.review ?? 0}
                  suffix="条"
                  valueStyle={{ color: '#faad14' }}
                />
                <Typography.Text type="secondary">
                  {formatPercent(replay?.review_ratio ?? null)}
                </Typography.Text>
              </Card>
              <Card size="small">
                <Statistic
                  title="预计人工成本"
                  value={replay?.review ?? 0}
                  suffix="次"
                />
                <Typography.Text type="secondary">每次决定约 9 秒</Typography.Text>
              </Card>
              <Card size="small">
                <Statistic
                  title="最近评测准确率"
                  value={evalAccuracy === null ? '--' : evalAccuracy.toFixed(1)}
                  suffix={evalAccuracy === null ? '' : '%'}
                />
                <Typography.Text type="secondary">
                  {latestEval
                    ? `${latestEval.target_a} · ${latestEval.answered_count} 条样本`
                    : '尚未跑评测'}
                </Typography.Text>
              </Card>
            </div>

            <Divider />

            <div style={{ display: 'grid', gap: 8 }}>
              <Row justify="space-between">
                <Typography.Text type="secondary">自动归类阈值</Typography.Text>
                <Typography.Text>
                  {changed
                    ? `${production?.auto_sort_threshold.toFixed(2) ?? '--'} → ${autoSort.toFixed(2)}`
                    : '未改动'}
                </Typography.Text>
              </Row>
              <Row justify="space-between">
                <Typography.Text type="secondary">自动建类阈值</Typography.Text>
                <Typography.Text>
                  {production &&
                  Math.abs(autoNew - production.auto_new_topic_threshold) > 0.0001
                    ? `${production.auto_new_topic_threshold.toFixed(2)} → ${autoNew.toFixed(2)}`
                    : '未改动'}
                </Typography.Text>
              </Row>
              <Row justify="space-between">
                <Typography.Text type="secondary">预计自动归入</Typography.Text>
                <Typography.Text>
                  {replay
                    ? `${replay.auto_sorted.toLocaleString()} 条（${formatPercent(
                        replay.auto_ratio,
                      )}）`
                    : '—'}
                </Typography.Text>
              </Row>
              <Row justify="space-between">
                <Typography.Text type="secondary">预计待审核新增</Typography.Text>
                <Typography.Text>
                  {replay
                    ? `${replay.review.toLocaleString()} 条（${formatPercent(
                        replay.review_ratio,
                      )}）`
                    : '—'}
                </Typography.Text>
              </Row>
            </div>
          </Card>
        </Col>
      </Row>

      {changed && (
        <Alert
          type="warning"
          showIcon
          style={{ marginTop: 16 }}
          message="当前滑块与线上值不同"
          description="确认无误后点击右上角“保存并灰度”，先让 20% 用户命中；观察稳定后再全量。"
          action={
            <Space>
              <Button size="small" onClick={() => void save(100)} disabled={!canWrite}>
                全量发布
              </Button>
            </Space>
          }
        />
      )}

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} xl={12}>
          <Card title="灰度发布" extra={<Typography.Text type="secondary">按 user_id 一致性哈希分桶</Typography.Text>}>
            <Row justify="space-between" align="middle">
              <Typography.Text type="secondary">灰度比例</Typography.Text>
              <Typography.Text code>{rollout}%</Typography.Text>
            </Row>
            <Slider
              min={0}
              max={100}
              step={10}
              value={rollout}
              onChange={setRollout}
              disabled={!canWrite}
            />
            <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
              同一用户始终落在同一个桶里，不会今天命中灰度、明天又回到旧配置。
              命中停止条件（准确率下降超过 2 个百分点，或待审核存量上升超过 30%）
              时会自动回滚，并写入变更审计；自动监控在 M6 接入。
            </Typography.Paragraph>
            <Space style={{ marginTop: 12 }}>
              <Button
                type="primary"
                size="small"
                loading={saving}
                disabled={!canWrite}
                onClick={() => void save(rollout)}
              >
                保存并灰度
              </Button>
              <Button
                size="small"
                disabled={!canWrite}
                onClick={() => void save(100)}
              >
                保存并全量
              </Button>
            </Space>
          </Card>
        </Col>

        <Col xs={24} xl={12}>
          <Card
            title="阈值-自动归入比例曲线"
            extra={<Typography.Text type="secondary">近 7 天推理回放</Typography.Text>}
          >
            {curve.length ? (
              <div
                style={{
                  display: 'flex',
                  alignItems: 'flex-end',
                  gap: 6,
                  height: 180,
                  borderBottom: '1px solid #f0f0f0',
                  paddingTop: 8,
                }}
              >
                {curve.map((point) => {
                  const ratio = point.autoRatio ?? 0;
                  const highlighted =
                    Math.abs(point.threshold - autoSort) < 0.025;
                  return (
                    <Tooltip
                      key={point.threshold}
                      title={`阈值 ${point.threshold.toFixed(2)}：自动归入 ${formatPercent(
                        point.autoRatio,
                      )}`}
                    >
                      <div
                        style={{
                          flex: 1,
                          display: 'flex',
                          flexDirection: 'column',
                          alignItems: 'center',
                          gap: 4,
                        }}
                      >
                        <div
                          style={{
                            width: '100%',
                            maxWidth: 32,
                            height: Math.max(6, Math.round(ratio * 160)),
                            borderRadius: '4px 4px 0 0',
                            background: highlighted ? '#1677ff' : '#91caff',
                          }}
                        />
                        <span style={{ fontSize: 10, color: '#999' }}>
                          {point.threshold.toFixed(2)}
                        </span>
                      </div>
                    </Tooltip>
                  );
                })}
              </div>
            ) : (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="暂无推理记录，无法回放"
              />
            )}
            <Typography.Paragraph type="secondary" style={{ margin: '12px 0 0' }}>
              柱高 = 该阈值下的自动归入比例。当前阈值所在柱高亮。
              回放只读取历史置信度，不会重新调用模型。
            </Typography.Paragraph>
          </Card>
        </Col>
      </Row>

      <Card
        title="版本历史"
        extra={<Typography.Text type="secondary">只增不改 · 回滚只挪标签</Typography.Text>}
        style={{ marginTop: 16 }}
      >
        <Table
          rowKey="config_version"
          size="middle"
          pagination={false}
          columns={historyColumns}
          dataSource={data?.items ?? []}
          locale={{
            emptyText: (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有阈值版本" />
            ),
          }}
        />
      </Card>
    </div>
  );
}
