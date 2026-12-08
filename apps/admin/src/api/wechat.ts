// 微信收件监控接口。
// 返回结构与后端 admin_schemas.py 一一对应，字段改动时两边要同步。

import { apiRequest } from './http';

export interface WechatMonitorKpis {
  bound_total: number;
  active: number;
  pending_verify: number;
  expired: number;
  rate_limited: number;
  qr_wait: number;
  qr_expired: number;
}

export interface WechatHourlyHealth {
  hour: string;
  success: number;
  failure: number;
  success_rate: number | null;
}

export interface WechatFailureBucket {
  reason: string;
  label: string;
  count: number;
  ratio: number;
}

export interface WechatWorkerRow {
  binding_id: string;
  bot_id: string;
  status: string;
  status_label: string;
  lock_owner: string | null;
  last_poll_at: string | null;
  cursor_delay_seconds: number | null;
  dedupe_hits_today: number;
}

export interface WechatMonitorData {
  generated_at: string;
  kpis: WechatMonitorKpis;
  overall_success_rate: number | null;
  hourly_health: WechatHourlyHealth[];
  failure_distribution: WechatFailureBucket[];
  workers: WechatWorkerRow[];
  /** Redis 不可用时为 false，此时 hourly_health 全为 0。 */
  stats_available?: boolean;
}

export function fetchWechatMonitor(): Promise<WechatMonitorData> {
  return apiRequest<WechatMonitorData>('/admin/v1/wechat/monitor');
}
