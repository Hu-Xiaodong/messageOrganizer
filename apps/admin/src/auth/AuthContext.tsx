// 后台登录态的全局管理。
//
// 为什么用 React Context 而不是 Redux/Zustand：
// M1 只需要“当前管理员是谁、是否已登录、登录/退出”三件事，
// Context + useState 足够，少一个依赖就少一份维护成本。
// 等后台页面多起来、需要缓存大量接口数据时，再引入 TanStack Query 和 Zustand。

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from 'react';
import {
  adminLogin,
  adminLogout,
  fetchAdminMe,
  type AdminInfo,
  type AdminLoginResult,
} from '../api/auth';
import { clearToken, getToken, setToken } from './session';

type AuthStatus = 'loading' | 'authenticated' | 'anonymous';

interface AuthContextValue {
  status: AuthStatus;
  admin: AdminInfo | null;
  login: (
    email: string,
    password: string,
    totpCode: string,
  ) => Promise<AdminLoginResult>;
  logout: () => Promise<void>;
  refresh: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>(
    getToken() ? 'loading' : 'anonymous',
  );
  const [admin, setAdmin] = useState<AdminInfo | null>(null);

  const refresh = useCallback(async () => {
    if (!getToken()) {
      setStatus('anonymous');
      setAdmin(null);
      return;
    }
    try {
      const me = await fetchAdminMe();
      setAdmin(me);
      setStatus('authenticated');
    } catch {
      // 令牌过期、被撤销或账号被停用，统一清掉本地登录态。
      clearToken();
      setAdmin(null);
      setStatus('anonymous');
    }
  }, []);

  // 页面刷新后，用本地令牌换回管理员信息，避免每次刷新都重新登录。
  useEffect(() => {
    void refresh();
  }, [refresh]);

  const login = useCallback(
    async (email: string, password: string, totpCode: string) => {
      const result = await adminLogin(email, password, totpCode);
      setToken(result.token);
      setAdmin(result.admin);
      setStatus('authenticated');
      return result;
    },
    [],
  );

  const logout = useCallback(async () => {
    try {
      await adminLogout();
    } catch {
      // 网络失败也要清掉本地登录态：服务端令牌会自然过期。
    } finally {
      clearToken();
      setAdmin(null);
      setStatus('anonymous');
    }
  }, []);

  const value = useMemo(
    () => ({ status, admin, login, logout, refresh }),
    [status, admin, login, logout, refresh],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const context = useContext(AuthContext);
  if (!context) {
    throw new Error('useAuth 必须在 AuthProvider 内部使用');
  }
  return context;
}
