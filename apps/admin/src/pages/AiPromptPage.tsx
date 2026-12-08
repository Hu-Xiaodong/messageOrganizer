// Prompt 管理。
// 对照《管理后台-交互原型》的“Prompt 管理”：
// 版本列表、变量管理、运行时赋值与最终 Prompt 预览。
//
// 核心规则：
// - 版本只增不改，新建草稿永远生成新版本号；
// - 发布到生产必须有评测分数，否则要用至少 20 字理由走紧急发布；
// - 回滚只把 production 标签挪回旧版本，历史内容不变。

import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Alert,
  Button,
  Card,
  Col,
  Collapse,
  Dropdown,
  Empty,
  Form,
  Input,
  Modal,
  Row,
  Select,
  Space,
  Spin,
  Table,
  Tag,
  Tooltip,
  Typography,
  message,
} from 'antd';
import type { ColumnsType } from 'antd/es/table';
import {
  ControlOutlined,
  PlusOutlined,
  ReloadOutlined,
  RollbackOutlined,
  SendOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons';
import {
  createPrompt,
  fetchPrompts,
  fetchSamples,
  publishPrompt,
  renderPrompt,
  rollbackPrompt,
  type PromptConfig,
  type PromptSample,
} from '../api/ai';
import { useAuth } from '../auth/AuthContext';

const LABEL_TEXT: Record<string, string> = {
  production: '生产',
  staging: '预发',
  draft: '草稿',
  archived: '归档',
};

const LABEL_COLOR: Record<string, string> = {
  production: 'green',
  staging: 'blue',
  draft: 'gold',
  archived: 'default',
};

/** 把 Prompt 正文里的 {{变量}} 标色：已声明为蓝色，未声明为红色。 */
function renderHighlighted(body: string, declared: string[]) {
  const parts = body.split(/(\{\{[a-zA-Z0-9_]+\}\})/g);
  return parts.map((part, index) => {
    const matched = part.match(/^\{\{([a-zA-Z0-9_]+)\}\}$/);
    if (!matched) return <span key={index}>{part}</span>;
    const known = declared.includes(matched[1]);
    return (
      <span
        key={index}
        style={{
          background: known ? '#e6f4ff' : '#fff1f0',
          color: known ? '#0958d9' : '#cf1322',
          padding: '0 2px',
          borderRadius: 2,
        }}
      >
        {part}
      </span>
    );
  });
}

export function AiPromptPage() {
  const { admin } = useAuth();
  const canWrite =
    admin !== null && ['product', 'algorithm', 'admin'].includes(admin.role);

  const [data, setData] = useState<Awaited<ReturnType<typeof fetchPrompts>> | null>(
    null,
  );
  const [samples, setSamples] = useState<PromptSample[]>([]);
  const [selectedVersion, setSelectedVersion] = useState<string | null>(null);
  const [messageText, setMessageText] = useState('明天上午十点开项目周会，记得同步排期');
  const [sampleId, setSampleId] = useState<string | undefined>(undefined);
  const [rendered, setRendered] = useState('');
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [createOpen, setCreateOpen] = useState(false);
  const [createForm] = Form.useForm<{ body: string; commit_msg: string }>();
  const [publishTarget, setPublishTarget] = useState<{
    version: string;
    target: 'staging' | 'production';
    needsForce: boolean;
  } | null>(null);
  const [forceReason, setForceReason] = useState('');

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [prompts, sampleResult] = await Promise.all([
        fetchPrompts(),
        fetchSamples().catch(() => ({ items: [] as PromptSample[] })),
      ]);
      setData(prompts);
      setSamples(sampleResult.items);
      setSelectedVersion((current) => {
        if (current && prompts.items.some((item) => item.prompt_version === current)) {
          return current;
        }
        return prompts.production?.prompt_version ?? prompts.items[0]?.prompt_version ?? null;
      });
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

  const selected = useMemo(
    () =>
      data?.items.find((item) => item.prompt_version === selectedVersion) ?? null,
    [data, selectedVersion],
  );

  const production = data?.production ?? null;
  const pendingDraft = data?.items.find(
    (item) => item.label === 'draft' && item.eval_score === null,
  );

  const handleCreate = async () => {
    const values = await createForm.validateFields();
    setSaving(true);
    try {
      const row = await createPrompt(values);
      message.success(`已创建草稿 ${row.prompt_version}`);
      setCreateOpen(false);
      createForm.resetFields();
      await load();
      setSelectedVersion(row.prompt_version);
    } catch (err) {
      message.error(err instanceof Error ? err.message : '创建失败');
    } finally {
      setSaving(false);
    }
  };

  const openPublish = (row: PromptConfig, target: 'staging' | 'production') => {
    if (target === 'production' && row.eval_score === null) {
      setPublishTarget({ version: row.prompt_version, target, needsForce: true });
      setForceReason('');
      return;
    }
    setPublishTarget({ version: row.prompt_version, target, needsForce: false });
  };

  const handlePublish = async () => {
    if (!publishTarget) return;
    if (publishTarget.needsForce && forceReason.trim().length < 20) {
      message.warning('紧急发布理由至少 20 个字');
      return;
    }
    setSaving(true);
    try {
      await publishPrompt(
        publishTarget.version,
        publishTarget.target,
        publishTarget.needsForce ? forceReason.trim() : undefined,
      );
      message.success(
        publishTarget.target === 'production'
          ? `已将 ${publishTarget.version} 发布到生产`
          : `已将 ${publishTarget.version} 发布到预发`,
      );
      setPublishTarget(null);
      await load();
    } catch (err) {
      message.error(err instanceof Error ? err.message : '发布失败');
    } finally {
      setSaving(false);
    }
  };

  const handleRollback = () => {
    Modal.confirm({
      title: '确认回滚 Prompt？',
      content:
        '回滚只会把 production 标签挪回上一个归档版本，不会修改任何 Prompt 内容。正在进行的请求可能仍使用旧版本，这是正常现象。',
      okText: '确认回滚',
      okButtonProps: { danger: true },
      onOk: async () => {
        try {
          const row = await rollbackPrompt();
          message.success(`已回滚到 ${row.prompt_version}`);
          await load();
          setSelectedVersion(row.prompt_version);
        } catch (err) {
          message.error(err instanceof Error ? err.message : '回滚失败');
        }
      },
    });
  };

  const handleRender = async () => {
    if (!selectedVersion) return;
    setSaving(true);
    try {
      const result = await renderPrompt(selectedVersion, messageText);
      setRendered(result.text);
      if (result.missing.length) {
        message.warning(`缺少变量：${result.missing.join('、')}`);
      }
    } catch (err) {
      message.error(err instanceof Error ? err.message : '渲染失败');
    } finally {
      setSaving(false);
    }
  };

  const openCreate = () => {
    createForm.setFieldsValue({
      body: production?.body ?? '',
      commit_msg: '',
    });
    setCreateOpen(true);
  };

  const columns: ColumnsType<PromptConfig> = [
    {
      title: '版本',
      dataIndex: 'prompt_version',
      render: (value: string) => (
        <Button type="link" size="small" onClick={() => setSelectedVersion(value)}>
          {value}
        </Button>
      ),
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
      title: '说明',
      dataIndex: 'commit_msg',
      ellipsis: true,
    },
    {
      title: '准确率',
      dataIndex: 'eval_score',
      align: 'right',
      render: (value: number | null) =>
        value === null ? (
          <Typography.Text type="secondary">未评测</Typography.Text>
        ) : (
          `${value.toFixed(1)}%`
        ),
    },
    {
      title: '操作',
      key: 'actions',
      width: 86,
      render: (_, row) => (
        <Dropdown
          trigger={['click']}
          menu={{
            items: [
              { key: 'preview', label: '预览' },
              {
                key: 'staging',
                label: '发布到预发',
                disabled:
                  !canWrite || row.label === 'production' || row.label === 'archived',
              },
              {
                key: 'production',
                label: '发布到生产',
                disabled:
                  !canWrite || row.label === 'production' || row.label === 'archived',
              },
            ],
            onClick: ({ key }) => {
              if (key === 'preview') {
                setSelectedVersion(row.prompt_version);
                return;
              }
              openPublish(row, key as 'staging' | 'production');
            },
          }}
        >
          <Button size="small">操作</Button>
        </Dropdown>
      ),
    },
  ];

  if (loading && !data) {
    return (
      <div style={{ padding: 80, textAlign: 'center' }}>
        <Spin size="large" />
        <Typography.Paragraph type="secondary" style={{ marginTop: 12 }}>
          正在加载 Prompt 版本…
        </Typography.Paragraph>
      </div>
    );
  }

  const declared = selected?.variables.map((item) => item.name) ?? [];

  return (
    <div>
      <Row justify="space-between" align="middle" style={{ marginBottom: 4 }}>
        <Col>
          <Typography.Title level={3} style={{ marginBottom: 4 }}>
            Prompt 管理
          </Typography.Title>
          <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
            版本只增不改；回滚 = 把 production 标签挪回旧版本，历史 trace 不受影响。
          </Typography.Paragraph>
        </Col>
        <Col>
          <Space wrap>
            <Button
              icon={<ControlOutlined />}
              onClick={() => {
                if (production) setSelectedVersion(production.prompt_version);
              }}
              disabled={!production}
            >
              在线测试
            </Button>
            <Button
              icon={<RollbackOutlined />}
              danger
              onClick={handleRollback}
              disabled={!canWrite}
            >
              紧急回滚到上一版
            </Button>
            <Button icon={<ReloadOutlined />} onClick={() => void load()} loading={loading}>
              刷新
            </Button>
            <Tooltip title={canWrite ? '' : '当前角色只能查看'}>
              <Button
                type="primary"
                icon={<PlusOutlined />}
                onClick={openCreate}
                disabled={!canWrite}
              >
                新建草稿
              </Button>
            </Tooltip>
          </Space>
        </Col>
      </Row>

      {error && (
        <Alert
          type="error"
          showIcon
          message="Prompt 加载失败"
          description={error}
          style={{ marginTop: 16 }}
        />
      )}

      <Alert
        type={pendingDraft ? 'warning' : 'info'}
        showIcon
        style={{ marginTop: 16 }}
        message={
          pendingDraft
            ? `发布门禁：${pendingDraft.prompt_version} 草稿还没有评测分数，发布到生产会被拦截`
            : '发布门禁：新版本必须先跑评测；紧急发布需填写至少 20 字理由'
        }
        description={
          production
            ? `当前生产：${production.prompt_version} · 评测准确率 ${
                production.eval_score === null ? '未评测' : `${production.eval_score.toFixed(1)}%`
              }`
            : '当前没有生产 Prompt'
        }
        action={
          pendingDraft && canWrite ? (
            <Button
              size="small"
              danger
              icon={<ThunderboltOutlined />}
              onClick={() => openPublish(pendingDraft, 'production')}
            >
              申请强制发布
            </Button>
          ) : undefined
        }
      />

      <Row gutter={[16, 16]} style={{ marginTop: 16 }}>
        <Col xs={24} xl={14}>
          <Card title="版本列表" extra={<Typography.Text type="secondary">production 标签唯一</Typography.Text>}>
            <Table
              rowKey="prompt_version"
              size="middle"
              pagination={false}
              columns={columns}
              dataSource={data?.items ?? []}
              scroll={{ x: 620 }}
              rowClassName={(row) =>
                row.prompt_version === selectedVersion ? 'ant-table-row-selected' : ''
              }
              locale={{
                emptyText: (
                  <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="还没有 Prompt 版本" />
                ),
              }}
            />
          </Card>
        </Col>

        <Col xs={24} xl={10}>
          <Card
            title="变量管理"
            extra={<Typography.Text type="secondary">声明与正文双向校验</Typography.Text>}
          >
            {selected ? (
              <>
                <Table
                  rowKey="name"
                  size="small"
                  pagination={false}
                  dataSource={selected.variables}
                  columns={[
                    {
                      title: '变量',
                      dataIndex: 'name',
                      render: (value: string) => <Typography.Text code>{`{{${value}}}`}</Typography.Text>,
                    },
                    {
                      title: '类型',
                      dataIndex: 'type',
                      render: (value: string | undefined) => value ?? 'string',
                    },
                    {
                      title: '赋值方式',
                      dataIndex: 'mode',
                      render: (value: string | undefined) =>
                        value === 'inline' ? '模板内联' : '运行时注入',
                    },
                  ]}
                />
                {/* Schema 默认收起：完整 schema 有 60 多行，展开后会把右侧卡片
                    撑到近一屏高，左侧版本列表就跟着空出一大片。
                    需要用的人点开即可，默认状态保持页面紧凑。 */}
                <Collapse
                  ghost
                  size="small"
                  items={[
                    {
                      key: 'schema',
                      label: (
                        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                          输出 Schema（点开查看）
                        </Typography.Text>
                      ),
                      children: (
                        <pre
                          style={{
                            margin: 0,
                            padding: 12,
                            background: '#fafafa',
                            borderRadius: 6,
                            fontSize: 12,
                            maxHeight: 260,
                            overflow: 'auto',
                          }}
                        >
                          {JSON.stringify(selected.output_schema, null, 2)}
                        </pre>
                      ),
                    },
                  ]}
                />
                <Typography.Paragraph type="secondary" style={{ margin: '8px 0 0' }}>
                  正文里出现但未声明的变量会标红；保存时服务端也会再校验一次。
                  不符合输出 Schema 的模型结果视为失败，并重试一次。
                </Typography.Paragraph>
              </>
            ) : (
              <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="选择一个版本查看变量" />
            )}
          </Card>
        </Col>
      </Row>

      <Card
        title="运行时赋值"
        extra={
          <Typography.Text type="secondary">
            给定变量值，渲染最终发给模型的 Prompt
          </Typography.Text>
        }
        style={{ marginTop: 16 }}
      >
        <Row gutter={[12, 12]} align="middle">
          <Col flex="auto">
            <Select
              style={{ width: '100%' }}
              placeholder="从评测样本里选一条，自动填入消息正文"
              allowClear
              value={sampleId}
              options={samples.map((sample) => ({
                value: sample.sample_id,
                label: `${sample.name}（期望：${sample.expect_topic_name ?? '不归类'}）`,
              }))}
              onChange={(value) => {
                setSampleId(value);
                const sample = samples.find((item) => item.sample_id === value);
                if (sample?.values.message_text) {
                  setMessageText(String(sample.values.message_text));
                }
              }}
            />
          </Col>
          <Col>
            <Button
              type="primary"
              icon={<SendOutlined />}
              loading={saving}
              disabled={!selectedVersion}
              onClick={() => void handleRender()}
            >
              渲染最终 Prompt
            </Button>
          </Col>
        </Row>

        <Input.TextArea
          style={{ marginTop: 12 }}
          rows={3}
          value={messageText}
          onChange={(event) => setMessageText(event.target.value)}
          placeholder="输入一条消息正文"
        />

        <Typography.Paragraph type="secondary" style={{ margin: '12px 0 8px' }}>
          渲染结果
        </Typography.Paragraph>
        <pre
          style={{
            margin: 0,
            padding: 14,
            minHeight: 120,
            background: '#0b1020',
            color: '#e6edf3',
            borderRadius: 8,
            fontSize: 12,
            lineHeight: 1.7,
            whiteSpace: 'pre-wrap',
            wordBreak: 'break-word',
          }}
        >
          {rendered || '点击“渲染最终 Prompt”查看结果'}
        </pre>
      </Card>

      <Card
        title="Prompt 预览"
        extra={
          <Typography.Text type="secondary">
            {selected
              ? `${selected.prompt_version} · ${LABEL_TEXT[selected.label] ?? selected.label}`
              : '未选择版本'}
          </Typography.Text>
        }
        style={{ marginTop: 16 }}
      >
        {selected ? (
          <>
            <pre
              style={{
                margin: 0,
                padding: 14,
                background: '#fafafa',
                borderRadius: 8,
                fontSize: 12,
                lineHeight: 1.8,
                whiteSpace: 'pre-wrap',
                wordBreak: 'break-word',
              }}
            >
              {renderHighlighted(selected.body, declared)}
            </pre>
            <Typography.Paragraph type="secondary" style={{ margin: '8px 0 0' }}>
              蓝色为已声明变量，红色为未声明变量。未声明变量必须在变量管理中补充后才能保存。
            </Typography.Paragraph>
          </>
        ) : (
          <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="选择一个版本预览" />
        )}
      </Card>

      <Modal
        title="新建 Prompt 草稿"
        open={createOpen}
        onCancel={() => setCreateOpen(false)}
        onOk={() => void handleCreate()}
        confirmLoading={saving}
        okText="创建草稿"
        width={760}
        destroyOnHidden
      >
        <Form form={createForm} layout="vertical">
          <Form.Item
            name="body"
            label="Prompt 正文"
            rules={[{ required: true, message: '请填写 Prompt 正文' }]}
          >
            <Input.TextArea rows={14} style={{ fontFamily: 'monospace' }} />
          </Form.Item>
          <Form.Item
            name="commit_msg"
            label="变更说明"
            rules={[{ required: true, message: '请填写变更说明' }]}
          >
            <Input placeholder="例如：补充理由长度不超过 40 字的要求" maxLength={200} />
          </Form.Item>
        </Form>
      </Modal>

      <Modal
        title={
          publishTarget?.needsForce
            ? `紧急发布 ${publishTarget.version} 到生产`
            : `发布 ${publishTarget?.version ?? ''} 到${
                publishTarget?.target === 'production' ? '生产' : '预发'
              }`
        }
        open={publishTarget !== null}
        onCancel={() => setPublishTarget(null)}
        onOk={() => void handlePublish()}
        confirmLoading={saving}
        okText={publishTarget?.needsForce ? '确认紧急发布' : '确认发布'}
        okButtonProps={{ danger: publishTarget?.needsForce }}
      >
        {publishTarget?.needsForce ? (
          <>
            <Alert
              type="warning"
              showIcon
              message="该版本没有评测分数"
              description="正常流程要求先跑评测。紧急发布必须填写至少 20 字理由，理由会写入版本说明并进入审计。"
              style={{ marginBottom: 12 }}
            />
            <Input.TextArea
              rows={4}
              value={forceReason}
              onChange={(event) => setForceReason(event.target.value)}
              placeholder="请说明为什么必须跳过评测，例如：线上归类全部失败，需要立即回滚到修复版本"
              maxLength={200}
              showCount
            />
          </>
        ) : (
          <Typography.Paragraph style={{ marginBottom: 0 }}>
            发布后，新请求会使用该版本。旧版本会保留，随时可以回滚。
          </Typography.Paragraph>
        )}
      </Modal>
    </div>
  );
}
