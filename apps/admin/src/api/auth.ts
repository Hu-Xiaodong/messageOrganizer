// 后台认证接口封装。
// 每个函数只负责“调接口 + 返回带类型的数据”，不处理界面状态。

import { apiRequest } from '../api/http';

export type AdminRole = 'product' | 'algorithm' | 'support' | 'data' | 'admin';

export interface AdminInfo {
  admin_id: string;
  email: string;
  display_name: string | null;
  role: AdminRole;
  totp_bound: boolean;
  last_login_at: string | null;
}

export interface AdminLoginResult {
  token: string;
  expires_at: string;
  admin: AdminInfo;
}

export interface TotpSetupResult {
  secret: string;
  otpauth_uri: string;
}

export interface TotpBindResult {
  recovery_codes: string[];
}

export function adminLogin(
  email: string,
  password: string,
  totpCode: string,
): Promise<AdminLoginResult> {
  return apiRequest<AdminLoginResult>('/admin/v1/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password, totp_code: totpCode }),
  });
}

export function fetchAdminMe(): Promise<AdminInfo> {
  return apiRequest<AdminInfo>('/admin/v1/auth/me');
}

export function adminLogout(): Promise<{ revoked: boolean }> {
  return apiRequest<{ revoked: boolean }>('/admin/v1/auth/logout', {
    method: 'POST',
  });
}

export function setupTotp(
  email: string,
  password: string,
): Promise<TotpSetupResult> {
  return apiRequest<TotpSetupResult>('/admin/v1/auth/totp/setup', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
  });
}

export function bindTotp(
  email: string,
  password: string,
  code: string,
): Promise<TotpBindResult> {
  return apiRequest<TotpBindResult>('/admin/v1/auth/totp/bind', {
    method: 'POST',
    body: JSON.stringify({ email, password, code }),
  });
}
