// 模型管理与能力路由。
// 对照《管理后台-交互原型》的“模型管理”：
// 能力路由、模型清单、保护策略、路由变更评测与成本。
//
// 当前后端只接入“本地规则模型”，所以其他供应商可以注册，但测试会提示适配器未接入；
// 这是有意为之：不假装调用一个不存在的接口。

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Col,
  Empty,
  Form,
  Input,
  InputNumber,
  Modal,
  Row,
  Select,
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
  ApiOutlined,
  ExperimentOutlined,
  PlusOutlined,
  ReloadOutlined,
  SaveOutlined,
  SwapOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import {
  createModel,
  fetchEvals,
  fetchModels,
  runEvaluation,
  testModel,
  updateRouting,
  type EvalRun,
  type ModelConfig,
  type ModelCreatePayload,
} from '../api/ai';
import { useAuth } from '../auth/AuthContext';

const STATUS_TEXT: Record<string, string> = {
  enabled: '已启用',
  disabled: '未启用',
  schema_failed: 'Schema 失败',
  circuit_open: '熔断中',
};

const STATUS_COLOR: Record<string, string> = {
  enabled: 'green',
  disabled: 'default',
  schema_failed: 'red',
  circuit_open: 'volcano',
};

function formatTime(value: string | null): string {
  if (!value) return '—';
  return new Date(value).toLocaleString('zh-CN', { hour12: false });
}

export function AiModelPage() {
  const { admin } = useAuth();
  const canWrite =
    admin !== null && ['product', 'algorithm', 'admin'].includes(admin.role);
  const canEval =
    admin !== null && ['algorithm', 'admin'].includes(admin.role);

  const [data, setData] = useState<Awaited<ReturnType<typeof fetchModels>> | null>(
    null,
  );
  const [latestEval, setLatestEval] = useState<EvalRun | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [primaryId, setPrimaryId] = useState<string | undefined>(undefined);
  const [fallbackId, setFallbackId] = useState<string | undefined>(undefined);

  const [addOpen, setAddOpen] = useState(false);
  const [addForm] = Form.useForm<ModelCreatePayload>();

  const [switchOpen, setSwitchOpen] = useState(false);
  const [switchModelId, setSwitchModelId] = useState<string | undefined>(undefined);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [models, evals] = await Promise.all([
        fetchModels(),
        fetchEvals().catch(() => ({ items: [] as EvalRun[] })),
      ]);
      setData(models);
      setLatestEval(evals.items[0] ?? null);
      setPrimaryId(models.routing?.primary_model_id ?? undefined);
      setFallbackId(models.routing?.fallback_model_id ?? undefined);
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

  const models = data?.items ?? [];
  const routing = data?.routing ?? null;
  const primaryModel = models.find((item) => item.model_id === primaryId) ?? null;
  const enabledModels = models.filter((item) => item.status === 'enabled');
  const healthy =
    primaryModel !== null &&
    primaryModel.status === 'enabled' &&
    primaryModel.schema_verified;

  const modelOptions = useMemo(
    () =>
      models.map((item) => ({
        value: item.model_id,
        label: `${item.display_name}（${STATUS_TEXT[item.status] ?? item.status}）`,
        disabled: item.status !== 'enabled',
      })),
    [models],
  );

  const handleAdd = async () => {
    const values = await addForm.validateFields();
    setSaving(true);
    try {
      const row = await createModel({
        ...values,
        api_key: values.api_key ?? '',
      });
      message.success(`已注册模型 ${row.display_name}，请先测试再路由`);
      setAddOpen(false);
      addForm.resetFields();
      await load();
    } catch (err) {
      message.error(err instanceof Error ? err.message : '注册失败');
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (row: ModelConfig) => {
    setSaving(true);
    try {
      const result = await testModel(row.model_id);
      if (result.schema_ok) {
        message.success(
          `${row.display_name} 测试通过：${result.topic_name}，置信度 ${(
            result.confidence * 100
          ).toFixed(1)}%，耗时 ${result.latency_ms}ms`,
        );
      } else {
        message.error(`${row.display_name} 输出不符合 Schema`);
      }
      await load();
    } catch (err) {
      message.error(err instanceof Error ? err.message : '测试失败');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveRouting = async () => {
    if (!primaryId) {
      message.warning('请先选择主模型');
      return;
    }
    setSaving(true);
    try {
      await updateRouting(primaryId, fallbackId ?? null);
      message.success('路由已保存');
      await load();
    } catch (err) {
      message.error(err instanceof Error ? err.message : '保存路由失败');
    } finally {
      setSaving(false);
    }
  };

  const handleEmergencySwitch = async () => {
    if (!switchModelId) {
      message.warning('请选择要切换到的模型');
      return;
    }
    setSaving(true);
    try {
      await updateRouting(switchModelId, null);
      message.success('已紧急切换主模型');
      setSwitchOpen(false);
      setSwitchModelId(undefined);
      await load();
    } catch (err) {
      message.error(err instanceof Error ? err.message : '切换失败');
    } finally {
      setSaving(false);
    }
  };

  const handleRunEval = async () => {
    setSaving(true);
    try {
      const result = await runEvaluation();
      message.success(
        `评测完成：准确率 ${result.accuracy?.toFixed(1) ?? '--'}%，Schema 合法率 ${
          result.schema_rate?.toFixed(1) ?? '--'
        }%`,
      );
      setLatestEval(result);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '评测失败');
    } finally {
      setSaving(false);
    }
  };

  const modelColumns: ColumnsType<ModelConfig> = [
    {
      title: '模型',
      dataIndex: 'display_name',
      render: (value: string, row) => (
        <Space direction="vertical" size={0}>
          <Typography.Text strong>{value}</Typography.Text>
          <Typography.Text type="secondary" style={{ fontSize: 12 }}>
            {row.provider} · {row.model_id}
          </Typography.Text>
        </Space>
      ),
    },
    {
      title: '上下文',
      dataIndex: 'context_window',
      align: 'right',
      render: (value: number) => value.toLocaleString(),
    },
    {
      title: '输入价',
      dataIndex: 'price_in',
      align: 'right',
      render: (value: number) => `¥${value.toFixed(4)}`,
    },
    {
      title: '输出价',
      dataIndex: 'price_out',
      align: 'right',
      render: (value: number) => `¥${value.toFixed(4)}`,
    },
    {
      title: 'Schema',
      dataIndex: 'schema_verified',
      align: 'center',
      render: (value: boolean) =>
        value ? <Tag color="green">已验证</Tag> : <Tag>未验证</Tag>,
    },
    {
      title: '状态',
      dataIndex: 'status',
      render: (value: string) => (
        <Tag color={STATUS_COLOR[value] ?? 'default'}>
          {STATUS_TEXT[value] ?? value}
        </Tag>
      ),
    },
    {
      title: '密钥',
      dataIndex: 'api_key_masked',
      render: (value: string) => <Typography.Text code>{value}</Typography.Text>,
    },
    {
      title: '操作',
      key: 'actions',
      render: (_, row) => (
        <Tooltip title={canEval ? '' : '只有算法或管理员可以测试模型'}>
          <Button
            size="small"
            icon={<ApiOutlined />}
            loading={saving}
            disabled={!canEval}
            onClick={() => void handleTest(row)}
          >
            测试
          </Button>
        </Tooltip>
      ),
    },
  ];

  if (loading && !data) {
    return (
      <div style={{ padding: 80, textAlign: 'center' }}>
        <Spin size="large" />
        <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
          正在加载模型与路由…
        </Typography.Paragraph>
      </div>
    );
  }

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 4 }}>
        <Col>
          <Typography.Title level={3} style={{ marginBottom: 4 }}>
            模型管理
          </Typography.Title>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
            按能力路由模型；改路由与改 Prompt 一样必须过评测门禁。
          </Typography.Paragraph>
        </Col>
        <Col>
          <Space wrap>
            <Button
              icon={<PlusOutlined />}
              onClick={() => {
                addForm.setFieldsValue({
                  provider: 'local',
                  base_url: 'local://rule-based',
                  api_key: '',
                  context_window: 8000,
                  price_in: 0,
                  price_out: 0,
                  max_concurrency: 20,
                });
                setAddOpen(true);
              }}
              disabled={!canWrite}
            >
              新增模型
            </Button>
            <Button
              icon={<SwapOutlined />}
              onClick={() => setSwitchOpen(true)}
              disabled={!canWrite || !enabledModels.length}
            >
              紧急切换
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Tooltip title={canWrite ? '' : '当前角色只能查看'}>
              <Button
                type="primary"
                icon={<SaveOutlined />}
                loading={saving}
                disabled={!canWrite}
                onClick={() => void handleSaveRouting()}
              >
                保存路由
              </Button>
            </Tooltip>
          </Space>
        </Col>
      </Row>

      {error && (
        <Alert
          type="error"
          showIcon
          message="模型数据加载失败"
          description={error}
          style={{ marginTop: 16 }}
        />
      )}

      <Alert
        type={healthy ? 'success' : 'warning'}
        showIcon
        style={{ marginTop: 16 }}
        message={
          healthy
            ? '归类能力健康 · 主模型已启用且 Schema 已验证'
            : '归类能力尚未就绪 · 请先测试一个模型并保存路由'
        }
        description={
          routing
            ? `当前主模型：${primaryModel?.display_name ?? routing.primary_model_id} · 备用模型：${
                models.find((item) => item.model_id === routing.fallback_model_id)
                  ?.display_name ?? '不启用'
              }`
            : '还没有配置能力路由'
        }
      />

      <Card
        title="能力路由"
        extra={<Typography.Text type="secondary">每个能力 = 主模型 + 降级模型</Typography.Text>}
        style={{ marginTop: 16 }}
      >
        <Table
          rowKey="ability"
          size="middle"
          pagination={false}
          dataSource={[
            {
              ability: 'sort.classify',
              description: '微信消息归类',
              primary: primaryId,
              fallback: fallbackId,
            },
          ]}
          columns={[
            {
              title: '能力',
              dataIndex: 'ability',
              render: (value: string) => <Typography.Text code>{value}</Typography.Text>,
            },
            {
              title: '说明',
              dataIndex: 'description',
            },
            {
              title: '主模型',
              dataIndex: 'primary',
              render: (value: string | undefined) => (
                <Select
                  style={{ minWidth: 220 }}
                  value={value}
                  placeholder="选择已启用的模型"
                  options={modelOptions}
                  onChange={setPrimaryId}
                  disabled={!canWrite}
                />
              ),
            },
            {
              title: '降级模型',
              dataIndex: 'fallback',
              render: (value: string | undefined) => (
                <Select
                  style={{ minWidth: 200 }}
                  value={value ?? ''}
                  options={[{ value: '', label: '不启用' }, ...modelOptions]}
                  onChange={(next) => setFallbackId(next || undefined)}
                  disabled={!canWrite}
                />
              ),
            },
            {
              title: 'P95 延迟',
              align: 'right',
              render: () => <Typography.Text type="secondary">待接入</Typography.Text>,
            },
            {
              title: '今日调用',
              align: 'right',
              render: () => <Typography.Text type="secondary">待接入</Typography.Text>,
            },
            {
              title: '状态',
              render: () =>
                healthy ? <Tag color="green">正常</Tag> : <Tag color="gold">未就绪</Tag>,
            },
          ]}
        />
        <Typography.Paragraph type="secondary" style={{ margin: '12px 0 0' }}>
          新模型注册后默认“未启用”，必须点测试并通过 Schema 校验，才能被选为主模型。
          其他能力（新建分类命名、理由生成）将在 M6 接入。
        </Typography.Paragraph>
      </Card>

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} xl={16}>
          <Card
            title="模型清单"
            extra={<Typography.Text type="secondary">额度与单价</Typography.Text>}
          >
            <Table
              rowKey="model_id"
              size="middle"
              pagination={false}
              columns={modelColumns}
              dataSource={models}
              locale={{
                emptyText: (
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有注册模型" />
                ),
              }}
            />
          </Card>
        </Col>

        <Col xs={24} xl={8}>
          <Card title="保护策略">
            <div style={{ display: 'grid', gap: 14 }}>
              <Row justify="space-between">
                <Typography.Text type="secondary">熔断阈值</Typography.Text>
                <Typography.Text>连续失败 20 次</Typography.Text>
              </Row>
              <Row justify="space-between">
                <Typography.Text type="secondary">熔断时长</Typography.Text>
                <Typography.Text>10 分钟</Typography.Text>
              </Row>
              <Row justify="space-between">
                <Typography.Text type="secondary">单次超时</Typography.Text>
                <Typography.Text>15 秒</Typography.Text>
              </Row>
              <Row justify="space-between">
                <Typography.Text type="secondary">classify 日 token 上限</Typography.Text>
                <Typography.Text>50,000,000</Typography.Text>
              </Row>
              <Row justify="space-between">
                <Typography.Text type="secondary">超限行为</Typography.Text>
                <Typography.Text>排队，不直接失败</Typography.Text>
              </Row>
              <Row justify="space-between">
                <Typography.Text type="secondary">降级打点</Typography.Text>
                <Typography.Text>开启</Typography.Text>
              </Row>
            </div>
            <Typography.Paragraph type="secondary" style={{ margin: '14px 0 0' }}>
              这些值由服务端配置控制，当前版本只读展示。熔断由归类 Worker 自动执行：
              连续 20 次失败后暂停 10 分钟，避免持续打一个不可用的模型。
            </Typography.Paragraph>
          </Card>
        </Col>
      </Row>

      <Card
        title="路由变更评测"
        extra={<Typography.Text type="secondary">改主模型/降级模型必须跑评测</Typography.Text>}
        style={{ marginTop: 16 }}
      >
        <Row gutter={[16, 16]}>
          <Col xs={12} md={6}>
            <Card size="small">
              <Statistic
                title="准确率"
                value={latestEval?.accuracy ?? '--'}
                suffix={latestEval?.accuracy === null ? '' : '%'}
              />
              <Typography.Text type="secondary">通过线 ≥ 90%</Typography.Text>
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card size="small">
              <Statistic
                title="Schema 合法率"
                value={latestEval?.schema_rate ?? '--'}
                suffix={latestEval?.schema_rate === null ? '' : '%'}
              />
              <Typography.Text type="secondary">通过线 ≥ 99.5%</Typography.Text>
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card size="small">
              <Statistic title="置信度分布偏移" value="--" />
              <Typography.Text type="secondary">通过线 ≤ 0.15</Typography.Text>
            </Card>
          </Col>
          <Col xs={12} md={6}>
            <Card size="small">
              <Statistic title="延迟 P95" value="--" />
              <Typography.Text type="secondary">通过线 ≤ 3000ms</Typography.Text>
            </Card>
          </Col>
        </Row>

        <Space style={{ marginTop: 16 }} wrap>
          <Tooltip title={canEval ? '' : '只有算法或管理员可以跑评测'}>
            <Button
              icon={<ExperimentOutlined />}
              loading={saving}
              disabled={!canEval}
              onClick={() => void handleRunEval()}
            >
              跑评测
            </Button>
          </Tooltip>
          <Typography.Text type="secondary">
            {latestEval
              ? `最近一次：${latestEval.target_a} · ${formatTime(latestEval.created_at)}`
              : '尚未评测 —— 改路由后必须先跑评测才能应用'}
          </Typography.Text>
        </Space>
      </Card>

      <Card
        title="成本（按能力 × 模型）"
        extra={<Typography.Text type="secondary">近 7 天</Typography.Text>}
        style={{ marginTop: 16 }}
      >
        <Empty
          image={Empty.PRESENTED_IMAGE_SIMPLE}
          description="成本聚合将在 M6 接入；当前本地规则模型不产生接口费用"
        />
      </Card>

      <Modal
        title="新增模型"
        open={addOpen}
        onCancel={() => setAddOpen(false)}
        onOk={() => void handleAdd()}
        confirmLoading={saving}
        okText="注册"
        width={640}
        destroyOnHidden
      >
        <Alert
          type="info"
          showIcon
          message="当前只接入了本地规则模型"
          description="选择 local 可立即测试；其他供应商需要先在服务端实现对应适配器，否则测试会返回“适配器未接入”。"
          style={{ marginBottom: 16 }}
        />
        <Form form={addForm} layout="vertical">
          <Form.Item
            name="display_name"
            label="模型名称"
            rules={[{ required: true, message: '请填写模型名称' }]}
          >
            <Input placeholder="例如：本地规则模型 v1" maxLength={40} />
          </Form.Item>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="provider" label="供应商" rules={[{ required: true }]}>
                <Select
                  options={[
                    { value: 'local', label: 'local（本地规则）' },
                    { value: 'openai', label: 'openai（待接入）' },
                    { value: 'deepseek', label: 'deepseek（待接入）' },
                  ]}
                />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="base_url" label="接口地址">
                <Input placeholder="local://rule-based" />
              </Form.Item>
            </Col>
          </Row>
          <Form.Item
            name="api_key"
            label="接口密钥"
            extra="密钥会加密保存，页面只显示脱敏后的值；local 模型可以留空。"
          >
            <Input.Password placeholder="sk-..." />
          </Form.Item>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="context_window" label="上下文窗口">
                <InputNumber min={1000} max={2000000} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="max_concurrency" label="最大并发">
                <InputNumber min={1} max={1000} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>
          <Row gutter={12}>
            <Col span={12}>
              <Form.Item name="price_in" label="输入价（元 / 千 token）">
                <InputNumber min={0} step={0.0001} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
            <Col span={12}>
              <Form.Item name="price_out" label="输出价（元 / 千 token）">
                <InputNumber min={0} step={0.0001} style={{ width: '100%' }} />
              </Form.Item>
            </Col>
          </Row>
        </Form>
      </Modal>

      <Modal
        title={
          <Space>
            <ThunderboltOutlined style={{ color: '#cf1322' }} />
            紧急切换主模型
          </Space>
        }
        open={switchOpen}
        onCancel={() => setSwitchOpen(false)}
        onOk={() => void handleEmergencySwitch()}
        confirmLoading={saving}
        okText="确认切换"
        okButtonProps={{ danger: true }}
      >
        <Alert
          type="error"
          showIcon
          message="紧急切换会立即影响所有新请求"
          description="请确认目标模型已经测试通过。切换会把降级模型清空，避免旧主模型仍在备用位继续被调用。"
          style={{ marginBottom: 16 }}
        />
        <Select
          style={{ width: '100%' }}
          placeholder="选择已启用的模型"
          value={switchModelId}
          options={enabledModels.map((item) => ({
            value: item.model_id,
            label: item.display_name,
          }))}
          onChange={setSwitchModelId}
        />
      </Modal>
    </div>
  );
}
