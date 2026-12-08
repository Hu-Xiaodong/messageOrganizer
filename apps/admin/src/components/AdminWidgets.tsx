// 后台通用展示组件与格式化函数。
// 放这里的理由：多个 M6 页面都要显示人数、字节数、状态标签，
// 各写一份容易出现“同一个状态在 A 页绿色、B 页蓝色”的不一致。

import { Card, Progress, Space, Statistic, Tag, Typography } from 'antd';
import type { ReactNode } from 'react';

export function formatBytes(bytes: number): string {
  if (!bytes) {
    return '0 B';
  }
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let value = bytes;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(value >= 10 ? 0 : 1)} ${units[index]}`;
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) {
    return '—';
  }
  return new Date(value).toLocaleString('zh-CN');
}

export function formatDuration(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) {
    return '—';
  }
  if (seconds < 3600) {
    return `${Math.round(seconds / 60)} 分钟`;
  }
  if (seconds < 86400) {
    return `${(seconds / 3600).toFixed(1)} 小时`;
  }
  return `${(seconds / 86400).toFixed(1)} 天`;
}

export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined) {
    return '—';
  }
  return `${(value * 100).toFixed(2)}%`;
}

const STATUS_LABEL: Record<string, { text: string; color: string }> = {
  active: { text: '正常', color: 'green' },
  disabled: { text: '已禁用', color: 'red' },
  deleting: { text: '删除中', color: 'orange' },
  deleted: { text: '已删除', color: 'default' },
  pending_verify: { text: '待验证', color: 'gold' },
  unbound: { text: '未绑定', color: 'default' },
  expired: { text: '已过期', color: 'red' },
  revoked: { text: '已撤销', color: 'red' },
  connected: { text: '已连接', color: 'green' },
  circuit_open: { text: '熔断', color: 'red' },
  schema_failed: { text: '校验失败', color: 'orange' },
  enabled: { text: '已启用', color: 'green' },
  success: { text: '成功', color: 'green' },
  failed: { text: '失败', color: 'red' },
  running: { text: '运行中', color: 'blue' },
  open: { text: '未处理', color: 'red' },
  acknowledged: { text: '已认领', color: 'orange' },
  resolved: { text: '已解决', color: 'green' },
  new: { text: '新反馈', color: 'blue' },
  processing: { text: '处理中', color: 'orange' },
  ok: { text: '正常', color: 'green' },
  degraded: { text: '降级', color: 'orange' },
};

export function StatusTag({ status }: { status: string | null | undefined }) {
  if (!status) {
    return <Tag>—</Tag>;
  }
  const item = STATUS_LABEL[status];
  return <Tag color={item?.color ?? 'default'}>{item?.text ?? status}</Tag>;
}

export function StatCard({
  title,
  value,
  suffix,
  hint,
  tone,
  icon,
}: {
  title: string;
  value: ReactNode;
  suffix?: string;
  hint?: ReactNode;
  tone?: 'blue' | 'green' | 'orange' | 'red';
  icon?: ReactNode;
}) {
  const colorMap = {
    blue: '#1677ff',
    green: '#52c41a',
    orange: '#fa8c16',
    red: '#ff4d4f',
  };
  return (
    <Card size="small" className="mo-stat-card">
      <Statistic
        title={
          <Space size={6}>
            {icon}
            <span>{title}</span>
          </Space>
        }
        value={typeof value === 'number' ? value : undefined}
        formatter={typeof value === 'number' ? undefined : () => value}
        suffix={suffix}
        valueStyle={{ color: tone ? colorMap[tone] : undefined, fontSize: 24 }}
      />
      {hint && (
        <Typography.Text type="secondary" style={{ fontSize: 12 }}>
          {hint}
        </Typography.Text>
      )}
    </Card>
  );
}

export function RateBar({ value }: { value: number | null }) {
  if (value === null) {
    return <Typography.Text type="secondary">—</Typography.Text>;
  }
  const percentValue = Math.round(value * 100);
  const color = percentValue >= 30 ? '#ff4d4f' : percentValue >= 15 ? '#fa8c16' : '#52c41a';
  return (
    <Progress
      percent={percentValue}
      size="small"
      strokeColor={color}
      format={(percent) => `${String(percent)}%`}
    />
  );
}
