import { Navigate, Route, Routes } from 'react-router-dom';
import { AdminLayout } from './layouts/AdminLayout';
import { AccountsPage } from './pages/AccountsPage';
import { AiEvalPage } from './pages/AiEvalPage';
import { AiModelPage } from './pages/AiModelPage';
import { AiPromptPage } from './pages/AiPromptPage';
import { AiQualityPage } from './pages/AiQualityPage';
import { AiThresholdPage } from './pages/AiThresholdPage';
import { AlertsPage } from './pages/AlertsPage';
import { ApiKeysPage } from './pages/ApiKeysPage';
import { AuditLogsPage } from './pages/AuditLogsPage';
import { ClassificationPage } from './pages/ClassificationPage';
import { DashboardPage } from './pages/DashboardPage';
import { FeatureFlagsPage } from './pages/FeatureFlagsPage';
import { HelpPage } from './pages/HelpPage';
import { JobsPage } from './pages/JobsPage';
import { LoginPage } from './pages/LoginPage';
import { MetricsPage } from './pages/MetricsPage';
import { SystemHealthPage } from './pages/SystemHealthPage';
import { UsersPage } from './pages/UsersPage';
import { WechatMonitorPage } from './pages/WechatMonitorPage';
import { RequireAuth, RequireRole } from './auth/RequireAuth';

// 路由表：
// /login 不套后台布局；其余页面都要求登录，并套 AdminLayout。
// M6 增加指标、分类治理、用户管理、开关、告警、账号、密钥、任务、健康、帮助。
// 前端守卫只负责“看不到入口”，真正的权限判断在服务端，两者都做才叫纵深防御。
export function AppRoutes() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />

      <Route element={<RequireAuth />}>
        <Route path="/" element={<AdminLayout />}>
          <Route index element={<DashboardPage />} />
          <Route path="metrics" element={<MetricsPage />} />
          <Route path="quality" element={<AiQualityPage />} />
          <Route path="classification" element={<ClassificationPage />} />

          <Route
            path="wechat"
            element={
              <RequireRole roles={['product', 'algorithm', 'support', 'admin']}>
                <WechatMonitorPage />
              </RequireRole>
            }
          />
          <Route
            path="ai/thresholds"
            element={
              <RequireRole roles={['product', 'algorithm', 'admin']}>
                <AiThresholdPage />
              </RequireRole>
            }
          />
          <Route
            path="ai/prompts"
            element={
              <RequireRole roles={['product', 'algorithm', 'admin']}>
                <AiPromptPage />
              </RequireRole>
            }
          />
          <Route
            path="ai/models"
            element={
              <RequireRole roles={['product', 'algorithm', 'admin']}>
                <AiModelPage />
              </RequireRole>
            }
          />
          <Route
            path="ai/evals"
            element={
              <RequireRole roles={['product', 'algorithm', 'admin']}>
                <AiEvalPage />
              </RequireRole>
            }
          />
          <Route
            path="users"
            element={
              <RequireRole roles={['support', 'admin']}>
                <UsersPage />
              </RequireRole>
            }
          />
          <Route
            path="audit-logs"
            element={
              <RequireRole roles={['admin']}>
                <AuditLogsPage />
              </RequireRole>
            }
          />

          <Route path="system/flags" element={<FeatureFlagsPage />} />
          <Route path="system/alerts" element={<AlertsPage />} />
          <Route path="system/health" element={<SystemHealthPage />} />
          <Route
            path="system/accounts"
            element={
              <RequireRole roles={['admin']}>
                <AccountsPage />
              </RequireRole>
            }
          />
          <Route
            path="system/api-keys"
            element={
              <RequireRole roles={['admin']}>
                <ApiKeysPage />
              </RequireRole>
            }
          />
          <Route
            path="system/jobs"
            element={
              <RequireRole roles={['admin']}>
                <JobsPage />
              </RequireRole>
            }
          />
          <Route path="help" element={<HelpPage />} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Route>
    </Routes>
  );
}
