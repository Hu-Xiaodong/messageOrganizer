import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { App as AntdApp, ConfigProvider } from 'antd';
import zhCN from 'antd/locale/zh_CN';
import 'antd/dist/reset.css';
import './styles/global.css';
import { AppRoutes } from './router';
import { AuthProvider } from './auth/AuthContext';

// React 18 的入口：createRoot 把根组件挂到 index.html 的 #root 上。
// ConfigProvider 统一设置中文语言包和主题色，避免每个页面重复配置。
// AntdApp 提供 message / notification / modal 的上下文，后续页面用 App.useApp() 获取。
// AuthProvider 放在路由外层：所有页面共享同一份“当前管理员”状态。
ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <ConfigProvider
      locale={zhCN}
      theme={{
        token: {
          // 主色取自原型：深靛蓝，不是 Antd 默认的亮蓝。
          colorPrimary: '#284578',
          colorLink: '#284578',
          colorInfo: '#284578',
          colorBgLayout: '#f6f8fc',
          colorBorderSecondary: '#e5eaf1',
          colorText: '#192638',
          colorTextSecondary: '#526172',
          borderRadius: 8,
          fontFamily:
            "'Noto Sans SC', 'PingFang SC', 'Hiragino Sans GB', 'Microsoft YaHei', system-ui, sans-serif",
        },
        components: {
          // 表格去掉外框和粗描边，贴合原型的“细线分隔、无竖直边框”。
          Table: {
            headerBg: 'transparent',
            headerColor: '#526172',
            rowHoverBg: '#eef3fa',
            borderColor: '#e5eaf1',
            cellPaddingBlockSM: 10,
          },
        },
      }}
    >
      <AntdApp>
        <BrowserRouter>
          <AuthProvider>
            <AppRoutes />
          </AuthProvider>
        </BrowserRouter>
      </AntdApp>
    </ConfigProvider>
  </React.StrictMode>,
);
