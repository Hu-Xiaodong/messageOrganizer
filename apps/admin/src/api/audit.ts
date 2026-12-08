// 变更审计接口。M6 在 M1 的列表基础上增加了动作前缀、结果、对象类型、时间范围筛选与导出。

import { apiRequest } from './http';

export interface AuditLog {
  audit_id: number;
  admin_id: string | null;
  admin_email: string | null;
  action: string;
  target_type: string | null;
  target_id: string | null;
  before_value: Record<string, unknown> | null;
  after_value: Record<string, unknown> | null;
  ip_hash: string | null;
  result: string;
  request_id: string | null;
  created_at: string;
}

export interface AuditListResult {
  items: AuditLog[];
  total: number;
}

export interface AuditFilters {
  action?: string;
  action_prefix?: string;
  admin_id?: string;
  result?: string;
  target_type?: string;
  created_from?: string;
  created_to?: string;
  limit?: number;
  offset?: number;
}

export function fetchAuditLogs(filters: AuditFilters): Promise<AuditListResult> {
  const query = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      query.set(key, String(value));
    }
  });
  return apiRequest<AuditListResult>(`/admin/v1/audit-logs?${query.toString()}`);
}
