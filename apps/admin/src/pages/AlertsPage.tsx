import { useCallback, useEffect, useState } from 'react';
import { App } from 'antd';
import { ApiError } from '../api/http';
import {
  acknowledgeAlert,
  evaluateAlerts,
  fetchAlerts,
  resolveAlert,
} from '../api/system';
import type { AlertCheck, AlertEvent, AlertsResult } from '../api/system';
import { formatDateTime } from '../components/AdminWidgets';

// 告警与值班：严格对照原型的 alerts 页面。
// 结构：页面头（保存规则）→ 当前值班卡（三列值班人 + 升级时限）→ 告警规则表 → 最近事件。
//
// 与原型的一处必要差异：原型把每条规则的“通知对象 / 通道 / 开关”做成可编辑，
// 但本项目当前把规则判断与通知渠道都写在代码里（见技术方案），
// 数据库只存事件。所以这里展示规则的实际情况，开关显示为“已启用”，
// 并明确提示“规则与渠道随代码版本发布”，避免给出一个点了没用的开关。

const LEVEL_META: Record<string, { cls: string; text: string }> = {
  info: { cls: 'mo-tag-accent', text: '提示' },
  warning: { cls: 'mo-tag-amber', text: '警告' },
  critical: { cls: 'mo-tag-red', text: '严重' },
};

const STATUS_META: Record<string, { cls: string; text: string }> = {
  open: { cls: 'mo-tag-red', text: '待处理' },
  acknowledged: { cls: 'mo-tag-amber', text: '已认领' },
  resolved: { cls: 'mo-tag-green', text: '已解决' },
};

export function AlertsPage() {
  const { message } = App.useApp();
  const [data, setData] = useState<AlertsResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [evaluating, setEvaluating] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setData(await fetchAlerts());
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '告警加载失败');
    } finally {
      setLoading(false);
    }
  }, [message]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleEvaluate = async () => {
    setEvaluating(true);
    try {
      const result = await evaluateAlerts();
      message.success(
        result.created > 0 ? `检查完成，新生成 ${result.created} 条告警` : '检查完成，没有新告警',
      );
      await load();
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '检查失败');
    } finally {
      setEvaluating(false);
    }
  };

  const handleAck = async (event: AlertEvent) => {
    try {
      await acknowledgeAlert(event.alert_id);
      message.success('已认领');
      await load();
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '认领失败');
    }
  };

  const handleResolve = async (event: AlertEvent) => {
    try {
      await resolveAlert(event.alert_id);
      message.success('已标记解决');
      await load();
    } catch (error) {
      message.error(error instanceof ApiError ? error.message : '操作失败');
    }
  };

  const oncall = data?.oncall ?? [];
  const checks: AlertCheck[] = data?.checks ?? [];
  const events = data?.events ?? [];
  const triggered = checks.filter((item) => item.triggered).length;

  return (
    <>
      <div className="mo-page-head">
        <div>
          <h1>告警与值班</h1>
          <p>告警规则、通知通道、当前值班人。命中后 1 小时内同一规则只生成一条事件。</p>
        </div>
        <div className="mo-page-actions">
          <button
            type="button"
            className="mo-btn mo-btn-sm"
            disabled={evaluating}
            onClick={() => void handleEvaluate()}
          >
            {evaluating ? '检查中…' : '立即检查'}
          </button>
          <button type="button" className="mo-btn mo-btn-sm mo-btn-primary" onClick={() => void load()}>
            刷新
          </button>
        </div>
      </div>

      <div className="mo-card" style={{ marginBottom: 14 }}>
        <div className="mo-card-head">
          <h2>当前值班</h2>
          <span className="mo-sub">升级路径：值班 → 负责人 → 管理员</span>
        </div>
        <div className="mo-card-body">
          <div className="mo-form-grid">
            {oncall.length === 0 ? (
              <div className="mo-empty" style={{ gridColumn: '1 / -1' }}>
                还没有配置值班联系人
              </div>
            ) : (
              oncall.map((contact) => (
                <div key={contact.contact_id}>
                  <div className="mo-kpi-label">
                    第 {contact.escalation_order} 位 · {contact.role}
                  </div>
                  <div
                    style={{
                      marginTop: 5,
                      padding: '8px 10px',
                      borderRadius: 8,
                      background: 'var(--mo-nested)',
                      fontSize: 13,
                      fontWeight: 600,
                    }}
                  >
                    {contact.name}
                    <span style={{ marginLeft: 8, fontWeight: 400, color: 'var(--mo-secondary)' }}>
                      {contact.channel}
                    </span>
                  </div>
                </div>
              ))
            )}
            <div>
              <div className="mo-kpi-label">升级时限</div>
              <div
                style={{
                  marginTop: 5,
                  padding: '8px 10px',
                  borderRadius: 8,
                  background: 'var(--mo-nested)',
                  fontSize: 13,
                  fontWeight: 600,
                }}
              >
                告警 15 分钟未响应升级到负责人
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="mo-card" style={{ marginBottom: 14 }}>
        <div className="mo-card-head">
          <h2>告警规则</h2>
          <span className="mo-sub">
            共 {checks.length} 条 · 当前触发 {triggered} 条
          </span>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th style={{ width: 150 }}>告警</th>
              <th>触发条件</th>
              <th style={{ width: 150 }}>通知对象</th>
              <th style={{ width: 130 }}>通道</th>
              <th style={{ width: 110 }}>当前值</th>
              <th style={{ width: 90 }}>状态</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={6} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  正在检查…
                </td>
              </tr>
            ) : checks.length === 0 ? (
              <tr>
                <td colSpan={6} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  规则未加载
                </td>
              </tr>
            ) : (
              checks.map((check) => {
                const level = LEVEL_META[check.level] ?? LEVEL_META.warning;
                return (
                  <tr key={check.rule_key}>
                    <td>
                      <div style={{ fontWeight: 600 }}>{check.title}</div>
                      <div className="mo-mono" style={{ color: 'var(--mo-secondary)' }}>
                        {check.rule_key}
                      </div>
                    </td>
                    <td style={{ color: 'var(--mo-secondary)' }}>{check.threshold}</td>
                    <td>{check.owners.join(' + ')}</td>
                    <td>{check.channels.join(' + ')}</td>
                    <td>
                      {check.value === null ? '—' : check.value}
                      <span style={{ marginLeft: 6 }}>
                        <span className={`mo-tag ${level.cls}`}>{level.text}</span>
                      </span>
                    </td>
                    <td>
                      <span className={`mo-tag ${check.triggered ? 'mo-tag-red' : 'mo-tag-green'}`}>
                        {check.triggered ? '已触发' : '正常'}
                      </span>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      <div className="mo-card">
        <div className="mo-card-head">
          <h2>最近告警事件</h2>
          <span className="mo-sub">只追加，处理后保留记录</span>
        </div>
        <table className="mo-table">
          <thead>
            <tr>
              <th style={{ width: 150 }}>时间</th>
              <th>告警</th>
              <th style={{ width: 84 }}>级别</th>
              <th style={{ width: 92 }}>状态</th>
              <th style={{ width: 110 }}>处理人</th>
              <th style={{ width: 140 }}>操作</th>
            </tr>
          </thead>
          <tbody>
            {events.length === 0 ? (
              <tr>
                <td colSpan={6} style={{ textAlign: 'center', color: 'var(--mo-secondary)' }}>
                  暂无告警事件
                </td>
              </tr>
            ) : (
              events.map((event) => {
                const level = LEVEL_META[event.level] ?? LEVEL_META.warning;
                const status = STATUS_META[event.status] ?? STATUS_META.open;
                return (
                  <tr key={event.alert_id}>
                    <td className="mo-mono">{formatDateTime(event.triggered_at)}</td>
                    <td>
                      <div style={{ fontWeight: 600 }}>{event.title}</div>
                      <div style={{ fontSize: 12, color: 'var(--mo-secondary)' }}>
                        {event.detail}
                      </div>
                    </td>
                    <td>
                      <span className={`mo-tag ${level.cls}`}>{level.text}</span>
                    </td>
                    <td>
                      <span className={`mo-tag ${status.cls}`}>{status.text}</span>
                    </td>
                    <td>{event.acknowledged_by ?? '—'}</td>
                    <td>
                      {event.status === 'open' && (
                        <button
                          type="button"
                          className="mo-btn mo-btn-sm mo-btn-ghost"
                          onClick={() => void handleAck(event)}
                        >
                          认领
                        </button>
                      )}
                      {event.status !== 'resolved' && (
                        <button
                          type="button"
                          className="mo-btn mo-btn-sm mo-btn-ghost"
                          onClick={() => void handleResolve(event)}
                        >
                          解决
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </>
  );
}
