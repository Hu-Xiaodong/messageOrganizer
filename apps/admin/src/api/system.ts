// 系统管理接口：开关、告警、账号、密钥、定时任务、健康、帮助。

import { apiRequest } from './http';

// ===== 功能开关 =====

export interface FeatureFlag {
  flag_key: string;
  name: string;
  description: string;
  enabled: boolean;
  rollout_percent: number;
  high_risk: boolean;
  updated_by: string | null;
  updated_at: string;
  estimated_users: number;
  total_users: number;
}

export interface FlagList {
  items: FeatureFlag[];
  rollout_levels: number[];
  total_users: number;
}

export function fetchFlags(): Promise<FlagList> {
  return apiRequest<FlagList>('/admin/v1/system/flags');
}

export function updateFlag(
  flagKey: string,
  payload: { enabled?: boolean; rollout_percent?: number; confirm?: boolean },
): Promise<FeatureFlag> {
  return apiRequest<FeatureFlag>(`/admin/v1/system/flags/${flagKey}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

// ===== 告警 =====

export interface AlertCheck {
  rule_key: string;
  title: string;
  level: string;
  channels: string[];
  owners: string[];
  value: number | null;
  threshold: string;
  triggered: boolean;
  detail: string;
}

export interface AlertEvent {
  alert_id: number;
  rule_key: string;
  level: string;
  title: string;
  detail: string;
  status: string;
  triggered_at: string;
  acknowledged_at: string | null;
  acknowledged_by: string | null;
  resolved_at: string | null;
}

export interface OncallContact {
  contact_id: number;
  name: string;
  role: string;
  phone: string | null;
  email: string | null;
  channel: string;
  escalation_order: number;
}

export interface AlertsResult {
  checks: AlertCheck[];
  events: AlertEvent[];
  oncall: OncallContact[];
}

export function fetchAlerts(): Promise<AlertsResult> {
  return apiRequest<AlertsResult>('/admin/v1/system/alerts');
}

export function evaluateAlerts(): Promise<{ created: number; checks: AlertCheck[] }> {
  return apiRequest<{ created: number; checks: AlertCheck[] }>(
    '/admin/v1/system/alerts/evaluate',
    { method: 'POST' },
  );
}

export function acknowledgeAlert(alertId: number): Promise<{ status: string }> {
  return apiRequest<{ status: string }>(
    `/admin/v1/system/alerts/${String(alertId)}/ack`,
    { method: 'POST' },
  );
}

export function resolveAlert(alertId: number): Promise<{ status: string }> {
  return apiRequest<{ status: string }>(
    `/admin/v1/system/alerts/${String(alertId)}/resolve`,
    { method: 'POST' },
  );
}

// ===== 后台账号 =====

export interface AdminAccount {
  admin_id: string;
  email: string;
  display_name: string | null;
  role: string;
  status: string;
  totp_bound: boolean;
  last_login_at: string | null;
  created_at: string;
  active_sessions: number;
}

export interface AdminSession {
  session_id: string;
  admin_id: string;
  admin_email: string;
  admin_name: string | null;
  ip_hash: string | null;
  user_agent: string | null;
  created_at: string;
  expires_at: string;
}

export function fetchAdmins(): Promise<{ items: AdminAccount[] }> {
  return apiRequest<{ items: AdminAccount[] }>('/admin/v1/system/admins');
}

export function createAdmin(payload: {
  email: string;
  display_name?: string;
  role: string;
  password: string;
}): Promise<AdminAccount> {
  return apiRequest<AdminAccount>('/admin/v1/system/admins', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function updateAdmin(
  adminId: string,
  payload: { display_name?: string; role?: string; status?: string },
): Promise<AdminAccount> {
  return apiRequest<AdminAccount>(`/admin/v1/system/admins/${adminId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  });
}

export function resetAdminPassword(
  adminId: string,
): Promise<{ temporary_password: string }> {
  return apiRequest<{ temporary_password: string }>(
    `/admin/v1/system/admins/${adminId}/reset-password`,
    { method: 'POST' },
  );
}

export function resetAdminTotp(adminId: string): Promise<{ totp_bound: boolean }> {
  return apiRequest<{ totp_bound: boolean }>(
    `/admin/v1/system/admins/${adminId}/reset-totp`,
    { method: 'POST' },
  );
}

export function fetchAdminSessions(): Promise<{ items: AdminSession[] }> {
  return apiRequest<{ items: AdminSession[] }>(
    '/admin/v1/system/admin-sessions',
  );
}

export function revokeAdminSession(sessionId: string): Promise<{ revoked: boolean }> {
  return apiRequest<{ revoked: boolean }>(
    `/admin/v1/system/admin-sessions/${sessionId}/revoke`,
    { method: 'POST' },
  );
}

// ===== API 密钥 =====

export interface ApiKeyRow {
  key_id: string;
  name: string;
  key_masked: string;
  scopes: string[];
  ip_whitelist: string[];
  expires_at: string | null;
  created_by: string;
  created_at: string;
  revoked_at: string | null;
  last_used_at: string | null;
  call_count: number;
  failure_count: number;
  status: string;
}

export interface ApiKeyList {
  items: ApiKeyRow[];
  scopes: Array<{ key: string; description: string }>;
  usage: { active_keys: number; total_calls: number; total_failures: number };
}

export function fetchApiKeys(): Promise<ApiKeyList> {
  return apiRequest<ApiKeyList>('/admin/v1/system/api-keys');
}

export function createApiKey(payload: {
  name: string;
  scopes: string[];
  expires_days?: number;
  ip_whitelist?: string[];
}): Promise<{ key: ApiKeyRow; plaintext: string }> {
  return apiRequest<{ key: ApiKeyRow; plaintext: string }>(
    '/admin/v1/system/api-keys',
    { method: 'POST', body: JSON.stringify(payload) },
  );
}

export function revokeApiKey(keyId: string): Promise<ApiKeyRow> {
  return apiRequest<ApiKeyRow>(`/admin/v1/system/api-keys/${keyId}/revoke`, {
    method: 'POST',
  });
}

// ===== 定时任务 =====

export interface ScheduledJob {
  job_key: string;
  name: string;
  description: string;
  cron_expr: string;
  enabled: boolean;
  last_run_at: string | null;
  last_status: string | null;
  last_duration_ms: number | null;
  last_detail: Record<string, unknown> | null;
}

export interface JobRun {
  run_id: number;
  job_key: string;
  trigger: string;
  operator: string | null;
  status: string;
  started_at: string;
  finished_at: string | null;
  duration_ms: number | null;
  detail: Record<string, unknown> | null;
  error: string | null;
}

export interface JobList {
  items: ScheduledJob[];
  runs: JobRun[];
}

export function fetchJobs(): Promise<JobList> {
  return apiRequest<JobList>('/admin/v1/system/jobs');
}

export interface JobRunResult {
  run_id: number;
  job_key: string;
  status: string;
  duration_ms: number | null;
  detail: Record<string, unknown> | null;
  error: string | null;
}

export function runJob(jobKey: string): Promise<JobRunResult> {
  return apiRequest<JobRunResult>(`/admin/v1/system/jobs/${jobKey}/run`, {
    method: 'POST',
  });
}

export function toggleJob(jobKey: string, enabled: boolean): Promise<ScheduledJob> {
  return apiRequest<ScheduledJob>(`/admin/v1/system/jobs/${jobKey}`, {
    method: 'PATCH',
    body: JSON.stringify({ enabled }),
  });
}

// ===== 系统健康与帮助 =====

export interface SystemHealth {
  generated_at: string;
  service: {
    status: string;
    version: string;
    environment: string;
    started_at: string;
    uptime_seconds: number;
    uptime_human: string;
  };
  dependencies: {
    database: { ok: boolean; latency_ms: number };
    redis: { ok: boolean; latency_ms: number };
    storage: { ok: boolean; path: string; error: string | null };
    ai: {
      ok: boolean;
      provider: string | null;
      model: string | null;
      status: string;
      routing: string | null;
    };
    wechat: {
      adapter: string;
      poller_enabled: boolean;
      poller_running: boolean;
      worker_id: string;
      active_bindings: number;
      stale_bindings: number;
    };
    ai_worker: { enabled: boolean; running: boolean };
  };
  queues: {
    pending_ai: number;
    review_backlog: number;
    deleting_users: number;
    open_alerts: number;
  };
  data: {
    active_users: number;
    active_topics: number;
    attachment_count: number;
    attachment_bytes: number;
  };
  config: {
    threshold: {
      version: string;
      auto_sort_threshold: number;
      auto_new_topic_threshold: number;
      published_at: string | null;
    } | null;
    prompt: { version: string; eval_score: number | null; created_at: string } | null;
    model: { model_id: string; display_name: string; status: string } | null;
  };
  release: { version: string; started_at: string; note: string };
}

export function fetchSystemHealth(): Promise<SystemHealth> {
  return apiRequest<SystemHealth>('/admin/v1/system/health');
}

export interface HelpContent {
  manual: Array<{ key: string; title: string; steps: string[] }>;
  config: SystemHealth['config'];
  oncall: OncallContact[];
  feedback: {
    total: number;
    items: Array<{
      feedback_id: number;
      user_email: string | null;
      content: string;
      contact: string | null;
      status: string;
      created_at: string;
      handled_by: string | null;
      handled_at: string | null;
    }>;
    note: string;
  };
}

export function fetchHelp(): Promise<HelpContent> {
  return apiRequest<HelpContent>('/admin/v1/system/help');
}

export function updateFeedback(
  feedbackId: number,
  status: 'processing' | 'resolved',
): Promise<{ status: string }> {
  return apiRequest<{ status: string }>(
    `/admin/v1/system/feedback/${String(feedbackId)}`,
    { method: 'PATCH', body: JSON.stringify({ status }) },
  );
}
