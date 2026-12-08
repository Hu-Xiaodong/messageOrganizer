import { useRef, useState } from 'react';
import { Alert, App, Button, Form, Input, Modal, Space, Typography } from 'antd';
import { Navigate, useNavigate } from 'react-router-dom';
import { ApiError } from '../api/http';
import { bindTotp, setupTotp, type TotpSetupResult } from '../api/auth';
import { useAuth } from '../auth/AuthContext';

interface LoginFormValues {
  email: string;
  password: string;
  totp_code: string;
}

interface BindFormValues {
  code: string;
}

// 后台登录：邮箱 + 密码 + 验证器动态码。
// 视觉严格对照「管理后台-交互原型」的登录卡片：
// 左对齐品牌行、三个带标签的输入框、整宽主按钮、下方演示说明条。
// 如果账号还没绑定验证器，会弹出绑定向导（获取密钥 -> 输入 6 位码 -> 领取恢复码）。
export function LoginPage() {
  const navigate = useNavigate();
  const { status, login } = useAuth();
  const { message } = App.useApp();

  const [form] = Form.useForm<LoginFormValues>();
  const [bindForm] = Form.useForm<BindFormValues>();
  const [submitting, setSubmitting] = useState(false);

  const [setupOpen, setSetupOpen] = useState(false);
  const [setupLoading, setSetupLoading] = useState(false);
  const [setupInfo, setSetupInfo] = useState<TotpSetupResult | null>(null);
  const [recoveryCodes, setRecoveryCodes] = useState<string[] | null>(null);

  // 只放在内存里，关闭弹窗立即丢弃，不写 localStorage。
  const credentialsRef = useRef<{ email: string; password: string } | null>(null);

  if (status === 'authenticated') {
    return <Navigate to="/" replace />;
  }

  const openTotpSetup = async (email: string, password: string) => {
    credentialsRef.current = { email, password };
    setSetupOpen(true);
    setSetupInfo(null);
    setRecoveryCodes(null);
    setSetupLoading(true);
    try {
      setSetupInfo(await setupTotp(email, password));
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '获取验证器密钥失败');
    } finally {
      setSetupLoading(false);
    }
  };

  const handleFinish = async (values: LoginFormValues) => {
    setSubmitting(true);
    try {
      await login(values.email, values.password, values.totp_code);
      navigate('/', { replace: true });
    } catch (error) {
      if (error instanceof ApiError && error.code === 'TOTP_NOT_BOUND') {
        message.warning('该账号还未绑定验证器，请先完成绑定');
        await openTotpSetup(values.email, values.password);
      } else {
        message.error(error instanceof ApiError ? error.message : '登录失败，请稍后重试');
      }
    } finally {
      setSubmitting(false);
    }
  };

  const handleBind = async (values: BindFormValues) => {
    const credentials = credentialsRef.current;
    if (!credentials) {
      message.error('请重新输入邮箱和密码');
      return;
    }
    setSetupLoading(true);
    try {
      const result = await bindTotp(credentials.email, credentials.password, values.code);
      setRecoveryCodes(result.recovery_codes);
      message.success('验证器绑定成功，请输入验证器上的动态码登录');
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '绑定失败，请稍后重试');
    } finally {
      setSetupLoading(false);
    }
  };

  const closeSetup = () => {
    setSetupOpen(false);
    credentialsRef.current = null;
    setSetupInfo(null);
    setRecoveryCodes(null);
    bindForm.resetFields();
  };

  return (
    <div className="mo-login-wrap">
      <div className="mo-login-card">
        <div className="mo-login-brand">
          <span className="mo-brand-mark">记</span>
          个人文档助手 · 管理后台
        </div>
        <p className="mo-login-sub">仅限内部人员使用 · 不开放自助注册</p>

        <Form<LoginFormValues>
          form={form}
          layout="vertical"
          requiredMark={false}
          onFinish={handleFinish}
          initialValues={{ email: 'admin@example.com' }}
        >
          <div className="mo-login-field">
            <Form.Item
              label="账号"
              name="email"
              style={{ marginBottom: 0 }}
              rules={[
                { required: true, message: '请输入邮箱' },
                { type: 'email', message: '邮箱格式不正确' },
              ]}
            >
              <Input placeholder="admin@example.com" />
            </Form.Item>
          </div>

          <div className="mo-login-field">
            <Form.Item
              label="密码"
              name="password"
              style={{ marginBottom: 0 }}
              rules={[
                { required: true, message: '请输入密码' },
                { min: 8, message: '密码至少 8 位' },
              ]}
            >
              <Input.Password placeholder="管理员密码" />
            </Form.Item>
          </div>

          <div className="mo-login-field">
            <Form.Item
              label="动态验证码（TOTP）"
              name="totp_code"
              style={{ marginBottom: 0 }}
              rules={[
                { required: true, message: '请输入验证器上的 6 位数字' },
                { pattern: /^\d{6}$/, message: '请输入 6 位数字' },
              ]}
            >
              <Input placeholder="6 位数字" maxLength={6} inputMode="numeric" />
            </Form.Item>
          </div>

          <Button
            type="primary"
            htmlType="submit"
            block
            size="large"
            loading={submitting}
            className="mo-login-btn"
          >
            登录
          </Button>
        </Form>

        <div className="mo-login-note">
          正式产品强制 TOTP 二次验证，首次登录需绑定验证器并保存 10 个恢复码；
          连续 5 次密码错误锁定 15 分钟。
        </div>
      </div>

      <Modal
        title="绑定验证器（首次登录）"
        open={setupOpen}
        onCancel={closeSetup}
        maskClosable={false}
        footer={
          recoveryCodes
            ? [
                <Button key="done" type="primary" onClick={closeSetup}>
                  我已保存恢复码
                </Button>,
              ]
            : [
                <Button key="cancel" onClick={closeSetup}>
                  取消
                </Button>,
                <Button
                  key="bind"
                  type="primary"
                  loading={setupLoading}
                  disabled={!setupInfo}
                  onClick={() => bindForm.submit()}
                >
                  确认绑定
                </Button>,
              ]
        }
      >
        {recoveryCodes ? (
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <Alert
              type="warning"
              showIcon
              message="恢复码只显示这一次"
              description="验证器丢失时，每个恢复码可登录一次。请立刻离线保存，不要截图发到聊天工具里。"
            />
            <Input.TextArea
              readOnly
              autoSize={{ minRows: 6, maxRows: 10 }}
              value={recoveryCodes.join('\n')}
            />
          </Space>
        ) : (
          <Space direction="vertical" size="middle" style={{ width: '100%' }}>
            <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
              1. 在手机上打开验证器 App（如 Google Authenticator、Microsoft Authenticator）。
              <br />
              2. 手动添加密钥，或复制下面的 otpauth 链接生成二维码后扫描。
            </Typography.Paragraph>

            {setupInfo ? (
              <>
                <Typography.Text copyable={{ text: setupInfo.secret }}>
                  密钥:{setupInfo.secret}
                </Typography.Text>
                <Input.TextArea
                  readOnly
                  autoSize={{ minRows: 2, maxRows: 4 }}
                  value={setupInfo.otpauth_uri}
                />
              </>
            ) : (
              <Typography.Text type="secondary">正在生成密钥...</Typography.Text>
            )}

            <Typography.Paragraph type="secondary" style={{ marginBottom: 0 }}>
              3. 输入验证器当前显示的 6 位动态码，完成绑定。
            </Typography.Paragraph>

            <Form<BindFormValues> form={bindForm} onFinish={handleBind}>
              <Form.Item
                name="code"
                rules={[
                  { required: true, message: '请输入 6 位动态码' },
                  { pattern: /^\d{6}$/, message: '请输入 6 位数字' },
                ]}
              >
                <Input placeholder="验证器动态码" maxLength={6} inputMode="numeric" />
              </Form.Item>
            </Form>
          </Space>
        )}
      </Modal>
    </div>
  );
}
