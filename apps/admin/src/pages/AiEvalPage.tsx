// 评测集与回归。
// 对照《管理后台-交互原型》的“评测集与回归”：
// 样本概况、最近一次回归明细、样本清单与历史评测记录。
//
// 评测只回答“这套 Prompt + 模型在固定样本上表现如何”，
// 不会修改任何用户消息，也不会写 ai_runs。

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
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  ExperimentOutlined,
  ReloadOutlined,
  SyncOutlined,
} from '@ant-design/icons';
import {
  fetchEvals,
  fetchSamples,
  runEvaluation,
  type EvalItem,
  type EvalRun,
  type PromptSample,
} from '../api/ai';
import { useAuth } from '../auth/AuthContext';

function formatTime(value: string | null): string {
  if (!value) return '—';
  return new Date(value).toLocaleString('zh-CN', { hour12: false });
}

export function AiEvalPage() {
  const { admin } = useAuth();
  const canEval =
    admin !== null && ['algorithm', 'admin'].includes(admin.role);

  const [samples, setSamples] = useState<PromptSample[]>([]);
  const [evals, setEvals] = useState<EvalRun[]>([]);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [sampleResult, evalResult] = await Promise.all([
        fetchSamples(),
        fetchEvals(),
      ]);
      setSamples(sampleResult.items);
      setEvals(evalResult.items);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : '加载失败');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const latest = evals[0] ?? null;
  const detailItems = latest?.result_detail?.items ?? [];
  const answeredCount = samples.filter((item) => item.expect_is_set).length;

  const handleRun = async () => {
    setRunning(true);
    try {
      const result = await runEvaluation();
      message.success(
        `回归完成：准确率 ${result.accuracy?.toFixed(1) ?? '--'}%，Schema 合法率 ${
          result.schema_rate?.toFixed(1) ?? '--'
        }%`,
      );
      setEvals((current) => [result, ...current]);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '回归失败');
    } finally {
      setRunning(false);
    }
  };

  const sampleColumns: ColumnsType<PromptSample> = useMemo(
    () => [
      {
        title: '样本',
        dataIndex: 'name',
        render: (value: string) => <Typography.Text strong>{value}</Typography.Text>,
      },
      {
        title: '消息正文',
        dataIndex: 'values',
        ellipsis: true,
        render: (value: Record<string, unknown>) =>
          String(value.message_text ?? '—'),
      },
      {
        title: '期望分类',
        dataIndex: 'expect_topic_name',
        render: (value: string | null, row: PromptSample) =>
          row.expect_is_set ? (
            <Tag color="blue">{value ?? '不归类'}</Tag>
          ) : (
            <Tag>未标注</Tag>
          ),
      },
      {
        title: '来源',
        dataIndex: 'source',
        render: (value: string) => (value === 'system' ? '系统默认' : '人工添加'),
      },
      {
        title: '创建时间',
        dataIndex: 'created_at',
        render: (value: string | null) => (
          <Typography.Text type="secondary">{formatTime(value)}</Typography.Text>
        ),
      },
    ],
    [],
  );

  const detailColumns: ColumnsType<EvalItem> = [
    {
      title: '样本',
      dataIndex: 'sample',
    },
    {
      title: '期望',
      dataIndex: 'expected',
      render: (value: string | null) => value ?? '不归类',
    },
    {
      title: '预测',
      dataIndex: 'predicted',
    },
    {
      title: '置信度',
      dataIndex: 'confidence',
      align: 'right',
      render: (value: number) => `${(value * 100).toFixed(1)}%`,
    },
    {
      title: '结果',
      dataIndex: 'correct',
      render: (value: boolean) =>
        value ? <Tag color="green">正确</Tag> : <Tag color="red">错误</Tag>,
    },
    {
      title: 'Schema',
      dataIndex: 'schema_ok',
      render: (value: boolean) =>
        value ? <Tag color="green">合法</Tag> : <Tag color="red">不合法</Tag>,
    },
  ];

  const historyColumns: ColumnsType<EvalRun> = [
    {
      title: '评测对象',
      dataIndex: 'target_a',
      render: (value: string) => <Typography.Text code>{value}</Typography.Text>,
    },
    {
      title: '样本',
      dataIndex: 'answered_count',
      align: 'right',
    },
    {
      title: '准确率',
      dataIndex: 'accuracy',
      align: 'right',
      render: (value: number | null) =>
        value === null ? '--' : `${value.toFixed(1)}%`,
    },
    {
      title: 'Schema 合法率',
      dataIndex: 'schema_rate',
      align: 'right',
      render: (value: number | null) =>
        value === null ? '--' : `${value.toFixed(1)}%`,
    },
    {
      title: '操作人',
      dataIndex: 'operator',
      render: (value: string | null) => value ?? '—',
    },
    {
      title: '运行时间',
      dataIndex: 'created_at',
      render: (value: string | null) => (
        <Typography.Text type="secondary">{formatTime(value)}</Typography.Text>
      ),
    },
  ];

  if (loading) {
    return (
      <div style={{ padding: 80, textAlign: 'center' }}>
        <Spin size="large" />
        <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
          正在加载评测集…
        </Typography.Paragraph>
      </div>
    );
  }

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 4 }}>
        <Col>
          <Typography.Title level={3} style={{ marginBottom: 4 }}>
            评测集与回归
          </Typography.Title>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
            微信来源为主评测集；本机来源只有标记，只能做分布评估。
          </Typography.Paragraph>
        </Col>
        <Col>
          <Space wrap>
            <Tooltip title="从误判回流导入样本将在 M6 接入">
              <Button icon={<SyncOutlined />} disabled>
                从误判导入
              </Button>
            </Tooltip>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Tooltip title={canEval ? '' : '只有算法或管理员可以运行回归'}>
              <Button
                type="primary"
                icon={<ExperimentOutlined />}
                loading={running}
                disabled={!canEval}
                onClick={() => void handleRun()}
              >
                运行回归
              </Button>
            </Tooltip>
          </Space>
        </Col>
      </Row>

      {error && (
        <Alert
          type="error"
          showIcon
          message="评测数据加载失败"
          description={error}
          style={{ marginTop: 16 }}
        />
      )}

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={12} xl={6}>
          <Card>
            <Statistic title="样本总数" value={samples.length} />
          </Card>
        </Col>
        <Col xs={12} xl={6}>
          <Card>
            <Statistic title="已标注" value={answeredCount} />
          </Card>
        </Col>
        <Col xs={12} xl={6}>
          <Card>
            <Statistic
              title="上次回归准确率"
              value={latest?.accuracy ?? '--'}
              suffix={latest?.accuracy == null ? '' : '%'}
            />
            <Typography.Text type="secondary">
              {latest ? `${latest.target_a} · ${formatTime(latest.created_at)}` : '尚未运行'}
            </Typography.Text>
          </Card>
        </Col>
        <Col xs={12} xl={6}>
          <Card>
            <Statistic
              title="Schema 合法率"
              value={latest?.schema_rate ?? '--'}
              suffix={latest?.schema_rate == null ? '' : '%'}
            />
            <Typography.Text type="secondary">通过线 ≥ 99.5%</Typography.Text>
          </Card>
        </Col>
      </Row>

      <Card
        title="回归结果"
        extra={
          <Typography.Text type="secondary">
            {latest
              ? `最近一次：${latest.target_a} · ${formatTime(latest.created_at)}`
              : '还没有运行过回归'}
          </Typography.Text>
        }
        style={{ marginTop: 16 }}
      >
        <Table
          rowKey="sample"
          size="middle"
          pagination={false}
          columns={detailColumns}
          dataSource={detailItems}
          locale={{
            emptyText: (
              <Empty
                image={Empty.PRESENTED_IMAGE_SIMPLE}
                description="运行一次回归后，这里会显示逐条明细"
              />
            ),
          }}
        />
      </Card>

      <Card
        title="样本清单"
        extra={<Typography.Text type="secondary">首次访问自动写入 10 条系统样本</Typography.Text>}
        style={{ marginTop: 16 }}
      >
        <Table
          rowKey="sample_id"
          size="middle"
          pagination={false}
          columns={sampleColumns}
          dataSource={samples}
          locale={{
            emptyText: (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有评测样本" />
            ),
          }}
        />
      </Card>

      <Card
        title="历史评测"
        extra={<Typography.Text type="secondary">最近 10 次</Typography.Text>}
        style={{ marginTop: 16 }}
      >
        <Table
          rowKey="eval_id"
          size="middle"
          pagination={false}
          columns={historyColumns}
          dataSource={evals}
          locale={{
            emptyText: (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有评测记录" />
            ),
          }}
        />
      </Card>
    </div>
  );
}
