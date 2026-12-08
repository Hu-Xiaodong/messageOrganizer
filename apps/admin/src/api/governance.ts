// 分类治理与用户管理接口。

import { apiRequest } from './http';

export interface ClassificationOverview {
  total: number;
  new_this_week: number;
  ai_count: number;
  ai_ratio: number | null;
  empty_count: number;
  total_messages: number;
  weekly_new_threshold: number;
  topic_share_threshold: number;
  warnings: Array<{
    type: string;
    level: string;
    title: string;
    detail: string;
    topic_id?: string;
    quick_action?: string;
  }>;
}

export interface TopicRow {
  topic_id: string;
  name: string;
  origin: string;
  owner_email: string | null;
  message_count: number;
  new_7d: number;
  avg_confidence: number | null;
  decision_total: number;
  corrected_total: number;
  correction_rate: number | null;
  created_at: string;
  archived_at: string | null;
}

export interface TopicListResult {
  items: TopicRow[];
  total: number;
}

export interface ClassificationGrowth {
  days: number;
  series: Array<{ date: string; created: number; total: number }>;
}

export interface ClassificationSuggestions {
  naming_issues: Array<{
    topic_id: string;
    name: string;
    owner_email: string | null;
    reason: string;
  }>;
  merge_suggestions: Array<{
    source_topic_id: string;
    source_name: string;
    target_topic_id: string;
    target_name: string;
    owner_email: string | null;
    reason: string;
  }>;
  orphans: Array<{
    topic_id: string;
    name: string;
    owner_email: string | null;
    created_at: string;
  }>;
  scanned_topics: number;
}

export interface UserRow {
  user_id: string;
  email_masked: string | null;
  display_name: string | null;
  status: string;
  created_at: string;
  last_login_at: string | null;
  previous_login_at: string | null;
  login_interval_seconds: number | null;
  login_count: number;
  message_count: number;
  topic_count: number;
  review_count: number;
  wechat_status: string | null;
}

export interface UserListResult {
  items: UserRow[];
  total: number;
}

export interface UserOverview {
  total: number;
  active_7d: number;
  active_30d: number;
  wechat_bound: number;
  pending_delete: number;
  wechat_bind_ratio: number | null;
}

export interface UserDetail extends UserRow {
  deletion_requested_at: string | null;
  deleted_at: string | null;
  active_days_30: number;
  stats: {
    message_count: number;
    attachment_count: number;
    attachment_bytes: number;
    topic_count: number;
    review_count: number;
    note: string;
  };
  wechat: {
    status: string;
    bot_id: string | null;
    bound_at: string | null;
    last_poll_at: string | null;
  } | null;
  devices: Array<{
    device_id: string;
    platform: string;
    app_version: string;
    first_seen_at: string;
    last_seen_at: string;
  }>;
  login_history: Array<{ logged_in_at: string; ip_hash: string | null }>;
}

export interface UserFilters {
  status?: string;
  wechat_status?: string;
  created_from?: string;
  created_to?: string;
  last_login_from?: string;
  last_login_to?: string;
  login_min?: number;
  login_max?: number;
  q?: string;
  limit?: number;
  offset?: number;
}

function toQuery(filters: Record<string, unknown> | UserFilters): string {
  const query = new URLSearchParams();
  Object.entries(filters as Record<string, unknown>).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== '') {
      query.set(key, String(value));
    }
  });
  return query.toString();
}

export function fetchClassificationOverview(): Promise<ClassificationOverview> {
  return apiRequest<ClassificationOverview>('/admin/v1/classification/overview');
}

export function fetchTopics(params: {
  q?: string;
  origin?: string;
  status?: string;
  limit?: number;
  offset?: number;
}): Promise<TopicListResult> {
  return apiRequest<TopicListResult>(
    `/admin/v1/classification/topics?${toQuery(params)}`,
  );
}

export function fetchClassificationGrowth(days = 30): Promise<ClassificationGrowth> {
  return apiRequest<ClassificationGrowth>(
    `/admin/v1/classification/growth?days=${String(days)}`,
  );
}

export function fetchClassificationSuggestions(): Promise<ClassificationSuggestions> {
  return apiRequest<ClassificationSuggestions>(
    '/admin/v1/classification/suggestions',
  );
}

export function archiveTopic(topicId: string): Promise<{ topic_id: string; name: string }> {
  return apiRequest<{ topic_id: string; name: string }>(
    `/admin/v1/classification/topics/${topicId}/archive`,
    { method: 'POST' },
  );
}

export function archiveOrphans(): Promise<{ archived_count: number }> {
  return apiRequest<{ archived_count: number }>(
    '/admin/v1/classification/topics/archive-orphans',
    { method: 'POST' },
  );
}

export function mergeTopics(
  sourceTopicId: string,
  targetTopicId: string,
): Promise<{ messages_moved: number; source_name: string; target_name: string }> {
  return apiRequest<{
    messages_moved: number;
    source_name: string;
    target_name: string;
  }>('/admin/v1/classification/merge', {
    method: 'POST',
    body: JSON.stringify({
      source_topic_id: sourceTopicId,
      target_topic_id: targetTopicId,
    }),
  });
}

export function fetchUsersOverview(): Promise<UserOverview> {
  return apiRequest<UserOverview>('/admin/v1/users/overview');
}

export function fetchUsers(filters: UserFilters): Promise<UserListResult> {
  return apiRequest<UserListResult>(`/admin/v1/users?${toQuery(filters)}`);
}

export function fetchUserDetail(userId: string): Promise<UserDetail> {
  return apiRequest<UserDetail>(`/admin/v1/users/${userId}`);
}

export function revealUserEmail(userId: string): Promise<{ email: string }> {
  return apiRequest<{ email: string }>(`/admin/v1/users/${userId}/reveal-email`, {
    method: 'POST',
  });
}

export function changeUserStatus(
  userId: string,
  action: 'disable' | 'enable',
): Promise<{ before: string; after: string }> {
  return apiRequest<{ before: string; after: string }>(
    `/admin/v1/users/${userId}/status`,
    { method: 'POST', body: JSON.stringify({ action }) },
  );
}

export function deleteUser(
  userId: string,
  confirmEmail: string,
): Promise<{ accepted: boolean; impact: Record<string, number> }> {
  return apiRequest<{ accepted: boolean; impact: Record<string, number> }>(
    `/admin/v1/users/${userId}/delete`,
    { method: 'POST', body: JSON.stringify({ confirm_email: confirmEmail }) },
  );
}
