// 后台登录令牌的本地存储。
//
// 为什么用 localStorage：
// 后台是浏览器应用，刷新页面后需要保持登录态。
// localStorage 会被同一域名下的脚本读取，所以后台必须防住 XSS（跨站脚本攻击）。
// 更安全的方案是 HttpOnly Cookie（JavaScript 读不到），但它要求后端配合 CSRF 防护，
// 内测阶段先用 localStorage，后续上线前可以切换。

const TOKEN_KEY = 'mo_admin_token';

export function getToken(): string | null {
  return window.localStorage.getItem(TOKEN_KEY);
}

export function setToken(token: string): void {
  window.localStorage.setItem(TOKEN_KEY, token);
}

export function clearToken(): void {
  window.localStorage.removeItem(TOKEN_KEY);
}
