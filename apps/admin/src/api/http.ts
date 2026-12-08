// 统一接口请求封装。
// M1 起自动带上登录令牌；请求失败统一抛出 ApiError。

import { getToken } from '../auth/session';

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;
  readonly requestId?: string;

  constructor(message: string, code: string, status: number, requestId?: string) {
    super(message);
    this.name = 'ApiError';
    this.code = code;
    this.status = status;
    this.requestId = requestId;
  }
}

interface ApiEnvelope<T> {
  code: string;
  message: string;
  data: T;
  request_id: string;
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL ?? '/api';
  const token = getToken();
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...init.headers,
    },
  });

  const requestId = response.headers.get('X-Request-ID') ?? undefined;
  const payload = (await response.json().catch(() => null)) as
    | ApiEnvelope<T>
    | null;

  if (!response.ok) {
    throw new ApiError(
      payload?.message ?? '请求失败，请稍后重试',
      payload?.code ?? 'HTTP_ERROR',
      response.status,
      requestId,
    );
  }

  // 只有同时包含 code、message、data 三个字段才认为是统一信封。
  // 不能简单地用“有没有 data 字段”判断：系统健康接口本身就返回一个 data 字段
  // 表示数据规模，如果按信封解包，页面拿到的会是数据规模而不是完整响应。
  const isEnvelope =
    payload !== null &&
    typeof payload === 'object' &&
    'code' in payload &&
    'message' in payload &&
    'data' in payload;

  return (isEnvelope ? (payload as ApiEnvelope<T>).data : payload) as T;
}

// CSV 下载：不能用 apiRequest，因为 CSV 不是 JSON，不能按统一信封解析。
// 这里仍然带上 Bearer 令牌，失败时尽量解析后端返回的错误信封。
export async function downloadCsv(path: string, filename: string): Promise<void> {
  const baseUrl = import.meta.env.VITE_API_BASE_URL ?? '/api';
  const token = getToken();
  const response = await fetch(`${baseUrl}${path}`, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) {
    const payload = (await response.json().catch(() => null)) as
      | ApiEnvelope<unknown>
      | null;
    throw new ApiError(
      payload?.message ?? '导出失败，请稍后重试',
      payload?.code ?? 'HTTP_ERROR',
      response.status,
      response.headers.get('X-Request-ID') ?? undefined,
    );
  }
  const blob = await response.blob();
  const url = window.URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.URL.revokeObjectURL(url);
}
