// 微信收件监控页。
// 对照《管理后台-交互原型》的“微信收件监控”：
// 顶部 5 个 KPI、左侧长轮询健康度柱状图、右侧失败原因分布、
// 底部 Worker 与游标表格。数据每 10 秒自动刷新。

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  Row,
  Space,
  Spin,
  Statistic,
  Table,
  Tag,
  Tooltip,
  Typography,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  CheckCircleOutlined,
  ClockCircleOutlined,
  DownloadOutlined,
  DisconnectOutlined,
  MessageOutlined,
  ReloadOutlined,
  StopOutlined,
  WarningOutlined,
} from '@ant-design/icons';
import {
  fetchWechatMonitor,
  type WechatMonitorData,
  type WechatWorkerRow,
} from '../api/wechat';

// 状态到 AntD 颜色的映射。限流中在表格里单独覆盖为红色。
const STATUS_COLORS: Record<string, string> = {
  active: 'green',
  pending_verify: 'gold',
  expired: 'red',
  qr_wait: 'blue',
  qr_expired: 'default',
  pin_wait: 'purple',
  unbound: 'default',
};

/** 把后台返回的秒数转换成“12s 前 / 3 分钟前”这种易读文本。 */
function formatHeartbeat(value: string | null): string {
  if (!value) return '—';
  const seconds = Math.max(0, Math.round((Date.now() - new Date(value).getTime()) / 1000));
  if (seconds < 60) return `${seconds}s 前`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)} 分钟前`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)} 小时前`;
  return `${Math.floor(seconds / 86400)} 天前`;
}

/** 百分比展示；空值显示 --，避免把“没有数据”误读成 0%。 */
function formatRate(value: number | null): string {
  if (value === null || value === undefined) return '--';
  return `${(value * 100).toFixed(1)}%`;
}

export function WechatMonitorPage() {
  const [data, setData] = useState<WechatMonitorData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async (silent = false) => {
    if (!silent) setLoading(true);
    try {
      const result = await fetchWechatMonitor();
      setData(result);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败');
    } finally {
      if (!silent) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    // 轮询失败时不弹提示，页面顶部会显示错误条；恢复后自动消失。
    const timer = window.setInterval(() => void load(true), 10_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const kpis = data?.kpis;
  const boundTotal = kpis?.bound_total ?? 0;

  const handleExport = () => {
    if (!data) return;
    const lines: string[] = [
      '类型,bot,状态,锁持有者,最后心跳,游标提交延迟(秒),今日去重命中',
      ...data.workers.map((row) =>
        [
          'worker',
          row.bot_id,
          row.status_label,
          row.lock_owner ?? '',
          row.last_poll_at ?? '',
          row.cursor_delay_seconds ?? '',
          row.dedupe_hits_today,
        ].join(','),
      ),
      '',
      '失败原因,数量,占比',
      ...data.failure_distribution.map((item) =>
        [item.label, item.count, `${(item.ratio * 100).toFixed(1)}%`].join(','),
      ),
    ];
    const blob = new Blob([`\uFEFF${lines.join('\n')}`], {
      type: 'text/csv;charset=utf-8',
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = `wechat-monitor-${new Date().toISOString().slice(0, 10)}.csv`;
    anchor.click();
    URL.revokeObjectURL(url);
  };

  const workerColumns: ColumnsType<WechatWorkerRow> = useMemo(
    () => [
      {
        title: 'bot（脱敏）',
        dataIndex: 'bot_id',
        render: (value: string) => <Typography.Text code>{value}</Typography.Text>,
      },
      {
        title: '状态',
        dataIndex: 'status_label',
        render: (label: string, row) => (
          <Tag color={label === '限流中' ? 'red' : STATUS_COLORS[row.status]}>
            {label}
          </Tag>
        ),
      },
      {
        title: '锁持有者',
        dataIndex: 'lock_owner',
        render: (value: string | null) =>
          value ? <Typography.Text code>{value}</Typography.Text> : '—',
      },
      {
        title: '最后心跳',
        dataIndex: 'last_poll_at',
        render: (value: string | null) => (
          <Typography.Text code>{formatHeartbeat(value)}</Typography.Text>
        ),
      },
      {
        title: '游标提交延迟',
        dataIndex: 'cursor_delay_seconds',
        align: 'right',
        render: (value: number | null) =>
          value === null || value === undefined ? '—' : `${value.toFixed(1)}s`,
      },
      {
        title: '今日去重命中',
        dataIndex: 'dedupe_hits_today',
        align: 'right',
      },
    ],
    [],
  );

  if (loading && !data) {
    return (
      <div style={{ padding: 80, textAlign: 'center' }}>
        <Spin size="large" />
        <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
          正在加载微信收件监控…
        </Typography.Paragraph>
      </div>
    );
  }

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 4 }}>
        <Col>
          <Typography.Title level={3} style={{ marginBottom: 4 }}>
            微信收件监控
          </Typography.Title>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
            服务端长轮询 · 去重命中 · 限流与授权失效
          </Typography.Paragraph>
        </Col>
        <Col>
          <Space>
            <Button
              icon={<ReloadOutlined />}
              onClick={() => void load()}
              loading={loading}
            >
              刷新
            </Button>
            <Button icon={<DownloadOutlined />} onClick={handleExport} disabled={!data}>
              导出
            </Button>
          </Space>
        </Col>
      </Row>

      {error && (
        <Alert
          type="error"
          showIcon
          message="监控数据加载失败"
          description={
            <span>
              {error}
              <br />
              常见原因：本机 Redis 没有启动时，轮询统计读取会失败。
              请启动 Redis 后刷新；其他情况请查看服务端日志。
            </span>
          }
          style={{ margin: '16px 0' }}
        />
      )}

      {kpis && (
        <div
          style={{
            display: 'flex',
            flexWrap: 'wrap',
            gap: 16,
            marginTop: 16,
          }}
        >
          <div style={{ flex: '1 1 170px', minWidth: 170 }}>
            <Card>
              <Statistic
                title="已绑定 bot"
                value={kpis.bound_total}
                prefix={<MessageOutlined />}
              />
            </Card>
          </div>
          <div style={{ flex: '1 1 170px', minWidth: 170 }}>
            <Card>
              <Statistic
                title="收件正常"
                value={kpis.active}
                prefix={<CheckCircleOutlined />}
                valueStyle={{ color: '#3f8600' }}
                suffix={
                  <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                    {boundTotal ? `${((kpis.active / boundTotal) * 100).toFixed(1)}%` : '--'}
                  </Typography.Text>
                }
              />
            </Card>
          </div>
          <div style={{ flex: '1 1 170px', minWidth: 170 }}>
            <Card>
              <Statistic
                title="待验证"
                value={kpis.pending_verify}
                prefix={<ClockCircleOutlined />}
                suffix={
                  <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                    {boundTotal
                      ? `${((kpis.pending_verify / boundTotal) * 100).toFixed(1)}%`
                      : '--'}
                  </Typography.Text>
                }
              />
            </Card>
          </div>
          <div style={{ flex: '1 1 170px', minWidth: 170 }}>
            <Card>
              <Statistic
                title="需重新授权"
                value={kpis.expired}
                prefix={<DisconnectOutlined />}
                valueStyle={{ color: kpis.expired ? '#cf1322' : undefined }}
              />
            </Card>
          </div>
          <div style={{ flex: '1 1 170px', minWidth: 170 }}>
            <Card>
              <Statistic
                title="限流中（-14）"
                value={kpis.rate_limited}
                prefix={<StopOutlined />}
                valueStyle={{ color: kpis.rate_limited ? '#cf1322' : undefined }}
                suffix={
                  <Typography.Text type="secondary" style={{ fontSize: 13 }}>
                    暂停 1 小时
                  </Typography.Text>
                }
              />
            </Card>
          </div>
        </div>
      )}

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} xl={14}>
          <Card
            title="长轮询健康度"
            extra={
              <Typography.Text type="secondary">
                近 12 小时 · 成功率 {formatRate(data?.overall_success_rate ?? null)}
              </Typography.Text>
            }
          >
            <PollHealthBars data={data} />
            {data && data.stats_available === false && (
              <Typography.Paragraph type="warning" style={{ margin: '8px 0 0' }}>
                轮询统计暂不可用（Redis 未运行），曲线显示为 0 不代表真的没有轮询。
                绑定列表与失败分布来自数据库，仍然可信。
              </Typography.Paragraph>
            )}
            <Typography.Paragraph type="secondary" style={{ margin: '12px 0 0' }}>
              柱高 = 轮询成功占比。低于 95% 会在告警页触发。
            </Typography.Paragraph>
          </Card>
        </Col>
        <Col xs={24} xl={10}>
          <Card title="失败原因分布" extra={<Typography.Text type="secondary">近 7 天</Typography.Text>}>
            <FailureDistribution data={data} />
          </Card>
        </Col>
      </Row>

      <Card
        title="Worker 与游标"
        extra={
          <Space size="middle">
            <Typography.Text type="secondary">
              每个 bot 一个游标，按 bot 加分布式锁
            </Typography.Text>
            {data?.generated_at && (
              <Tooltip title="数据生成时间">
                <Typography.Text type="secondary">
                  {new Date(data.generated_at).toLocaleTimeString()}
                </Typography.Text>
              </Tooltip>
            )}
          </Space>
        }
        style={{ marginTop: 16 }}
      >
        <Table
          rowKey="binding_id"
          size="middle"
          pagination={false}
          columns={workerColumns}
          dataSource={data?.workers ?? []}
          locale={{
            emptyText: (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="还没有微信绑定记录"
              />
            ),
          }}
        />
      </Card>
    </div>
  );
}

/** 健康度柱状图。没有数据的小时显示灰色短柱。 */
function PollHealthBars({ data }: { data: WechatMonitorData | null }) {
  const hours = data?.hourly_health ?? [];
  if (!hours.length) {
    return <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="暂无轮询数据" />;
  }

  return (
    <div
      style={{
        display: 'flex',
        alignItems: 'flex-end',
        gap: 6,
        height: 180,
        padding: '8px 4px 0',
        borderBottom: '1px solid #f0f0f0',
      }}
    >
      {hours.map((item) => {
        const rate = item.success_rate;
        const height = rate === null ? 6 : Math.max(6, Math.round(rate * 160));
        const color =
          rate === null
            ? '#d9d9d9'
            : rate >= 0.95
              ? '#52c41a'
              : rate >= 0.8
                ? '#faad14'
                : '#ff4d4f';
        return (
          <Tooltip
            key={item.hour}
            title={`${item.hour}：${formatRate(rate)}（成功 ${item.success} / 失败 ${item.failure}）`}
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
                  maxWidth: 34,
                  height,
                  borderRadius: '4px 4px 0 0',
                  background: color,
                  transition: 'height 0.3s ease',
                }}
              />
              <span style={{ fontSize: 10, color: '#999', whiteSpace: 'nowrap' }}>
                {item.hour.slice(6, 11)}
              </span>
            </div>
          </Tooltip>
        );
      })}
    </div>
  );
}

/** 失败原因分布。没有失败记录时显示一条绿色提示。 */
function FailureDistribution({ data }: { data: WechatMonitorData | null }) {
  const items = data?.failure_distribution ?? [];
  if (!items.length) {
    return (
      <Alert
        type="success"
        showIcon
        message="近 7 天没有失败记录"
        description="授权、限流、超时与去重冲突均为 0。"
      />
    );
  }

  const total = items.reduce((sum, item) => sum + item.count, 0);
  return (
    <div>
      {items.map((item) => (
        <div key={item.reason} style={{ marginBottom: 14 }}>
          <Row justify="space-between">
            <Typography.Text>
              <WarningOutlined style={{ marginRight: 8, color: '#faad14' }} />
              {item.label}
            </Typography.Text>
            <Typography.Text type="secondary">
              {item.count} · {(item.ratio * 100).toFixed(0)}%
            </Typography.Text>
          </Row>
          <div
            style={{
              height: 8,
              marginTop: 6,
              borderRadius: 4,
              background: '#f5f5f5',
              overflow: 'hidden',
            }}
          >
            <div
              style={{
                width: `${total ? (item.count / total) * 100 : 0}%`,
                height: '100%',
                borderRadius: 4,
                background:
                  item.reason === 'auth_invalid'
                    ? '#ff4d4f'
                    : item.reason === 'dedupe'
                      ? '#bfbfbf'
                      : '#faad14',
              }}
            />
          </div>
        </div>
      ))}
    </div>
  );
}
