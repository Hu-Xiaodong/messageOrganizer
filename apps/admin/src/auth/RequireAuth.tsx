import type { ReactNode } from 'react';
import { Result, Spin } from 'antd';
import { Navigate, Outlet } from 'react-router-dom';
import { useAuth } from './AuthContext';
import type { AdminRole } from '../api/auth';

// 路由守卫：未登录访问任何后台页面，都跳回登录页。
export function RequireAuth() {
  const { status } = useAuth();

  if (status === 'loading') {
    return (
      <div
        style={{
          minHeight: '100vh',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
        }}
      >
        <Spin size="large" tip="正在校验登录态..." />
      </div>
    );
  }

  if (status === 'anonymous') {
    return <Navigate to="/login" replace />;
  }

  return <Outlet />;
}

// 角色守卫：前端只做“体验层”的隐藏与提示，
// 真正的权限判断必须在服务端做（越权请求会返回 403 并写审计）。
export function RequireRole({
  roles,
  children,
}: {
  roles: AdminRole[];
  children: ReactNode;
}) {
  const { admin } = useAuth();

  if (!admin || !roles.includes(admin.role)) {
    return (
      <Result
        status="403"
        title="没有访问权限"
        subTitle="当前账号的角色不能访问该页面。如有需要，请联系管理员调整角色。"
      />
    );
  }

  return <>{children}</>;
}
