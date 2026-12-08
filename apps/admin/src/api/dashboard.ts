// 总览、指标看板与热力图接口。
// 字段与后端 app/modules/dashboard/router.py 返回结构一一对应。

import { apiRequest } from './http';

export interface DashboardTrendPoint {
  date: string;
  messages: number;
  review: number;
  auto: number;
}

export interface DashboardAlert {
  alert_id: number;
  rule_key: string;
  level: string;
  title: string;
  status: string;
  triggered_at: string;
}

export interface DashboardOverview {
  generated_at: string;
  users: {
    total: number;
    active_7d: number;
    active_30d: number;
    wechat_bound: number;
    pending_deletions: number;
  };
  messages: {
    total: number;
    states: Record<string, number>;
    review_backlog: number;
    classified_total: number;
    auto_rate: number | null;
  };
  ai: {
    runs_today: number;
    runs_7d: number;
    success_rate_7d: number | null;
  };
  attachments: {
    bytes: number;
    expiring_7d_bytes: number;
    expiring_7d_count: number;
  };
  ops: {
    open_alerts: number;
    recent_alerts: DashboardAlert[];
  };
  trend: DashboardTrendPoint[];
  config: {
    threshold: {
      version: string;
      auto_sort_threshold: number;
      auto_new_topic_threshold: number;
    } | null;
    prompt: { version: string; eval_score: number | null } | null;
    model: { model_id: string; display_name: string; status: string } | null;
  };
}

export interface MetricItem {
  key: string;
  name: string;
  value: number | null;
  unit: string;
  target: number | null;
  status: 'ok' | 'warn' | 'unknown';
  definition: string;
  collected: boolean;
  note: string | null;
}

export interface MetricsResult {
  generated_at: string;
  business: MetricItem[];
  admin: MetricItem[];
}

export interface HeatmapCell {
  bucket: string;
  topic: string;
  count: number;
  corrected: number;
  correction_rate: number | null;
}

export interface HeatmapBucketTotal {
  bucket: string;
  count: number;
  corrected: number;
  correction_rate: number | null;
}

export interface QualityHeatmap {
  days: number;
  buckets: string[];
  topics: string[];
  cells: HeatmapCell[];
  bucket_totals: HeatmapBucketTotal[];
  total: number;
}

export function fetchDashboardOverview(): Promise<DashboardOverview> {
  return apiRequest<DashboardOverview>('/admin/v1/dashboard/overview');
}

export function fetchDashboardMetrics(): Promise<MetricsResult> {
  return apiRequest<MetricsResult>('/admin/v1/dashboard/metrics');
}

export function fetchQualityHeatmap(days = 7): Promise<QualityHeatmap> {
  return apiRequest<QualityHeatmap>(
    `/admin/v1/dashboard/heatmap?days=${String(days)}`,
  );
}
